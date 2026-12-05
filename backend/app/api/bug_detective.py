"""
CodePilot AI - Bug Detective API Endpoints
==========================================
Provides autonomous bug investigation, stack trace correlation,
function flow tracing, and regression test generation.
"""

from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.repository import Repository
from app.bug_detective.engine import bug_detective_engine

router = APIRouter(prefix="/bug-detective", tags=["Bug Detective"])


class BugInvestigationRequest(BaseModel):
    repository_id: int
    mode: str = Field("repo", description="One of: 'repo', 'files', 'function', 'stack_trace', 'user_description'")
    file_paths: Optional[List[str]] = Field(default=None, description="Optional list of relative file paths to inspect")
    target_symbol: Optional[str] = Field(default=None, description="Function/class/method name for function deep dive")
    stack_trace: Optional[str] = Field(default=None, description="Raw stack trace string for root cause correlation")
    exception_type: Optional[str] = Field(default=None, description="Optional exception name (e.g. KeyError, NullPointerException)")
    user_description: Optional[str] = Field(default=None, description="User bug description in natural language")
    generate_fixes: bool = Field(default=True, description="Whether to synthesize code diff fixes")
    generate_regression_tests: bool = Field(default=True, description="Whether to generate runnable regression tests")


@router.post("/investigate")
def run_bug_investigation(
    payload: BugInvestigationRequest,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """
    Run an autonomous bug investigation across the repository or targeted targets.
    """
    repo = db.query(Repository).filter(Repository.id == payload.repository_id).first()
    if not repo:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Repository with id {payload.repository_id} not found.",
        )

    return bug_detective_engine.investigate(
        db=db,
        repository=repo,
        mode=payload.mode,
        file_paths=payload.file_paths,
        target_symbol=payload.target_symbol,
        stack_trace=payload.stack_trace,
        exception_type=payload.exception_type,
        user_description=payload.user_description,
        generate_fixes=payload.generate_fixes,
        generate_regression_tests=payload.generate_regression_tests,
    )


@router.get("/{repository_id}/summary")
def get_bug_detective_summary(
    repository_id: int,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """
    Get a high-level summary of code health, confirmed bugs, and possible risks.
    """
    repo = db.query(Repository).filter(Repository.id == repository_id).first()
    if not repo:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Repository with id {repository_id} not found.",
        )

    res = bug_detective_engine.investigate(
        db=db,
        repository=repo,
        mode="repo",
        generate_fixes=True,
        generate_regression_tests=True,
    )
    return res
