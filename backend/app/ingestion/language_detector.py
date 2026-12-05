from pathlib import Path
from typing import Dict, List, Optional

EXTENSION_TO_LANGUAGE: Dict[str, str] = {
    ".py": "Python",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".mjs": "JavaScript",
    ".cjs": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".java": "Java",
    ".c": "C",
    ".h": "C",
    ".cpp": "C++",
    ".cc": "C++",
    ".cxx": "C++",
    ".hpp": "C++",
    ".go": "Go",
    ".rs": "Rust",
    ".rb": "Ruby",
    ".rake": "Ruby",
    ".php": "PHP",
    ".phtml": "PHP",
    ".php5": "PHP",
    ".md": "Markdown",
    ".mdx": "Markdown",
    ".json": "JSON",
    ".yaml": "YAML",
    ".yml": "YAML",
}


def detect_language(file_path: str) -> Optional[str]:
    """Detect supported programming/markup language from file extension."""
    ext = Path(file_path).suffix.lower()
    return EXTENSION_TO_LANGUAGE.get(ext)


def detect_module_role(file_path: str) -> str:
    """Classify a file's architectural layer/role from its path and naming."""
    lower = file_path.replace("\\", "/").lower()
    name = Path(lower).name

    if any(seg in lower for seg in ("test", "tests", "__tests__", "spec")) or name.startswith("test_"):
        return "test"
    if any(seg in lower for seg in ("/api/", "/routes/", "/routers/", "/controllers/", "/endpoints/")):
        return "api"
    if any(seg in lower for seg in ("/models/", "/schemas/", "/entities/", "models.py", "schema.prisma")):
        return "model"
    if any(seg in lower for seg in ("/services/", "/usecases/", "service.py", "service.ts")):
        return "service"
    if any(seg in lower for seg in ("/agents/", "/mcp/", "/rag/", "/ingestion/")):
        return "intelligence"
    if any(seg in lower for seg in ("/components/", "/pages/", "/app/", "/views/", "/ui/")):
        return "frontend"
    if any(seg in lower for seg in ("config", "settings", "database", "security", ".json", ".yaml", ".yml")):
        return "config"
    if lower.endswith(".md") or "docs/" in lower or "readme" in lower:
        return "docs"
    return "module"


def is_important_file(file_path: str) -> bool:
    """Identify high-priority architectural entrypoints and configuration files."""
    lower = file_path.replace("\\", "/").lower()
    name = Path(lower).name
    important_names = {
        "main.py",
        "app.py",
        "server.py",
        "index.ts",
        "index.js",
        "page.tsx",
        "layout.tsx",
        "package.json",
        "requirements.txt",
        "pyproject.toml",
        "dockerfile",
        "docker-compose.yml",
        "readme.md",
        "config.py",
        "database.py",
        "security.py",
        "orchestrator.py",
    }
    if name in important_names:
        return True
    if any(seg in lower for seg in ("/api/", "/core/", "/rag/", "/agents/", "/mcp/")):
        return True
    return False


def detect_frameworks(files: List[Dict[str, str]]) -> List[str]:
    """Detect frameworks and libraries from repository file paths and contents."""
    found = set()
    for f in files:
        path = f.get("file_path", "").lower()
        content = f.get("content", "").lower()

        if "fastapi" in content:
            found.add("FastAPI")
        if "sqlalchemy" in content:
            found.add("SQLAlchemy")
        if "pydantic" in content:
            found.add("Pydantic")
        if "qdrant" in content:
            found.add("Qdrant")
        if "openai" in content:
            found.add("OpenAI")
        if "next" in content and path.endswith("package.json"):
            found.add("Next.js")
        if "react" in content and path.endswith("package.json"):
            found.add("React")
        if "tailwindcss" in content or "tailwind.config" in path:
            found.add("Tailwind CSS")
        if "@xyflow/react" in content or "reactflow" in content:
            found.add("React Flow")
        if "pytest" in content:
            found.add("Pytest")
        if "vitest" in content or "jest" in content:
            found.add("Vitest / Jest")
        if "flask" in content:
            found.add("Flask")
        if "django" in content:
            found.add("Django")
        if "express" in content and path.endswith("package.json"):
            found.add("Express")
        if "tree-sitter" in content or "tree_sitter" in content:
            found.add("Tree-sitter")

    return sorted(found)
