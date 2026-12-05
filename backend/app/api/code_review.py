"""
CodePilot AI - Intelligent Code Review Agent API Endpoints
==========================================================
Provides autonomous code reviews of files, sets of files, git diffs,
and GitHub pull requests, structured review comments with exact source citations,
and automated PR proposal generation with strict human-approval guardrails.
"""

from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.code_review.agent import CodeReviewResult, PRProposal, code_review_agent
from app.core.database import get_db
from app.models.execution import CodeReviewRecord
from app.models.repository import Repository

router = APIRouter(prefix="/code-review", tags=["Code Review Agent"])


class ReviewRequest(BaseModel):
    repository_id: int
    mode: str = Field("file", description="One of: 'file', 'files', 'diff', 'pr'")
    file_path: Optional[str] = Field(default=None, description="Single file path for file review")
    file_paths: Optional[List[str]] = Field(default=None, description="List of file paths for multi-file review")
    diff_text: Optional[str] = Field(default=None, description="Raw git unified diff string for diff review")
    diff_name: Optional[str] = Field(default="Working Tree Changes", description="Optional label for the diff")
    pr_number: Optional[int] = Field(default=None, description="Pull request number for PR review")
    custom_content: Optional[str] = Field(default=None, description="Optional custom code content to review directly")


class GeneratePRRequest(BaseModel):
    repository_id: int
    title: str = Field(..., description="PR title (e.g. 'fix: sanitize SQL queries in user service')")
    target_files: List[str] = Field(..., description="List of file paths modified in the PR")
    commit_message: Optional[str] = Field(default=None, description="Conventional commit message")
    comments_to_fix: Optional[List[str]] = Field(default=None, description="List of comment IDs to address")
    custom_diff: Optional[str] = Field(default=None, description="Optional unified diff patch")


@router.post("/review", response_model=CodeReviewResult)
async def conduct_code_review(
    payload: ReviewRequest,
    db: Session = Depends(get_db),
) -> CodeReviewResult:
    """
    Run an intelligent code review session across a file, multi-file set, git diff, or GitHub PR.
    """
    repo = db.query(Repository).filter(Repository.id == payload.repository_id).first()
    if not repo:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Repository {payload.repository_id} not found.",
        )

    mode = payload.mode.lower()
    if mode == "file":
        target = payload.file_path or (payload.file_paths[0] if payload.file_paths else None)
        if not target and not payload.custom_content:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="file_path or custom_content is required for mode='file'.",
            )
        return code_review_agent.review_file(
            db=db,
            repository_id=payload.repository_id,
            file_path=target or "source_code",
            custom_content=payload.custom_content,
        )

    elif mode == "files":
        targets = payload.file_paths or ([payload.file_path] if payload.file_path else [])
        if not targets:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="file_paths list is required for mode='files'.",
            )
        return code_review_agent.review_files(
            db=db,
            repository_id=payload.repository_id,
            file_paths=targets,
        )

    elif mode == "diff":
        if not payload.diff_text or not payload.diff_text.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="diff_text is required for mode='diff'.",
            )
        return code_review_agent.review_diff(
            db=db,
            repository_id=payload.repository_id,
            diff_text=payload.diff_text,
            diff_name=payload.diff_name or "Unified Diff",
        )

    elif mode == "pr":
        if not payload.pr_number:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="pr_number is required for mode='pr'.",
            )
        return await code_review_agent.review_pull_request(
            db=db,
            repository_id=payload.repository_id,
            pr_number=payload.pr_number,
        )

    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid review mode '{payload.mode}'. Supported modes: 'file', 'files', 'diff', 'pr'.",
        )


@router.post("/generate-pr", response_model=PRProposal)
def generate_pull_request(
    payload: GeneratePRRequest,
    db: Session = Depends(get_db),
) -> PRProposal:
    """
    Generate an automated PR proposal with clean unified diffs and conventional commit messages.
    STRICT GUARDRAIL: Queues the PR into the human approval queue. Never auto-merges!
    """
    repo = db.query(Repository).filter(Repository.id == payload.repository_id).first()
    if not repo:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Repository {payload.repository_id} not found.",
        )

    return code_review_agent.generate_automated_pr_proposal(
        db=db,
        repository_id=payload.repository_id,
        title=payload.title,
        target_files=payload.target_files,
        commit_message=payload.commit_message,
        comments_to_fix=payload.comments_to_fix,
        custom_diff=payload.custom_diff,
    )


@router.get("/{repository_id}/history")
def get_review_history(
    repository_id: int,
    limit: int = Query(default=10, ge=1, le=50),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """
    Returns recent code review sessions for this repository.
    """
    records = (
        db.query(CodeReviewRecord)
        .filter(CodeReviewRecord.repository_id == repository_id)
        .order_by(CodeReviewRecord.created_at.desc())
        .limit(limit)
        .all()
    )
    return {
        "repository_id": repository_id,
        "count": len(records),
        "history": [
            {
                "id": r.id,
                "mode": r.mode,
                "target_summary": r.target_summary,
                "quality_score": r.quality_score,
                "verdict": r.verdict,
                "total_comments": r.total_comments,
                "critical_count": r.critical_count,
                "high_count": r.high_count,
                "medium_count": r.medium_count,
                "low_count": r.low_count,
                "info_count": r.info_count,
                "comments": r.comments,
                "metrics": r.metrics,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in records
        ],
    }


@router.get("/{repository_id}/summary")
def get_code_review_summary(
    repository_id: int,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """
    Returns an aggregated code quality & review summary for the repository dashboard.
    """
    repo = db.query(Repository).filter(Repository.id == repository_id).first()
    if not repo:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Repository {repository_id} not found.",
        )

    records = (
        db.query(CodeReviewRecord)
        .filter(CodeReviewRecord.repository_id == repository_id)
        .order_by(CodeReviewRecord.created_at.desc())
        .limit(20)
        .all()
    )

    total_reviews = len(records)
    avg_score = round(sum(r.quality_score for r in records) / total_reviews, 1) if total_reviews > 0 else 100.0
    latest = records[0] if records else None

    return {
        "repository_id": repository_id,
        "repository_name": repo.full_name,
        "total_reviews": total_reviews,
        "average_quality_score": avg_score,
        "latest_verdict": latest.verdict if latest else "approved",
        "latest_score": latest.quality_score if latest else 100.0,
        "open_critical_issues": sum(r.critical_count for r in records[:5]),
        "open_high_issues": sum(r.high_count for r in records[:5]),
        "recent_reviews": [
            {
                "id": r.id,
                "mode": r.mode,
                "target": r.target_summary,
                "score": r.quality_score,
                "verdict": r.verdict,
                "total_comments": r.total_comments,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in records[:5]
        ],
    }
