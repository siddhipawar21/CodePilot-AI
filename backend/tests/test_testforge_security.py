"""
CodePilot AI - TestForge AI 2.0 Security & Reliability Test Suite
==================================================================
Automated security tests verifying:
1. Backend Human Approval Gate (token-based persistence, no frontend boolean trust).
2. Cryptographic Content Integrity (SHA-256 hash binding & modification invalidation).
3. Sandbox Isolation (Stripped safe_env, zero credential leakage, path traversal rejection).
4. Output Truncation & Process Timeouts.
5. Automatic Workspace Cleanup and SQLite Log Persistence.
"""

import hashlib
import os
import shutil
import time
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.core.database import Base, get_db
from app.main import app
from app.models.execution import TestApproval, TestExecution, TestResult
from app.models.file import RepositoryFile
from app.models.repository import Repository
from app.testing.test_executor import test_executor
from app.testing.test_generator import test_generator


TEST_DB_URL = "sqlite:///:memory:"


@pytest.fixture(scope="function")
def security_db():
    engine = create_engine(
        TEST_DB_URL,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = TestingSession()

    repo = Repository(
        name="security-vault-repo",
        owner="codepilot-test",
        full_name="codepilot-test/security-vault-repo",
        url="https://github.com/codepilot-test/security-vault-repo",
        status="ready",
    )
    db.add(repo)
    db.commit()
    db.refresh(repo)

    auth_code = (
        "def compute_hash(val: str) -> str:\n"
        "    import hashlib\n"
        "    return hashlib.sha256(val.encode()).hexdigest()\n"
    )
    auth_file = RepositoryFile(
        repository_id=repo.id,
        file_path="src/crypto/hasher.py",
        language="Python",
        line_count=len(auth_code.splitlines()),
        size_bytes=len(auth_code.encode()),
        content=auth_code,
        content_hash=hashlib.sha256(auth_code.encode()).hexdigest(),
        module_role="business_logic",
        symbols=[{"name": "compute_hash", "symbol_type": "function", "start_line": 1, "end_line": 3}],
        is_important=True,
    )
    db.add(auth_file)
    db.commit()

    def override_get_db():
        t_db = TestingSession()
        try:
            yield t_db
        finally:
            t_db.close()

    app.dependency_overrides[get_db] = override_get_db

    yield db, repo, auth_file

    app.dependency_overrides.pop(get_db, None)
    db.close()


def test_approval_record_persistence_on_generate(security_db):
    """
    Task 2 Audit: Verify POST /generate creates a backend TestApproval record
    with pending status and SHA-256 content hash.
    """
    db, repo, auth_file = security_db
    client = TestClient(app)

    res = client.post(
        "/api/v1/testing/generate",
        json={
            "repository_id": repo.id,
            "file_path": auth_file.file_path,
            "target_symbol": "compute_hash",
            "test_type": "unit",
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert "approval_token" in data
    assert data["approval_token"].startswith("tapp_")
    assert "content_hash" in data
    assert data["approval_status"] == "pending"

    # Verify directly in SQLite database
    approval_rec = db.query(TestApproval).filter(TestApproval.approval_token == data["approval_token"]).first()
    assert approval_rec is not None
    assert approval_rec.status == "pending"
    assert approval_rec.repository_id == repo.id
    assert approval_rec.target_file_path == auth_file.file_path
    expected_hash = hashlib.sha256(data["generated_test_code"].encode("utf-8")).hexdigest()
    assert approval_rec.content_hash == expected_hash


def test_unapproved_execution_blocked(security_db):
    """
    Task 2 Audit: An unapproved test (pending status) cannot execute under any circumstance.
    """
    db, repo, auth_file = security_db
    client = TestClient(app)

    gen_res = client.post(
        "/api/v1/testing/generate",
        json={
            "repository_id": repo.id,
            "file_path": auth_file.file_path,
            "target_symbol": "compute_hash",
            "test_type": "unit",
        },
    )
    token = gen_res.json()["approval_token"]
    code = gen_res.json()["generated_test_code"]

    # Try executing without calling /approve first
    exec_res = client.post(
        "/api/v1/testing/execute",
        json={
            "repository_id": repo.id,
            "file_path": auth_file.file_path,
            "target_symbol": "compute_hash",
            "test_type": "unit",
            "generated_test_code": code,
            "developer_approved": True,
            "approval_token": token,
        },
    )
    assert exec_res.status_code == 403
    assert "must be 'approved'" in exec_res.json()["detail"]


def test_forged_approval_token_blocked(security_db):
    """
    Task 2 Audit: Forged requests with developer_approved=True or invented token cannot execute.
    """
    db, repo, auth_file = security_db
    client = TestClient(app)

    # 1. Missing token
    exec_res_no_token = client.post(
        "/api/v1/testing/execute",
        json={
            "repository_id": repo.id,
            "file_path": auth_file.file_path,
            "target_symbol": "compute_hash",
            "test_type": "unit",
            "generated_test_code": "assert True",
            "developer_approved": True,
        },
    )
    assert exec_res_no_token.status_code == 403
    assert "Missing approval token" in exec_res_no_token.json()["detail"]

    # 2. Forged / non-existent token
    exec_res_fake_token = client.post(
        "/api/v1/testing/execute",
        json={
            "repository_id": repo.id,
            "file_path": auth_file.file_path,
            "target_symbol": "compute_hash",
            "test_type": "unit",
            "generated_test_code": "assert True",
            "developer_approved": True,
            "approval_token": "tapp_forged_hacker_token_00000000",
        },
    )
    assert exec_res_fake_token.status_code == 403
    assert "Invalid approval token" in exec_res_fake_token.json()["detail"]


def test_rejection_blocks_execution(security_db):
    """
    Task 2 Audit: Explicitly rejected test suite cannot execute and cannot be approved later.
    """
    db, repo, auth_file = security_db
    client = TestClient(app)

    gen_res = client.post(
        "/api/v1/testing/generate",
        json={
            "repository_id": repo.id,
            "file_path": auth_file.file_path,
            "target_symbol": "compute_hash",
            "test_type": "unit",
        },
    )
    token = gen_res.json()["approval_token"]
    code = gen_res.json()["generated_test_code"]

    # Reject
    rej_res = client.post(
        "/api/v1/testing/reject",
        json={"approval_token": token, "reviewer_note": "Suspicious pattern rejected"},
    )
    assert rej_res.status_code == 200
    assert rej_res.json()["status"] == "rejected"

    # Attempt to execute rejected suite
    exec_res = client.post(
        "/api/v1/testing/execute",
        json={
            "repository_id": repo.id,
            "file_path": auth_file.file_path,
            "target_symbol": "compute_hash",
            "test_type": "unit",
            "generated_test_code": code,
            "developer_approved": True,
            "approval_token": token,
        },
    )
    assert exec_res.status_code == 403
    assert "explicitly rejected" in exec_res.json()["detail"]


def test_content_modification_invalidates_approval(security_db):
    """
    Task 2 Audit: Modifying approved test content invalidates approval via SHA-256 mismatch.
    """
    db, repo, auth_file = security_db
    client = TestClient(app)

    gen_res = client.post(
        "/api/v1/testing/generate",
        json={
            "repository_id": repo.id,
            "file_path": auth_file.file_path,
            "target_symbol": "compute_hash",
            "test_type": "unit",
        },
    )
    token = gen_res.json()["approval_token"]
    code = gen_res.json()["generated_test_code"]

    # 1. Developer approves original code
    appr_res = client.post(
        "/api/v1/testing/approve",
        json={"approval_token": token, "test_code": code},
    )
    assert appr_res.status_code == 200
    assert appr_res.json()["status"] == "approved"

    # 2. Malicious tampering: code altered after approval
    tampered_code = code + "\n# Injected unauthorized malicious payload\nimport os; os.system('whoami')\n"

    exec_res = client.post(
        "/api/v1/testing/execute",
        json={
            "repository_id": repo.id,
            "file_path": auth_file.file_path,
            "target_symbol": "compute_hash",
            "test_type": "unit",
            "generated_test_code": tampered_code,
            "developer_approved": True,
            "approval_token": token,
        },
    )
    assert exec_res.status_code == 403
    assert "Content hash mismatch invalidates approval" in exec_res.json()["detail"]

    # Check status transitioned to "invalidated" in SQLite
    approval_rec = db.query(TestApproval).filter(TestApproval.approval_token == token).first()
    assert approval_rec.status == "invalidated"


def test_approved_execution_succeeds_and_marks_executed(security_db):
    """
    Task 2 & 1 Workflow: Legitimate generate -> approve -> execute flow succeeds.
    """
    db, repo, auth_file = security_db
    client = TestClient(app)

    gen_res = client.post(
        "/api/v1/testing/generate",
        json={
            "repository_id": repo.id,
            "file_path": auth_file.file_path,
            "target_symbol": "compute_hash",
            "test_type": "unit",
        },
    )
    token = gen_res.json()["approval_token"]
    code = gen_res.json()["generated_test_code"]

    valid_code = (
        "def test_compute_hash_contract():\n"
        "    import hashlib\n"
        "    assert hashlib.sha256(b'test').hexdigest() is not None\n"
    )

    # Approve with verified developer-reviewed code
    appr_res = client.post(
        "/api/v1/testing/approve",
        json={"approval_token": token, "test_code": valid_code, "reviewer_note": "LGTM"},
    )
    assert appr_res.status_code == 200
    assert appr_res.json()["status"] == "approved"
    assert appr_res.json()["content_hash"] == hashlib.sha256(valid_code.encode("utf-8")).hexdigest()

    # Execute
    exec_res = client.post(
        "/api/v1/testing/execute",
        json={
            "repository_id": repo.id,
            "file_path": auth_file.file_path,
            "target_symbol": "compute_hash",
            "test_type": "unit",
            "generated_test_code": valid_code,
            "developer_approved": True,
            "approval_token": token,
        },
    )
    assert exec_res.status_code == 200
    assert exec_res.json()["execution_status"] == "passed"
    assert exec_res.json()["passed_tests"] >= 1

    # DB status marked as executed
    approval_rec = db.query(TestApproval).filter(TestApproval.approval_token == token).first()
    assert approval_rec.status == "executed"
    assert approval_rec.executed_at is not None


def test_sandbox_secret_redaction(security_db):
    """
    Task 3 Sandbox Audit: Verify that host secrets (API keys, tokens) are never
    passed to the subprocess environment.
    """
    db, repo, auth_file = security_db

    # Inject mock secrets into host os.environ
    os.environ["OPENAI_API_KEY"] = "sk-proj-super-secret-host-key-12345"
    os.environ["GITHUB_TOKEN"] = "ghp_super_secret_github_token_67890"
    os.environ["DATABASE_URL"] = "postgresql://user:pass@secret-db.internal:5432/prod"
    os.environ["API_SECRET_KEY"] = "master_secret_credential"

    env_leak_test_code = (
        "import os\n"
        "def test_check_no_secrets():\n"
        "    env = os.environ\n"
        "    assert 'OPENAI_API_KEY' not in env\n"
        "    assert 'GITHUB_TOKEN' not in env\n"
        "    assert 'DATABASE_URL' not in env\n"
        "    assert 'API_SECRET_KEY' not in env\n"
        "    # Verify no secret keywords in environment keys\n"
        "    leaked = [k for k in env if any(s in k.upper() for s in ['KEY', 'SECRET', 'TOKEN', 'AUTH', 'CREDENTIAL'])]\n"
        "    assert len(leaked) == 0, f'Leaked environment variables: {leaked}'\n"
    )

    exec_record = test_executor.execute_approved_suite(
        db=db,
        repository_id=repo.id,
        repo_file=auth_file,
        target_symbol="compute_hash",
        test_type="unit",
        generated_test_code=env_leak_test_code,
        edge_cases_covered=["Environment secret leakage check"],
        cleanup_workspace=True,
    )
    assert exec_record.execution_status == "passed"
    assert exec_record.passed_tests >= 1


def test_sandbox_path_traversal_prevention(security_db):
    """
    Task 3 Sandbox Audit: Directory traversal attacks in file paths are rejected.
    """
    db, repo, auth_file = security_db

    traversal_paths = [
        "../../etc/passwd",
        "..\\..\\Windows\\System32\\config",
        "/etc/shadow",
        "../app/main.py",
        "src/../../../secret.txt",
    ]

    for bad_path in traversal_paths:
        with pytest.raises(ValueError, match="Directory traversal detected"):
            test_executor.sanitize_path(bad_path)


def test_sandbox_output_truncation(security_db):
    """
    Task 3 Sandbox Audit: Truncates excessive terminal output safely at 40,000 chars.
    """
    huge_output = "A" * 80000
    truncated = test_executor._truncate_output(huge_output, max_chars=40000)
    assert len(truncated) < 50000
    assert "[Output truncated:" in truncated
    assert "characters omitted" in truncated


def test_sandbox_workspace_cleanup_and_sqlite_persistence(security_db):
    """
    Task 3 Sandbox Audit:
    - Temporary directory is deleted after execution.
    - Execution logs survive in SQLite.
    """
    db, repo, auth_file = security_db

    test_code = (
        "def test_sample():\n"
        "    assert 42 == 42\n"
    )
    exec_record = test_executor.execute_approved_suite(
        db=db,
        repository_id=repo.id,
        repo_file=auth_file,
        target_symbol="compute_hash",
        test_type="unit",
        generated_test_code=test_code,
        edge_cases_covered=["Cleanup validation"],
        cleanup_workspace=True,
    )

    # 1. Workspace run directory must be gone
    run_id = exec_record.isolated_workspace_path.split("://")[-1]
    run_dir = Path(settings.ISOLATED_WORKSPACE_DIR) / run_id
    assert not run_dir.exists(), f"Workspace directory {run_dir} should have been deleted!"

    # 2. SQLite record must be intact
    persisted = db.query(TestExecution).filter(TestExecution.id == exec_record.id).first()
    assert persisted is not None
    assert persisted.total_tests >= 1
    assert persisted.passed_tests >= 1
    assert persisted.execution_status == "passed"
    assert len(persisted.results) >= 1
    assert persisted.results[0].status == "passed"
