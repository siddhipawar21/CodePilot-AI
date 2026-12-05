import hashlib
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.execution import TestApproval, TestExecution, utcnow
from app.models.file import RepositoryFile
from app.models.repository import Repository
from app.testing.coverage_analyzer import coverage_analyzer
from app.testing.regression_engine import regression_engine
from app.testing.test_auditor import test_auditor
from app.testing.test_executor import test_executor
from app.testing.test_generator import test_generator

router = APIRouter(prefix="/testing", tags=["TestForge AI"])


class GenerateTestsRequest(BaseModel):
    repository_id: int
    file_path: str
    target_symbol: str = ""
    test_type: str = Field(
        default="unit",
        description="unit, integration, api, edge_case, negative, regression, boundary",
    )
    include_failure_simulation: bool = False
    custom_instructions: Optional[str] = None


class ApproveTestRequest(BaseModel):
    approval_token: str
    test_code: Optional[str] = None
    reviewer_note: Optional[str] = ""
    reviewed_by: Optional[str] = "developer"


class RejectTestRequest(BaseModel):
    approval_token: str
    reviewer_note: Optional[str] = ""
    reviewed_by: Optional[str] = "developer"


class ExecuteTestsRequest(BaseModel):
    repository_id: int
    file_path: str
    target_symbol: str = ""
    test_type: str = "unit"
    generated_test_code: str
    edge_cases_covered: List[str] = Field(default_factory=list)
    developer_approved: bool = Field(default=True)
    approval_token: Optional[str] = Field(
        default=None,
        description="Cryptographic backend approval token issued during test generation/approval",
    )


class RegressionImpactRequest(BaseModel):
    repository_id: int
    modified_files: List[str] = Field(..., description="List of repository relative file paths that changed")


def _serialize_execution(exec_rec: TestExecution) -> dict:
    return {
        "id": exec_rec.id,
        "repository_id": exec_rec.repository_id,
        "target_file_path": exec_rec.target_file_path,
        "target_symbol": exec_rec.target_symbol,
        "framework": exec_rec.framework,
        "test_type": exec_rec.test_type,
        "generated_test_code": exec_rec.generated_test_code,
        "edge_cases_covered": exec_rec.edge_cases_covered or [],
        "approval_status": exec_rec.approval_status,
        "execution_status": exec_rec.execution_status,
        "total_tests": exec_rec.total_tests,
        "passed_tests": exec_rec.passed_tests,
        "failed_tests": exec_rec.failed_tests,
        "duration_ms": exec_rec.duration_ms,
        "coverage_percent": exec_rec.coverage_percent,
        "stdout": exec_rec.stdout,
        "stderr": exec_rec.stderr,
        "failure_analysis": exec_rec.failure_analysis,
        "suggested_fix": exec_rec.suggested_fix,
        "isolated_workspace_path": exec_rec.isolated_workspace_path,
        "created_at": exec_rec.created_at.isoformat() if exec_rec.created_at else None,
        "results": [
            {
                "id": r.id,
                "test_name": r.test_name,
                "category": r.category,
                "status": r.status,
                "execution_time_ms": r.execution_time_ms,
                "error_output": r.error_output,
                "suggested_correction": r.suggested_correction,
            }
            for r in exec_rec.results
        ],
    }


@router.get("/{repo_id}/targets")
def list_testable_targets(repo_id: int, db: Session = Depends(get_db)):
    files = (
        db.query(RepositoryFile)
        .filter(RepositoryFile.repository_id == repo_id)
        .order_by(RepositoryFile.is_important.desc(), RepositoryFile.file_path.asc())
        .all()
    )
    return {
        "repository_id": repo_id,
        "targets": [test_generator.inspect_testable_targets(rf) for rf in files],
    }


@router.get("/{repo_id}/coverage")
def get_repository_coverage(repo_id: int, db: Session = Depends(get_db)):
    """
    Evaluates repository test coverage by cross-referencing all production symbols
    against test suites, returning risk-prioritized missing coverage findings.
    """
    repo = db.query(Repository).filter(Repository.id == repo_id).first()
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")

    return coverage_analyzer.analyze_repository_coverage(db=db, repository=repo)


@router.post("/generate")
def generate_test_suite(payload: GenerateTestsRequest, db: Session = Depends(get_db)):
    """
    Generates a context-aware test suite across 7 test types and 4 frameworks
    (pytest, vitest, junit, go_test), creates a pending backend TestApproval record,
    and returns a cryptographic approval token tied to the content hash.
    """
    rf = (
        db.query(RepositoryFile)
        .filter(
            RepositoryFile.repository_id == payload.repository_id,
            RepositoryFile.file_path == payload.file_path,
        )
        .first()
    )
    if not rf:
        raise HTTPException(status_code=404, detail=f"File '{payload.file_path}' not found.")

    suite = test_generator.generate_test_suite(
        repo_file=rf,
        target_symbol=payload.target_symbol,
        test_type=payload.test_type,
        include_failure_simulation=payload.include_failure_simulation,
        custom_instructions=payload.custom_instructions,
    )

    code = suite.get("generated_test_code", "")
    content_hash = hashlib.sha256(code.encode("utf-8")).hexdigest()
    approval_token = f"tapp_{uuid.uuid4().hex}"

    approval_rec = TestApproval(
        approval_token=approval_token,
        repository_id=payload.repository_id,
        target_file_path=payload.file_path,
        target_symbol=payload.target_symbol or suite.get("target_symbol", ""),
        test_type=payload.test_type,
        framework=suite.get("framework", "pytest"),
        content_hash=content_hash,
        generated_test_code=code,
        status="pending",
    )
    db.add(approval_rec)
    db.commit()
    db.refresh(approval_rec)

    return {
        **suite,
        "approval_token": approval_token,
        "content_hash": content_hash,
        "approval_status": "pending",
        "requires_developer_approval": True,
        "approval_message": "Human approval required: Review generated test suite before running in isolated TestForge sandbox.",
    }


@router.post("/approve")
def approve_test_suite(payload: ApproveTestRequest, db: Session = Depends(get_db)):
    """
    Human Review Gate: Approves a generated test suite for execution in the isolated sandbox.
    If developer modified the code, content hash is recomputed and bound to the approval.
    """
    approval = (
        db.query(TestApproval)
        .filter(TestApproval.approval_token == payload.approval_token)
        .first()
    )
    if not approval:
        raise HTTPException(
            status_code=404,
            detail=f"Approval record '{payload.approval_token}' not found.",
        )

    if approval.status == "rejected":
        raise HTTPException(
            status_code=400,
            detail="Cannot approve an already rejected test suite.",
        )

    if payload.test_code is not None and payload.test_code != approval.generated_test_code:
        approval.generated_test_code = payload.test_code
        approval.content_hash = hashlib.sha256(payload.test_code.encode("utf-8")).hexdigest()

    approval.status = "approved"
    approval.reviewed_by = payload.reviewed_by or "developer"
    approval.reviewer_note = payload.reviewer_note or ""
    approval.reviewed_at = utcnow()
    db.commit()
    db.refresh(approval)

    return {
        "approval_token": approval.approval_token,
        "status": approval.status,
        "content_hash": approval.content_hash,
        "reviewed_by": approval.reviewed_by,
        "reviewed_at": approval.reviewed_at.isoformat() if approval.reviewed_at else None,
        "message": "Test suite approved for isolated sandbox execution.",
    }


@router.post("/reject")
def reject_test_suite(payload: RejectTestRequest, db: Session = Depends(get_db)):
    """
    Rejects a generated test suite and strictly prevents sandbox execution.
    """
    approval = (
        db.query(TestApproval)
        .filter(TestApproval.approval_token == payload.approval_token)
        .first()
    )
    if not approval:
        raise HTTPException(
            status_code=404,
            detail=f"Approval record '{payload.approval_token}' not found.",
        )

    approval.status = "rejected"
    approval.reviewed_by = payload.reviewed_by or "developer"
    approval.reviewer_note = payload.reviewer_note or ""
    approval.reviewed_at = utcnow()
    db.commit()
    db.refresh(approval)

    return {
        "approval_token": approval.approval_token,
        "status": approval.status,
        "message": "Test suite rejected and forbidden from execution.",
    }


@router.post("/execute")
def execute_approved_test_suite(payload: ExecuteTestsRequest, db: Session = Depends(get_db)):
    """
    Executes approved test suite in an isolated temporary workspace with stripped credentials,
    strictly verifying backend approval record, approval status, and cryptographic SHA-256 content hash.
    Rejects forged requests, unapproved tests, or code altered after approval.
    """
    if not payload.developer_approved:
        raise HTTPException(
            status_code=400,
            detail="Developer approval is required before executing tests in the isolated sandbox.",
        )

    if not payload.approval_token:
        raise HTTPException(
            status_code=403,
            detail="Missing approval token. All test executions require a verified backend approval record.",
        )

    approval = (
        db.query(TestApproval)
        .filter(TestApproval.approval_token == payload.approval_token)
        .first()
    )
    if not approval:
        raise HTTPException(
            status_code=403,
            detail="Invalid approval token. Forged execution requests without a valid backend approval record are blocked.",
        )

    if approval.status == "rejected":
        raise HTTPException(
            status_code=403,
            detail="Execution blocked: This test suite was explicitly rejected.",
        )

    if approval.status != "approved":
        raise HTTPException(
            status_code=403,
            detail=f"Execution blocked: Test suite has approval status '{approval.status}', must be 'approved'.",
        )

    if approval.repository_id != payload.repository_id:
        raise HTTPException(
            status_code=403,
            detail="Execution blocked: Repository ID mismatch with approval record.",
        )

    # Cryptographic SHA-256 content integrity check
    code_hash = hashlib.sha256(payload.generated_test_code.encode("utf-8")).hexdigest()
    if code_hash != approval.content_hash:
        approval.status = "invalidated"
        db.commit()
        raise HTTPException(
            status_code=403,
            detail="Execution blocked: Test content has been modified after approval. Content hash mismatch invalidates approval.",
        )

    rf = (
        db.query(RepositoryFile)
        .filter(
            RepositoryFile.repository_id == payload.repository_id,
            RepositoryFile.file_path == payload.file_path,
        )
        .first()
    )
    if not rf:
        raise HTTPException(status_code=404, detail=f"File '{payload.file_path}' not found.")

    # Mark approval as executed
    approval.status = "executed"
    approval.executed_at = utcnow()
    db.commit()

    exec_record = test_executor.execute_approved_suite(
        db=db,
        repository_id=payload.repository_id,
        repo_file=rf,
        target_symbol=payload.target_symbol or rf.file_path,
        test_type=payload.test_type,
        generated_test_code=payload.generated_test_code,
        edge_cases_covered=payload.edge_cases_covered,
    )
    return _serialize_execution(exec_record)


@router.post("/regression-impact")
def analyze_regression_impact(payload: RegressionImpactRequest, db: Session = Depends(get_db)):
    """
    Calculates downstream impact radius using Tree-sitter call graphs for modified files,
    recommends existing tests to rerun, and generates targeted regression suites.
    """
    repo = db.query(Repository).filter(Repository.id == payload.repository_id).first()
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")

    return regression_engine.analyze_regression_impact(
        db=db,
        repository=repo,
        modified_files=payload.modified_files,
    )


@router.get("/{repo_id}/audit-tests")
def audit_repository_tests(repo_id: int, db: Session = Depends(get_db)):
    """
    Audits existing test files for anti-patterns: weak assertions, empty tests,
    missing exception checks, excessive mocking, and duplicate definitions.
    """
    repo = db.query(Repository).filter(Repository.id == repo_id).first()
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")

    return test_auditor.audit_repository_tests(db=db, repository=repo)


@router.get("/{repo_id}/history")
def list_test_executions(repo_id: int, db: Session = Depends(get_db)):
    runs = (
        db.query(TestExecution)
        .filter(TestExecution.repository_id == repo_id)
        .order_by(TestExecution.created_at.desc())
        .limit(20)
        .all()
    )
    return {"executions": [_serialize_execution(r) for r in runs]}
