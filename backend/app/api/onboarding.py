from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agents.onboarding_agent import LEARNING_PATHS, onboarding_agent
from app.core.database import get_db
from app.models.repository import OnboardingGuide
from app.services.repository_service import repository_service

router = APIRouter(prefix="/onboarding", tags=["Developer Onboarding"])


class GenerateOnboardingRequest(BaseModel):
    repository_id: int
    learning_path: str = Field(default="Full-Stack Developer")
    experience_level: str = Field(default="Intermediate")
    preferred_language: str = Field(default="Python")
    area_of_interest: str = Field(default="Full-Stack Architecture")
    contribution_type: str = Field(default="Feature Development")


class OnboardingQuestionRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=1500)


def _serialize_guide(g: OnboardingGuide) -> dict:
    rich_extra = {}
    if g.execution_flow and isinstance(g.execution_flow, list) and len(g.execution_flow) > 0:
        first = g.execution_flow[0]
        if isinstance(first, dict) and isinstance(first.get("rich_payload"), dict):
            rich_extra = first["rich_payload"]

    return {
        "id": g.id,
        "repository_id": g.repository_id,
        "learning_path": rich_extra.get("learning_path") or g.area_of_interest or "Full-Stack Developer",
        "available_learning_paths": list(LEARNING_PATHS.keys()),
        "experience_level": g.experience_level,
        "preferred_language": g.preferred_language,
        "area_of_interest": g.area_of_interest,
        "contribution_type": g.contribution_type,
        "overview": g.overview,
        "architecture_explanation": g.architecture_explanation,
        "setup_steps": g.setup_steps or [],
        "execution_flow": g.execution_flow or [],
        "important_files": g.important_files or [],
        "key_modules": g.key_modules or [],
        "learning_sequence": g.learning_sequence or [],
        "starter_tasks": g.starter_tasks or [],
        "citations": g.citations or [],
        "technology_stack": rich_extra.get("technology_stack", {}),
        "entry_points": rich_extra.get("entry_points", []),
        "installation_instructions": rich_extra.get("installation_instructions", []),
        "environment_variables": rich_extra.get("environment_variables", []),
        "database_architecture": rich_extra.get("database_architecture", {"tables": [], "relationships": []}),
        "api_documentation": rich_extra.get("api_documentation", []),
        "authentication_flow": rich_extra.get("authentication_flow", {"detected": False, "summary": "", "files": []}),
        "testing_instructions": rich_extra.get("testing_instructions", []),
        "deployment_instructions": rich_extra.get("deployment_instructions", []),
        "created_at": g.created_at.isoformat() if g.created_at else None,
    }


@router.post("/generate")
def generate_onboarding_guide(payload: GenerateOnboardingRequest, db: Session = Depends(get_db)):
    repo = repository_service.get_repository(db, payload.repository_id)
    if not repo:
        raise HTTPException(status_code=404, detail=f"Repository #{payload.repository_id} not found.")

    guide = onboarding_agent.generate_guide(
        db=db,
        repository=repo,
        experience_level=payload.experience_level,
        preferred_language=payload.preferred_language,
        area_of_interest=payload.area_of_interest,
        contribution_type=payload.contribution_type,
        learning_path=payload.learning_path,
    )
    return _serialize_guide(guide)


@router.get("/{repo_id}")
def list_onboarding_guides(repo_id: int, db: Session = Depends(get_db)):
    guides = (
        db.query(OnboardingGuide)
        .filter(OnboardingGuide.repository_id == repo_id)
        .order_by(OnboardingGuide.created_at.desc())
        .limit(5)
        .all()
    )
    return {"guides": [_serialize_guide(g) for g in guides]}


@router.post("/{repo_id}/ask")
def ask_onboarding_question(
    repo_id: int,
    payload: OnboardingQuestionRequest,
    db: Session = Depends(get_db),
):
    repo = repository_service.get_repository(db, repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail=f"Repository #{repo_id} not found.")
    return onboarding_agent.ask_onboarding_question(db, repo, payload.question.strip())
