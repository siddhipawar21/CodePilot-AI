from typing import Any, Dict, List


class PlanningAgent:
    """Decomposes developer questions into retrieval filters and multi-step execution plans."""

    def create_plan(self, question: str) -> Dict[str, Any]:
        q_lower = question.lower()
        intent = "code_understanding"
        preferred_roles: List[str] = []

        if any(k in q_lower for k in ("architecture", "overview", "structure", "module", "connect")):
            intent = "architecture_analysis"
            preferred_roles = ["api", "service", "intelligence", "model"]
        elif any(k in q_lower for k in ("auth", "security", "token", "permission", "rate limit", "validation")):
            intent = "security_and_auth"
            preferred_roles = ["config", "api", "intelligence"]
        elif any(k in q_lower for k in ("endpoint", "route", "api", "rest", "request", "response")):
            intent = "api_discovery"
            preferred_roles = ["api"]
        elif any(k in q_lower for k in ("database", "model", "schema", "table", "sqlalchemy", "query")):
            intent = "database_inspection"
            preferred_roles = ["model", "config"]
        elif any(k in q_lower for k in ("first", "onboard", "start", "contribute", "new feature")):
            intent = "onboarding_and_contribution"
            preferred_roles = ["docs", "api", "service"]
        elif any(k in q_lower for k in ("test", "bug", "error", "fail", "coverage")):
            intent = "testing_and_quality"
            preferred_roles = ["test", "service", "intelligence"]

        return {
            "agent": "PlanningAgent",
            "intent": intent,
            "preferred_roles": preferred_roles,
            "steps": [
                f"Classify developer query intent as '{intent}'",
                "Execute hybrid Qdrant vector + lexical symbol retrieval scoped to active repository",
                "Rerank candidate chunks by symbol signature, path alignment, and docstring overlap",
                "Synthesize source-grounded response and verify exact file/line citations",
            ],
        }


planning_agent = PlanningAgent()
