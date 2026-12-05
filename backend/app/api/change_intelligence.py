"""
CodePilot AI — Change Intelligence API Router
=============================================
Endpoints:
- POST /api/v1/change-intelligence/analyze: Trigger change intelligence analysis.
- GET  /api/v1/change-intelligence/{repo_id}/latest: Fetch latest analysis record.
- GET  /api/v1/change-intelligence/{repo_id}/history: List analysis history.
- GET  /api/v1/change-intelligence/record/{record_id}: Fetch specific analysis record.
- POST /api/v1/change-intelligence/compare: Quick comparison between two branches or commits.
- POST /api/v1/change-intelligence/{repo_id}/propose-doc-update: Create pending human-approval action for documentation update.
- POST /api/v1/change-intelligence/{repo_id}/propose-regression-pr: Create pending human-approval PR proposal for regression tests.
"""

from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.change_intelligence.orchestrator import change_intelligence_service
from app.core.database import get_db
from app.mcp.approval import approval_manager
from app.models.repository import Repository
from app.services.repository_service import repository_service

router = APIRouter(prefix="/change-intelligence", tags=["Change Intelligence & Impact Analysis"])


class AnalyzeRequest(BaseModel):
    repository_id: int
    source_type: str = Field(default="latest_commit")  # latest_commit, commit_compare, branch_compare, pull_request, local_uncommitted
    base_ref: Optional[str] = None
    head_ref: Optional[str] = None
    commit_sha: Optional[str] = None
    pr_number: Optional[int] = None
    diff_text: Optional[str] = None


class CompareRequest(BaseModel):
    repository_id: int
    base: str = "main"
    head: str = "HEAD"
    source_type: str = "branch_compare"


class ProposeDocUpdateRequest(BaseModel):
    patch_markdown: str
    target_file: str = "README.md"
    summary: str = "Documentation update based on Change Intelligence drift detection"


class ProposeRegressionPRRequest(BaseModel):
    title: str = "test: add regression test suite for modified execution paths"
    test_code: str
    target_file: str
    head_branch: str = "test/regression-suite"


@router.post("/analyze")
async def analyze_repository_changes(payload: AnalyzeRequest, db: Session = Depends(get_db)):
    repo = repository_service.get_repository(db, payload.repository_id)
    if not repo:
        raise HTTPException(status_code=404, detail=f"Repository #{payload.repository_id} not found.")

    res = await change_intelligence_service.analyze_changes(
        db=db,
        repository=repo,
        source_type=payload.source_type,
        base_ref=payload.base_ref,
        head_ref=payload.head_ref,
        commit_sha=payload.commit_sha,
        pr_number=payload.pr_number,
        diff_text=payload.diff_text,
    )
    return res


@router.get("/{repo_id}/latest")
def get_latest_change_analysis(repo_id: int, db: Session = Depends(get_db)):
    latest = change_intelligence_service.get_latest_analysis(db, repo_id)
    if not latest:
        raise HTTPException(status_code=404, detail=f"No change analysis found for repository #{repo_id}.")
    return latest


@router.get("/{repo_id}/history")
def list_change_analysis_history(
    repo_id: int,
    limit: int = Query(default=15, ge=1, le=50),
    db: Session = Depends(get_db),
):
    history = change_intelligence_service.list_history(db, repo_id, limit=limit)
    return {"repository_id": repo_id, "history": history, "total_records": len(history)}


@router.get("/record/{record_id}")
def get_analysis_record(record_id: int, db: Session = Depends(get_db)):
    record = change_intelligence_service.get_record(db, record_id)
    if not record:
        raise HTTPException(status_code=404, detail=f"Change analysis record #{record_id} not found.")
    return record


@router.post("/compare")
async def compare_branches_or_commits(payload: CompareRequest, db: Session = Depends(get_db)):
    repo = repository_service.get_repository(db, payload.repository_id)
    if not repo:
        raise HTTPException(status_code=404, detail=f"Repository #{payload.repository_id} not found.")

    res = await change_intelligence_service.analyze_changes(
        db=db,
        repository=repo,
        source_type=payload.source_type,
        base_ref=payload.base,
        head_ref=payload.head,
    )
    return res


@router.post("/{repo_id}/propose-doc-update")
def propose_documentation_update(
    repo_id: int,
    payload: ProposeDocUpdateRequest,
    db: Session = Depends(get_db),
):
    repo = repository_service.get_repository(db, repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail=f"Repository #{repo_id} not found.")

    action_payload = {
        "repository": repo.full_name,
        "target_file": payload.target_file,
        "patch_content": payload.patch_markdown,
    }
    proposal = approval_manager.create_write_action_proposal(
        db=db,
        repository=repo,
        tool_name="propose_doc_update",
        summary=f"Documentation Update: {payload.summary}",
        payload=action_payload,
        diff_preview=payload.patch_markdown,
    )
    return {
        "status": "pending_approval",
        "message": "Documentation update queued for explicit developer approval. Never applied automatically.",
        "proposal": proposal,
    }


@router.post("/{repo_id}/propose-regression-pr")
def propose_regression_pr(
    repo_id: int,
    payload: ProposeRegressionPRRequest,
    db: Session = Depends(get_db),
):
    repo = repository_service.get_repository(db, repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail=f"Repository #{repo_id} not found.")

    action_payload = {
        "repository": repo.full_name,
        "title": payload.title,
        "target_file": payload.target_file,
        "head_branch": payload.head_branch,
        "test_code": payload.test_code,
    }
    diff_preview = (
        f"Branch: {payload.head_branch} -> {repo.default_branch or 'main'}\n"
        f"File: {payload.target_file}\n"
        f"```python\n{payload.test_code[:500]}...\n```"
    )
    proposal = approval_manager.create_write_action_proposal(
        db=db,
        repository=repo,
        tool_name="propose_regression_pr",
        summary=f"Pull Request Draft: {payload.title}",
        payload=action_payload,
        diff_preview=diff_preview,
    )
    return {
        "status": "pending_approval",
        "message": "Regression PR proposal queued for human approval. Never pushed automatically.",
        "proposal": proposal,
    }
