from typing import Any, Dict, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.repository import Repository
from app.services.repository_service import repository_service
from app.services.synchronization_service import synchronization_service

router = APIRouter(prefix="/sync", tags=["Change Intelligence & Repository Sync"])


class WebhookPushPayload(BaseModel):
    repository: Optional[Dict[str, Any]] = None
    ref: Optional[str] = None
    after: Optional[str] = None


@router.post("/{repo_id}/trigger")
async def trigger_repository_sync(repo_id: int, db: Session = Depends(get_db)):
    repo = repository_service.get_repository(db, repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail=f"Repository #{repo_id} not found.")
    event = await synchronization_service.synchronize_repository(
        db=db,
        repository=repo,
        trigger_source="manual_poll",
    )
    return event


@router.post("/webhook")
async def github_webhook_receiver(payload: WebhookPushPayload, db: Session = Depends(get_db)):
    repo_info = payload.repository or {}
    full_name = repo_info.get("full_name") or "codepilot-ai/codepilot-ai"
    repo = db.query(Repository).filter(Repository.full_name.ilike(full_name)).first()
    if not repo:
        repo = db.query(Repository).first()
    if not repo:
        raise HTTPException(status_code=404, detail="No matching indexed repository found for webhook.")

    event = await synchronization_service.synchronize_repository(
        db=db,
        repository=repo,
        trigger_source="github_webhook",
    )
    return {"webhook_processed": True, "sync_event": event}


@router.get("/{repo_id}/events")
def list_sync_events(repo_id: int, db: Session = Depends(get_db)):
    return {"events": synchronization_service.list_sync_events(db, repo_id)}
