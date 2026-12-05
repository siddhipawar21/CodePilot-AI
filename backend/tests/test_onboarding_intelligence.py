import hashlib
from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.main import app
from app.models.file import RepositoryFile
from app.models.repository import Repository


def test_onboarding_intelligence_grounded_sections_and_no_secret_leak():
    db = SessionLocal()
    repo_id = None
    try:
        old = db.query(Repository).filter(Repository.full_name == "codepilot-test/onboard-test").first()
        if old:
            db.delete(old)
            db.commit()

        repo = Repository(
            name="onboard-test",
            owner="codepilot-test",
            full_name="codepilot-test/onboard-test",
            url="https://github.com/codepilot-test/onboard-test",
            description="Sample repo for Phase 8 onboarding intelligence",
            primary_language="Python",
            languages={"Python": 60.0, "TypeScript": 40.0},
            frameworks=["FastAPI", "Next.js"],
            status="ready",
        )
        db.add(repo)
        db.flush()
        repo_id = repo.id

        samples = [
            ("backend/app/main.py", "Python", "api", "import os\nfrom fastapi import FastAPI\napp = FastAPI()\nDB = os.getenv('CUSTOM_DB_URL')\n@app.get('/items')\ndef list_items():\n    return []\n"),
            ("backend/requirements.txt", "Text", "config", "fastapi==0.115.0\npytest==8.0.0\n"),
            ("frontend/package.json", "JSON", "config", '{"name":"ui","scripts":{"test":"vitest run","typecheck":"tsc --noEmit"}}'),
            (".env.example", "Text", "config", "CUSTOM_DB_URL=sqlite:///demo.db\nAPP_SECRET_KEY=replace_me\n"),
            ("docker-compose.yml", "YAML", "config", "version: '3.9'\nservices:\n  api:\n    build: .\n"),
            ("backend/tests/test_items.py", "Python", "test", "def test_smoke():\n    assert True\n"),
        ]
        for fp, lang, role, content in samples:
            db.add(
                RepositoryFile(
                    repository_id=repo.id,
                    file_path=fp,
                    language=lang,
                    module_role=role,
                    line_count=len(content.splitlines()),
                    size_bytes=len(content.encode("utf-8")),
                    content_hash=hashlib.sha256(content.encode("utf-8")).hexdigest(),
                    content=content,
                    imports=[],
                    symbols=[{"name": "list_items", "symbol_type": "function", "start_line": 5, "end_line": 7}] if "main.py" in fp else [],
                    is_important=True,
                )
            )
        db.commit()
    finally:
        db.close()

    client = TestClient(app)
    try:
        res = client.post(
            "/api/v1/onboarding/generate",
            json={
                "repository_id": repo_id,
                "learning_path": "Backend Developer",
                "experience_level": "Beginner",
                "preferred_language": "Python",
            },
        )
        assert res.status_code == 200
        body = res.json()

        assert body["learning_path"] == "Backend Developer"
        assert "Beginner Developer" in body["available_learning_paths"]
        assert "AI/ML Developer" in body["available_learning_paths"]
        assert len(body["installation_instructions"]) >= 3
        assert any("pip install -r backend/requirements.txt" in s["command"] for s in body["installation_instructions"])
        assert any("npm install" in s["command"] for s in body["installation_instructions"])

        env_names = {e["name"] for e in body["environment_variables"]}
        assert "CUSTOM_DB_URL" in env_names
        assert "APP_SECRET_KEY" in env_names
        # Ensure values are NOT leaked
        assert "replace_me" not in str(body["environment_variables"])

        assert len(body["api_documentation"]) >= 1
        assert len(body["testing_instructions"]) >= 2
        assert any(d["method"] == "Docker Compose" for d in body["deployment_instructions"])
        assert len(body["starter_tasks"]) >= 1

        # Ask onboarding assistant
        ask = client.post(
            f"/api/v1/onboarding/{repo_id}/ask",
            json={"question": "What API endpoint is defined in backend/app/main.py?"},
        )
        assert ask.status_code == 200
        assert "answer" in ask.json()
    finally:
        db = SessionLocal()
        try:
            r = db.query(Repository).filter(Repository.id == repo_id).first()
            if r:
                db.delete(r)
                db.commit()
        finally:
            db.close()
