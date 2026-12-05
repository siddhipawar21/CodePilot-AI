from datetime import datetime, timezone
from typing import Any, Dict, Optional
from sqlalchemy.orm import Session

from app.core.logging import logger
from app.ingestion.github_client import GitHubAPIError, GitHubClient
from app.models.execution import ApprovalRequest, GitHubAction
from app.models.repository import Repository


class ApprovalManager:
    """
    Enforces Human-in-the-Loop approval before any MCP write operation is executed.
    Follows the strict 6-step lifecycle:
    1. User requests action -> 2. Agent prepares action -> 3. Show exact proposed changes ->
    4. User approves or rejects -> 5. Execute only after approval -> 6. Display actual execution result.
    """

    def create_write_action_proposal(
        self,
        db: Session,
        repository: Repository,
        tool_name: str,
        summary: str,
        payload: Dict[str, Any],
        diff_preview: str,
        requested_by: str = "developer",
    ) -> Dict[str, Any]:
        action = GitHubAction(
            repository_id=repository.id,
            tool_name=tool_name,
            action_type="write",
            status="pending_approval",
            payload=payload,
            proposed_changes={
                "repository": repository.full_name,
                "tool": tool_name,
                "summary": summary,
                "parameters": payload,
                "diff_preview": diff_preview,
            },
            requested_by=requested_by,
        )
        db.add(action)
        db.flush()

        approval = ApprovalRequest(
            github_action_id=action.id,
            repository_id=repository.id,
            tool_name=tool_name,
            summary=summary,
            proposed_payload=payload,
            diff_preview=diff_preview,
            status="pending",
        )
        db.add(approval)
        db.commit()
        db.refresh(action)
        db.refresh(approval)

        logger.info(
            f"[MCP APPROVAL REQUIRED] Created proposal #{approval.id} for tool '{tool_name}' on {repository.full_name}"
        )

        return self.serialize_approval(approval, action)

    async def process_decision(
        self,
        db: Session,
        approval_id: int,
        decision: str,  # "approve" or "reject"
        reviewer_note: str = "",
        reviewed_by: str = "senior-developer",
        github_token_override: Optional[str] = None,
    ) -> Dict[str, Any]:
        approval = db.query(ApprovalRequest).filter(ApprovalRequest.id == approval_id).first()
        if not approval:
            raise ValueError(f"Approval request #{approval_id} not found.")

        action = db.query(GitHubAction).filter(GitHubAction.id == approval.github_action_id).first()
        if not action:
            raise ValueError(f"Associated GitHubAction #{approval.github_action_id} not found.")

        repository = db.query(Repository).filter(Repository.id == approval.repository_id).first()
        if not repository:
            raise ValueError("Associated repository not found.")

        now = datetime.now(timezone.utc)
        approval.reviewer_note = reviewer_note
        approval.reviewed_by = reviewed_by
        approval.reviewed_at = now

        if decision.lower() in ("reject", "rejected"):
            approval.status = "rejected"
            action.status = "rejected"
            action.execution_result = {
                "executed": False,
                "status": "rejected",
                "message": "Write operation was rejected by human reviewer. No changes were sent to GitHub.",
                "reviewer_note": reviewer_note,
            }
            db.commit()
            logger.info(f"[MCP REJECTED] Approval #{approval.id} ({action.tool_name}) rejected by {reviewed_by}")
            return self.serialize_approval(approval, action)

        # Approved -> Execute against GitHub API
        approval.status = "approved"
        client = GitHubClient(token=github_token_override)
        payload = approval.proposed_payload or {}

        try:
            if action.tool_name == "create_issue":
                result = await client.create_issue(
                    owner=repository.owner,
                    repo=repository.name,
                    title=payload.get("title", "Untitled Issue"),
                    body=payload.get("body", ""),
                    labels=payload.get("labels", []),
                )
            elif action.tool_name == "prepare_pull_request":
                result = await client.create_pull_request(
                    owner=repository.owner,
                    repo=repository.name,
                    title=payload.get("title", "Draft Pull Request"),
                    body=payload.get("body", ""),
                    head=payload.get("head", "feat/codepilot-update"),
                    base=payload.get("base", repository.default_branch or "main"),
                    draft=True,
                )
            else:
                raise GitHubAPIError(f"Unsupported write tool '{action.tool_name}'", 400)

            action.status = "executed"
            action.executed_at = now
            action.execution_result = {
                "executed": True,
                "status": "executed",
                "github_response": result,
            }
            action.error_message = None
            logger.info(f"[MCP EXECUTED] Approval #{approval.id} ({action.tool_name}) succeeded on GitHub.")
        except GitHubAPIError as exc:
            action.status = "failed"
            action.executed_at = now
            action.error_message = exc.message
            action.execution_result = {
                "executed": False,
                "status": "failed",
                "http_status": exc.status_code,
                "error": exc.message,
            }
            logger.warning(f"[MCP EXECUTION FAILED] Approval #{approval.id}: {exc.message}")
        except Exception as exc:
            action.status = "failed"
            action.executed_at = now
            action.error_message = str(exc)
            action.execution_result = {
                "executed": False,
                "status": "failed",
                "error": str(exc),
            }

        db.commit()
        db.refresh(approval)
        db.refresh(action)
        return self.serialize_approval(approval, action)

    def serialize_approval(self, approval: ApprovalRequest, action: GitHubAction) -> Dict[str, Any]:
        return {
            "approval_id": approval.id,
            "action_id": action.id,
            "repository_id": approval.repository_id,
            "tool_name": approval.tool_name,
            "summary": approval.summary,
            "proposed_payload": approval.proposed_payload,
            "diff_preview": approval.diff_preview,
            "approval_status": approval.status,
            "action_status": action.status,
            "execution_result": action.execution_result,
            "error_message": action.error_message,
            "reviewer_note": approval.reviewer_note,
            "reviewed_by": approval.reviewed_by,
            "created_at": approval.created_at.isoformat() if approval.created_at else None,
            "reviewed_at": approval.reviewed_at.isoformat() if approval.reviewed_at else None,
        }


approval_manager = ApprovalManager()
