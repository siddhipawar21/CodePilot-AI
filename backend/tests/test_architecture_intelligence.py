import hashlib
import pytest
from fastapi.testclient import TestClient

from app.architecture.analyzer import architecture_analyzer
from app.core.database import SessionLocal
from app.main import app
from app.models.file import RepositoryFile
from app.models.repository import Repository


def _seed_arch_repo(db):
    repo = Repository(
        name="arch-test-repo",
        owner="codepilot-test",
        full_name="codepilot-test/arch-test-repo",
        url="https://github.com/codepilot-test/arch-test-repo",
        description="Test repo for architecture intelligence",
        primary_language="Python",
        languages={"Python": 70.0, "TypeScript": 30.0},
        frameworks=["FastAPI", "SQLAlchemy", "React"],
        status="ready",
    )
    db.add(repo)
    db.flush()

    files_spec = [
        (
            "backend/app/main.py",
            "Python",
            "api",
            ["app.api.users", "app.services.auth_service"],
            """from fastapi import FastAPI
from app.api.users import router
app = FastAPI()
app.include_router(router)
""",
        ),
        (
            "backend/app/api/users.py",
            "Python",
            "api",
            ["app.services.auth_service", "app.models.user"],
            """from fastapi import APIRouter
from app.services.auth_service import authenticate_user
router = APIRouter(prefix="/users")

@router.post("/login")
def login_user(username: str):
    return authenticate_user(username)
""",
        ),
        (
            "backend/app/services/auth_service.py",
            "Python",
            "service",
            ["app.models.user", "app.services.cycle_helper"],
            """from app.models.user import UserModel
from app.services.cycle_helper import helper_check

class BaseAuth:
    pass

class TokenAuth(BaseAuth):
    def verify(self):
        return helper_check()

def authenticate_user(username: str):
    return helper_check()
""",
        ),
        (
            "backend/app/services/cycle_helper.py",
            "Python",
            "service",
            ["app.services.auth_service"],
            """from app.services.auth_service import TokenAuth

def helper_check():
    return True
""",
        ),
        (
            "backend/app/models/user.py",
            "Python",
            "model",
            ["app.core.database"],
            """from sqlalchemy import Column, Integer, String, ForeignKey
from sqlalchemy.orm import relationship
from app.core.database import Base

class OrgModel(Base):
    __tablename__ = "orgs"
    id = Column(Integer, primary_key=True)

class UserModel(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    org_id = Column(Integer, ForeignKey("orgs.id"))
    org = relationship("OrgModel")
""",
        ),
        (
            "frontend/src/lib/api.ts",
            "TypeScript",
            "frontend",
            [],
            """export async function login(username: string) {
  return fetch("/api/v1/users/login", { method: "POST" });
}
""",
        ),
    ]

    for fp, lang, role, imps, content in files_spec:
        rf = RepositoryFile(
            repository_id=repo.id,
            file_path=fp,
            language=lang,
            module_role=role,
            line_count=len(content.splitlines()),
            size_bytes=len(content.encode("utf-8")),
            content_hash=hashlib.sha256(content.encode("utf-8")).hexdigest(),
            content=content,
            imports=imps,
            symbols=[{"name": fp.split("/")[-1], "symbol_type": "function", "start_line": 1, "end_line": 5}],
            is_important=True,
        )
        db.add(rf)
    db.commit()
    db.refresh(repo)
    return repo


def test_architecture_intelligence_extracts_all_maps_and_cycles():
    db = SessionLocal()
    repo = None
    try:
        # Clean up any leftover from earlier test runs
        old = db.query(Repository).filter(Repository.full_name == "codepilot-test/arch-test-repo").first()
        if old:
            db.delete(old)
            db.commit()

        repo = _seed_arch_repo(db)
        arch = architecture_analyzer.build_full_architecture(db, repo)

        assert arch["stats"]["total_files"] == 6
        assert arch["stats"]["verified_edges"] >= 3

        # Circular dependency detected between auth_service.py <-> cycle_helper.py
        assert len(arch["circular_dependencies"]) >= 1
        cycle_joined = " ".join(" -> ".join(c) for c in arch["circular_dependencies"])
        assert "auth_service.py" in cycle_joined and "cycle_helper.py" in cycle_joined

        # API endpoints extracted
        endpoints = arch["api_endpoints"]
        assert any(ep["method"] == "POST" and "/users/login" in ep["path"] for ep in endpoints)

        # Frontend-to-backend confirmed connection
        fe_be = arch["frontend_backend_map"]
        assert fe_be["confirmed_count"] >= 1
        assert any(c["verified"] is True and "/users/login" in c["endpoint"] for c in fe_be["connections"])

        # Class inheritance graph
        cls_edges = arch["class_inheritance"]["edges"]
        assert any(e["source"] == "TokenAuth" and e["target"] == "BaseAuth" for e in cls_edges)

        # Database relationships
        db_map = arch["database_map"]
        assert len(db_map["tables"]) == 2
        assert any(r["source_table"] == "users" and r["target_table"] == "orgs" for r in db_map["relationships"])

        # Function call graph
        assert arch["call_graph"]["stats"]["total_edges"] >= 1

        # Architecture risks include circular dependency
        assert any(r["category"] == "Circular Dependency" for r in arch["architecture_risks"])

        # Entry points detected
        assert any("main.py" in ep["file_path"] for ep in arch["entry_points"])
    finally:
        if repo:
            db.delete(repo)
            db.commit()
        db.close()


def test_architecture_api_and_natural_language_qa():
    db = SessionLocal()
    repo = None
    try:
        old = db.query(Repository).filter(Repository.full_name == "codepilot-test/arch-test-repo").first()
        if old:
            db.delete(old)
            db.commit()
        repo = _seed_arch_repo(db)
        repo_id = repo.id
    finally:
        db.close()

    client = TestClient(app)
    try:
        res = client.get(f"/api/v1/architecture/{repo_id}")
        assert res.status_code == 200
        body = res.json()
        assert body["repository_id"] == repo_id
        assert "circular_dependencies" in body
        assert "database_map" in body
        assert "api_endpoints" in body

        ask_res = client.post(
            f"/api/v1/architecture/{repo_id}/ask",
            json={"question": "Where is authentication implemented and how do users log in?"},
        )
        assert ask_res.status_code == 200
        ask_body = ask_res.json()
        assert "answer" in ask_body
        assert "architecture_snapshot" in ask_body
        assert ask_body["architecture_snapshot"]["total_files"] == 6
    finally:
        db = SessionLocal()
        try:
            r = db.query(Repository).filter(Repository.id == repo_id).first()
            if r:
                db.delete(r)
                db.commit()
        finally:
            db.close()
