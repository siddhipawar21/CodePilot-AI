from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.architecture.analyzer import architecture_analyzer
from app.core.database import get_db
from app.services.repository_service import repository_service

router = APIRouter(prefix="/architecture", tags=["Architecture Intelligence"])


class ArchitectureQuestionRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=1500)


@router.get("/{repo_id}")
def get_architecture_graph(repo_id: int, db: Session = Depends(get_db)):
    repo = repository_service.get_repository(db, repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail=f"Repository #{repo_id} not found.")
    return architecture_analyzer.build_full_architecture(db, repo)


@router.post("/{repo_id}/ask")
def ask_architecture_question(
    repo_id: int,
    payload: ArchitectureQuestionRequest,
    db: Session = Depends(get_db),
):
    repo = repository_service.get_repository(db, repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail=f"Repository #{repo_id} not found.")
    return architecture_analyzer.ask_architecture_question(db, repo, payload.question.strip())
