"""
CodePilot AI - Phase 2 Bug Detective Test Suite
===============================================
Tests autonomous bug detection across languages, stack trace correlation,
execution flow analysis, confirmed vs risk classification, fix generation,
and API endpoints.
"""

import hashlib
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.main import app
from app.models import Repository, RepositoryFile, User
from app.bug_detective.engine import bug_detective_engine


# In-memory SQLite for test isolation
TEST_DB_URL = "sqlite:///:memory:"
test_engine = create_engine(
    TEST_DB_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


@pytest.fixture(scope="module")
def db_session():
    Base.metadata.create_all(bind=test_engine)
    db = TestingSessionLocal()

    # Create dummy user
    user = User(
        username="bug_hunter",
        email="hunter@codepilot.ai",
        role="qa_lead",
        experience_level="Senior",
        preferred_language="Python",
    )
    db.add(user)
    db.commit()

    # Create test repository
    repo = Repository(
        name="test-polyglot-repo",
        full_name="codepilot-test/test-polyglot-repo",
        owner="codepilot-test",
        url="https://github.com/codepilot-test/test-polyglot-repo",
        default_branch="main",
        status="ready",
        file_count=5,
        primary_language="Python",
    )
    db.add(repo)
    db.commit()

    # Add sample multi-language files with intentional bugs & edge cases
    # 1. Python file with mutable default & silent exception
    py_code = """import os
import logging
logger = logging.getLogger(__name__)

def append_to_cache(item, cache=[]):
    cache.append(item)
    return cache

def divide_elements(values, total):
    try:
        avg = total / len(values)
        return avg
    except:
        pass
    return 0
"""
    db.add(
        RepositoryFile(
            repository_id=repo.id,
            file_path="src/service.py",
            language="Python",
            module_role="service",
            line_count=len(py_code.splitlines()),
            content=py_code,
            content_hash=hashlib.sha256(py_code.encode()).hexdigest(),
            symbols=[
                {"name": "append_to_cache", "symbol_type": "function", "start_line": 5, "end_line": 7},
                {"name": "divide_elements", "symbol_type": "function", "start_line": 9, "end_line": 16},
            ],
            is_important=True,
        )
    )

    # 2. TypeScript file with loose equality and empty catch
    ts_code = """export class PaymentService {
    public verifyTransaction(status: any): boolean {
        if (status == 0) {
            return false;
        }
        return true;
    }

    public async processRefund(id: string) {
        try {
            await this.callGateway(id);
        } catch (err) {}
    }

    private async callGateway(id: string) {}
}
"""
    db.add(
        RepositoryFile(
            repository_id=repo.id,
            file_path="src/payment.ts",
            language="TypeScript",
            module_role="service",
            line_count=len(ts_code.splitlines()),
            content=ts_code,
            content_hash=hashlib.sha256(ts_code.encode()).hexdigest(),
            symbols=[
                {"name": "PaymentService", "symbol_type": "class", "start_line": 1, "end_line": 17},
                {"name": "PaymentService.verifyTransaction", "symbol_type": "method", "start_line": 2, "end_line": 7},
                {"name": "PaymentService.processRefund", "symbol_type": "method", "start_line": 9, "end_line": 14},
            ],
            is_important=True,
        )
    )

    # 3. C++ file with unsafe strcpy
    cpp_code = """#include <cstring>

void copy_user_token(const char* input, char* buffer) {
    strcpy(buffer, input);
}
"""
    db.add(
        RepositoryFile(
            repository_id=repo.id,
            file_path="src/native_auth.cpp",
            language="C++",
            module_role="security",
            line_count=len(cpp_code.splitlines()),
            content=cpp_code,
            content_hash=hashlib.sha256(cpp_code.encode()).hexdigest(),
            symbols=[
                {"name": "copy_user_token", "symbol_type": "function", "start_line": 3, "end_line": 5},
            ],
            is_important=False,
        )
    )

    # 4. Related test file
    test_code = """import pytest
from src.service import append_to_cache

def test_cache():
    res = append_to_cache("a")
    assert "a" in res
"""
    db.add(
        RepositoryFile(
            repository_id=repo.id,
            file_path="tests/test_service.py",
            language="Python",
            module_role="test",
            line_count=len(test_code.splitlines()),
            content=test_code,
            content_hash=hashlib.sha256(test_code.encode()).hexdigest(),
            symbols=[{"name": "test_cache", "symbol_type": "function", "start_line": 4, "end_line": 6}],
            is_important=False,
        )
    )

    db.commit()
    yield db
    db.close()


@pytest.fixture(scope="module")
def client(db_session):
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def test_bug_detective_repository_scan(db_session):
    repo = db_session.query(Repository).first()
    res = bug_detective_engine.investigate(
        db=db_session,
        repository=repo,
        mode="repo",
        generate_fixes=True,
        generate_regression_tests=True,
    )

    assert res["repository_id"] == repo.id
    assert res["health_score"] > 0
    assert res["total_files_scanned"] >= 4
    assert res["total_findings"] >= 3

    # Check for confirmed mutable default finding in Python
    mut_finding = next((f for f in res["findings"] if "Mutable default" in f["title"]), None)
    assert mut_finding is not None
    assert mut_finding["severity"] == "high"
    assert mut_finding["confidence"] == "high"
    assert mut_finding["status"] == "confirmed"
    assert mut_finding["file_path"] == "src/service.py"
    assert mut_finding["start_line"] == 5
    assert "tests/test_service.py" in mut_finding["related_tests"]
    assert "--- a/src/service.py" in mut_finding["suggested_fix"]
    assert "def test_regression_5" in mut_finding["regression_test"]

    # Check for silent exception finding
    exc_finding = next((f for f in res["findings"] if "Silent exception" in f["title"]), None)
    assert exc_finding is not None
    assert exc_finding["status"] == "confirmed"

    # Check for C++ unsafe strcpy finding
    cpp_finding = next((f for f in res["findings"] if "Unsafe buffer copy" in f["title"]), None)
    assert cpp_finding is not None
    assert cpp_finding["severity"] == "critical"
    assert cpp_finding["file_path"] == "src/native_auth.cpp"


def test_bug_detective_targeted_files_and_function(db_session):
    repo = db_session.query(Repository).first()

    # 1. Target specific file
    file_res = bug_detective_engine.investigate(
        db=db_session,
        repository=repo,
        mode="files",
        file_paths=["src/payment.ts"],
    )
    assert file_res["mode"] == "files"
    assert len(file_res["findings"]) >= 1
    assert any("Loose equality" in f["title"] or "Empty `catch`" in f["title"] for f in file_res["findings"])

    # 2. Target specific function
    fn_res = bug_detective_engine.investigate(
        db=db_session,
        repository=repo,
        mode="function",
        target_symbol="append_to_cache",
        file_paths=["src/service.py"],
    )
    assert fn_res["mode"] == "function"
    assert fn_res["target_symbol"] == "append_to_cache"
    assert fn_res["start_line"] == 5
    assert len(fn_res["findings"]) >= 1


def test_bug_detective_stack_trace_investigation(db_session):
    repo = db_session.query(Repository).first()

    # Python stack trace terminating inside src/service.py
    trace = """Traceback (most recent call last):
  File "/var/app/backend/runner.py", line 42, in execute
    result = handler()
  File "src/service.py", line 11, in divide_elements
    avg = total / len(values)
ZeroDivisionError: division by zero
"""
    res = bug_detective_engine.investigate(
        db=db_session,
        repository=repo,
        mode="stack_trace",
        stack_trace=trace,
        exception_type="ZeroDivisionError",
    )

    assert res["mode"] == "stack_trace"
    assert res["parsed_frames_count"] == 2
    assert res["primary_fault_frame"]["repository_file"] == "src/service.py"
    assert res["primary_fault_frame"]["line"] == 11

    assert len(res["findings"]) >= 1
    top_finding = res["findings"][0]
    assert top_finding["severity"] in ("critical", "high")
    assert top_finding["status"] == "confirmed"
    assert top_finding["start_line"] == 11
    assert "ZeroDivisionError" in top_finding["title"]
    assert "divide_elements" in top_finding["description"]


def test_bug_detective_user_described_bug_investigation(db_session):
    repo = db_session.query(Repository).first()

    res = bug_detective_engine.investigate(
        db=db_session,
        repository=repo,
        mode="user_description",
        user_description="The append_to_cache function retains elements across requests, causing dirty data in the cache list.",
    )

    assert res["mode"] == "user_description"
    assert len(res["findings"]) >= 1
    top = res["findings"][0]
    assert "append_to_cache" in top["title"] or "service.py" in top["file_path"]
    assert top["status"] in ("confirmed", "possible_risk")


def test_bug_detective_confirmed_vs_risk_discipline(db_session):
    """
    Requirements state:
    Distinguish confirmed bugs from possible risks.
    Never claim a bug is confirmed solely because an AI model suspects it.
    """
    repo = db_session.query(Repository).first()
    res = bug_detective_engine.investigate(
        db=db_session,
        repository=repo,
        mode="repo",
    )

    for f in res["findings"]:
        assert f["status"] in ("confirmed", "possible_risk")
        # Check that high/critical deterministic findings are marked confirmed,
        # while heuristic or complexity items are marked possible_risk
        if "High cyclomatic complexity" in f["title"]:
            assert f["status"] == "possible_risk"
        if "Mutable default argument" in f["title"]:
            assert f["status"] == "confirmed"


def test_bug_detective_api_endpoints(client, db_session):
    repo = db_session.query(Repository).first()

    # 1. Summary endpoint
    sum_res = client.get(f"/api/v1/bug-detective/{repo.id}/summary")
    assert sum_res.status_code == 200
    sum_data = sum_res.json()
    assert "health_score" in sum_data
    assert "confirmed_bugs_count" in sum_data
    assert "possible_risks_count" in sum_data
    assert len(sum_data["findings"]) > 0

    # 2. Investigate endpoint with stack trace
    inv_res = client.post(
        "/api/v1/bug-detective/investigate",
        json={
            "repository_id": repo.id,
            "mode": "stack_trace",
            "stack_trace": 'File "src/service.py", line 6, in append_to_cache\nIndexError: list index out of range',
            "exception_type": "IndexError",
            "generate_fixes": True,
            "generate_regression_tests": True,
        },
    )
    assert inv_res.status_code == 200
    inv_data = inv_res.json()
    assert inv_data["mode"] == "stack_trace"
    assert len(inv_data["findings"]) >= 1
    assert inv_data["findings"][0]["status"] == "confirmed"

    # 3. Backward-compatible /repositories/{repo_id}/quality endpoint
    qual_res = client.get(f"/api/v1/repositories/{repo.id}/quality")
    assert qual_res.status_code == 200
    qual_data = qual_res.json()
    assert qual_data["total_files_scanned"] >= 4
    assert "health_score" in qual_data
    assert "findings" in qual_data
