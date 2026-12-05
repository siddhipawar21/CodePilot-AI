from typing import Any, Dict
from sqlalchemy.orm import Session

from app.models.repository import Repository
from app.bug_detective.engine import bug_detective_engine


class CodeAnalysisAgent:
    """
    Performs static bug investigation, code smell detection, and quality analysis across
    indexed repository files with exact file and line citations.
    Delegates to BugDetectiveEngine for deep multi-language intelligence.
    """

    def analyze_repository_quality(self, db: Session, repository: Repository) -> Dict[str, Any]:
        return bug_detective_engine.investigate(
            db=db,
            repository=repository,
            mode="repo",
            generate_fixes=True,
            generate_regression_tests=True,
        )


analysis_agent = CodeAnalysisAgent()
