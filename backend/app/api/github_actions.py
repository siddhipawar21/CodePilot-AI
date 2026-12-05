from typing import Any, Dict, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.ingestion.github_client import GitHubAPIError
from app.mcp.approval import approval_manager
from app.mcp.server import mcp_server
from app.models.execution import ApprovalRequest, GitHubAction
from app.services.repository_service import repository_service

router = APIRouter(prefix="/mcp", tags=["GitHub MCP Actions & Approvals"])


class MCPInvokeRequest(BaseModel):
    repository_id: int
    tool_name: str
    arguments: Dict[str, Any] = Field(default_factory=dict)


class ApprovalDecisionRequest(BaseModel):
    decision: str = Field(..., description="'approve' or 'reject'")
    reviewer_note: str = Field(default="")
    reviewed_by: str = Field(default="developer")


@router.get("/tools")
def list_mcp_tools():
    return {"tools": mcp_server.list_tools()}


@router.post("/invoke")
async def invoke_mcp_tool(payload: MCPInvokeRequest, db: Session = Depends(get_db)):
    repo = repository_service.get_repository(db, payload.repository_id)
    if not repo:
        raise HTTPException(status_code=404, detail=f"Repository #{payload.repository_id} not found.")
    try:
        return await mcp_server.invoke_tool(
            db=db,
            repository=repo,
            tool_name=payload.tool_name,
            arguments=payload.arguments,
        )
    except GitHubAPIError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/{repo_id}/approvals")
def list_approval_requests(repo_id: int, db: Session = Depends(get_db)):
    approvals = (
        db.query(ApprovalRequest)
        .filter(ApprovalRequest.repository_id == repo_id)
        .order_by(ApprovalRequest.created_at.desc())
        .limit(20)
        .all()
    )
    out = []
    for appr in approvals:
        action = db.query(GitHubAction).filter(GitHubAction.id == appr.github_action_id).first()
        if action:
            out.append(approval_manager.serialize_approval(appr, action))
    return {"approvals": out}


@router.post("/approvals/{approval_id}/decision")
async def submit_approval_decision(
    approval_id: int,
    payload: ApprovalDecisionRequest,
    db: Session = Depends(get_db),
):
    try:
        return await approval_manager.process_decision(
            db=db,
            approval_id=approval_id,
            decision=payload.decision,
            reviewer_note=payload.reviewer_note,
            reviewed_by=payload.reviewed_by,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.get("/{repo_id}/logs")
def list_mcp_action_logs(repo_id: int, db: Session = Depends(get_db)):
    actions = (
        db.query(GitHubAction)
        .filter(GitHubAction.repository_id == repo_id)
        .order_by(GitHubAction.created_at.desc())
        .limit(25)
        .all()
    )
    return {
        "logs": [
            {
                "id": a.id,
                "tool_name": a.tool_name,
                "action_type": a.action_type,
                "status": a.status,
                "payload": a.payload or {},
                "proposed_changes": a.proposed_changes or {},
                "execution_result": a.execution_result or {},
                "error_message": a.error_message,
                "requested_by": a.requested_by,
                "created_at": a.created_at.isoformat() if a.created_at else None,
                "executed_at": a.executed_at.isoformat() if a.executed_at else None,
            }
            for a in actions
        ]
    }
