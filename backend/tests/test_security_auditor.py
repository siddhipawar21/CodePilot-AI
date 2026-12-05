import hashlib
from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.main import app
from app.models.file import RepositoryFile
from app.models.repository import Repository


def _seed_vulnerable_repo(db):
    old = db.query(Repository).filter(Repository.full_name == "codepilot-test/sec-audit-test").first()
    if old:
        db.delete(old)
        db.commit()

    repo = Repository(
        name="sec-audit-test",
        owner="codepilot-test",
        full_name="codepilot-test/sec-audit-test",
        url="https://github.com/codepilot-test/sec-audit-test",
        description="Controlled vulnerable repo for security auditor tests",
        primary_language="Python",
        languages={"Python": 80.0, "TypeScript": 20.0},
        frameworks=["FastAPI", "React"],
        status="ready",
    )
    db.add(repo)
    db.flush()

    secret_token = "sk-live-SUPERSECRETVALUE998877665544"
    py_vuln = f'''import os, subprocess, pickle, hashlib
API_KEY = "{secret_token}"

def get_user(db, user_id):
    return db.execute(f"SELECT * FROM users WHERE id = {{user_id}}")

def run_cmd(cmd):
    return subprocess.run(cmd, shell=True)

def load_blob(raw):
    return pickle.loads(raw)

def read_user_file(filename):
    return open(f"/data/uploads/{{filename}}").read()

def hash_pwd(password):
    return hashlib.md5(password.encode()).hexdigest()

def check_jwt(token):
    return decode(token, algorithms=["none"])

def make_world_writable(p):
    os.chmod(p, 0o777)

DEBUG = True
'''
    tsx_vuln = '''export function Banner({ html }: { html: string }) {
  return <div dangerouslySetInnerHTML={{ __html: html }} />;
}
'''
    reqs = '''pyyaml==5.3.1
requests==2.28.0
fastapi==0.100.0
'''

    for fp, lang, role, content in [
        ("backend/vuln.py", "Python", "service", py_vuln),
        ("frontend/Banner.tsx", "TypeScript", "frontend", tsx_vuln),
        ("backend/requirements.txt", "Text", "config", reqs),
    ]:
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
                symbols=[],
                is_important=True,
            )
        )
    db.commit()
    db.refresh(repo)
    return repo, secret_token


def test_security_auditor_detects_vulnerabilities_and_redacts_secrets():
    db = SessionLocal()
    repo_id = None
    secret_token = ""
    try:
        repo, secret_token = _seed_vulnerable_repo(db)
        repo_id = repo.id
    finally:
        db.close()

    client = TestClient(app)
    try:
        res = client.post("/api/v1/security/scan", json={"repository_id": repo_id})
        assert res.status_code == 200
        body = res.json()

        assert body["files_scanned"] == 3
        assert body["total_findings"] >= 8
        assert body["critical_count"] >= 3
        assert body["risk_level"] == "critical"

        categories = {f["category"] for f in body["findings"]}
        assert "Hardcoded Secrets" in categories
        assert "SQL Injection" in categories
        assert "Command Injection" in categories
        assert "Unsafe Deserialization" in categories
        assert "Cross-Site Scripting (XSS)" in categories
        assert "Vulnerable Dependencies" in categories
        assert "Insecure Authentication" in categories

        # CRITICAL SECURITY INVARIANT: Raw secret must NEVER appear anywhere in API response!
        raw_response_text = str(body)
        assert secret_token not in raw_response_text
        assert "SUPERSECRETVALUE" not in raw_response_text

        # Verify history & latest endpoints
        latest = client.get(f"/api/v1/security/{repo_id}/latest")
        assert latest.status_code == 200
        assert latest.json()["record"]["id"] == body["id"]

        hist = client.get(f"/api/v1/security/{repo_id}/history")
        assert hist.status_code == 200
        assert len(hist.json()["history"]) >= 1
    finally:
        db = SessionLocal()
        try:
            r = db.query(Repository).filter(Repository.id == repo_id).first()
            if r:
                db.delete(r)
                db.commit()
        finally:
            db.close()
