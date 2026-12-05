from typing import Any, Dict
from sqlalchemy.orm import Session

from app.architecture.analyzer import architecture_analyzer
from app.models.repository import Repository


class RepositoryArchitectureAgent:
    """
    Backward-compatible facade delegating to the Phase 6 ArchitectureIntelligenceAnalyzer.
    Extracts interactive React Flow architecture graphs, call graphs, class inheritance,
    API endpoint maps, frontend-backend connections, DB relationships, circular dependencies,
    and architecture risks from indexed RepositoryFile records.
    """

    def build_architecture_graph(self, db: Session, repository: Repository) -> Dict[str, Any]:
        return architecture_analyzer.build_full_architecture(db, repository)


repository_agent = RepositoryArchitectureAgent()
