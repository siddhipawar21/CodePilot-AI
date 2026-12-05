from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agent_mode.engine import codepilot_agent
from app.core.database import get_db
from app.models.execution import AgentTaskRecord
from app.services.repository_service import repository_service

router = APIRouter(prefix="/agent", tags=["CodePilot Agent Mode"])


class CreateAgentTaskRequest(BaseModel):
    repository_id: int
    task_prompt: str = Field(..., min_length=5, max_length=2000)
    target_file_hint: Optional[str] = None
    use_llm: bool = False


class ReviewPatchRequest(BaseModel):
    decision: str = Field(..., pattern="^(approve|reject|approved|rejected)$")
    reviewer_note: str = ""
    reviewed_by: str = "developer"


class ApplyPatchRequest(BaseModel):
    approval_token: str = Field(..., min_length=8)


class ApproveTestsRequest(BaseModel):
    decision: str = Field(..., pattern="^(approve|reject|approved|rejected)$")
    reviewer_note: str = ""


class ExecuteTestsRequest(BaseModel):
    test_approval_token: str = Field(..., min_length=8)


class PreparePRRequest(BaseModel):
    head_branch: str = "feat/codepilot-agent-patch"
    base_branch: Optional[str] = None


@router.post("/tasks")
def create_agent_task(payload: CreateAgentTaskRequest, db: Session = Depends(get_db)):
    repo = repository_service.get_repository(db, payload.repository_id)
    if not repo:
        raise HTTPException(status_code=404, detail=f"Repository #{payload.repository_id} not found.")
    task = codepilot_agent.create_agent_task(
        db=db,
        repository=repo,
        task_prompt=payload.task_prompt.strip(),
        target_file_hint=payload.target_file_hint,
        use_llm=payload.use_llm,
    )
    return codepilot_agent.serialize_task(task)


@router.get("/tasks/{repo_id}")
def list_agent_tasks(repo_id: int, limit: int = 15, db: Session = Depends(get_db)):
    tasks = (
        db.query(AgentTaskRecord)
        .filter(AgentTaskRecord.repository_id == repo_id)
        .order_by(AgentTaskRecord.created_at.desc())
        .limit(limit)
        .all()
    )
    return {"tasks": [codepilot_agent.serialize_task(t) for t in tasks]}


@router.get("/task/{task_id}")
def get_agent_task(task_id: int, db: Session = Depends(get_db)):
    task = db.query(AgentTaskRecord).filter(AgentTaskRecord.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail=f"Agent task #{task_id} not found.")
    return codepilot_agent.serialize_task(task)


@router.post("/task/{task_id}/review-patch")
def review_agent_patch(task_id: int, payload: ReviewPatchRequest, db: Session = Depends(get_db)):
    try:
        task = codepilot_agent.review_patch(
            db=db,
            task_id=task_id,
            decision=payload.decision,
            reviewer_note=payload.reviewer_note,
            reviewed_by=payload.reviewed_by,
        )
        return codepilot_agent.serialize_task(task)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))


@router.post("/task/{task_id}/apply-and-generate-tests")
def apply_patch_and_generate_tests(task_id: int, payload: ApplyPatchRequest, db: Session = Depends(get_db)):
    try:
        task = codepilot_agent.apply_patch_and_generate_tests(
            db=db,
            task_id=task_id,
            approval_token=payload.approval_token,
        )
        return codepilot_agent.serialize_task(task)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))


@router.post("/task/{task_id}/approve-tests")
def approve_agent_tests(task_id: int, payload: ApproveTestsRequest, db: Session = Depends(get_db)):
    try:
        task = codepilot_agent.approve_generated_tests(
            db=db,
            task_id=task_id,
            decision=payload.decision,
            reviewer_note=payload.reviewer_note,
        )
        return codepilot_agent.serialize_task(task)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/task/{task_id}/execute-tests")
def execute_agent_tests(task_id: int, payload: ExecuteTestsRequest, db: Session = Depends(get_db)):
    try:
        task = codepilot_agent.execute_agent_tests(
            db=db,
            task_id=task_id,
            test_approval_token=payload.test_approval_token,
        )
        return codepilot_agent.serialize_task(task)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))


@router.post("/task/{task_id}/prepare-pr")
def prepare_agent_pr(task_id: int, payload: PreparePRRequest, db: Session = Depends(get_db)):
    try:
        return codepilot_agent.prepare_mcp_pr_proposal(
            db=db,
            task_id=task_id,
            head_branch=payload.head_branch,
            base_branch=payload.base_branch,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
