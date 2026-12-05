"""FastAPI Routers for CodePilot AI."""
from app.api import (
    ai,
    architecture,
    chat,
    github_actions,
    onboarding,
    repositories,
    synchronization,
    testing,
)

__all__ = [
    "ai",
    "architecture",
    "chat",
    "github_actions",
    "onboarding",
    "repositories",
    "synchronization",
    "testing",
]
