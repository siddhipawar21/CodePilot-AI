from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.execution import SecurityAuditRecord
from app.security_auditor.engine import security_auditor
from app.services.repository_service import repository_service

router = APIRouter(prefix="/security", tags=["AI Security Auditor"])


class SecurityScanRequest(BaseModel):
    repository_id: int


@router.post("/scan")
def run_security_scan(payload: SecurityScanRequest, db: Session = Depends(get_db)):
    repo = repository_service.get_repository(db, payload.repository_id)
    if not repo:
        raise HTTPException(status_code=404, detail=f"Repository #{payload.repository_id} not found.")
    record = security_auditor.scan_repository(db, repo)
    return security_auditor.serialize_record(record)


@router.get("/{repo_id}/latest")
def get_latest_security_audit(repo_id: int, db: Session = Depends(get_db)):
    rec = (
        db.query(SecurityAuditRecord)
        .filter(SecurityAuditRecord.repository_id == repo_id)
        .order_by(SecurityAuditRecord.created_at.desc())
        .first()
    )
    if not rec:
        return {"record": None}
    return {"record": security_auditor.serialize_record(rec)}


@router.get("/{repo_id}/history")
def get_security_audit_history(repo_id: int, limit: int = 10, db: Session = Depends(get_db)):
    records = (
        db.query(SecurityAuditRecord)
        .filter(SecurityAuditRecord.repository_id == repo_id)
        .order_by(SecurityAuditRecord.created_at.desc())
        .limit(limit)
        .all()
    )
    return {"history": [security_auditor.serialize_record(r) for r in records]}
