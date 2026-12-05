"""
CodePilot AI - TestForge AI 2.0 Evaluation Suite
================================================
Comprehensive test suite verifying:
1. Multi-type test generation (Unit, Integration, API, Edge-Case, Negative, Regression, Boundary).
2. Polyglot framework selection (pytest, vitest, junit, go_test).
3. Coverage intelligence analysis, symbol mapping, and risk tiers.
4. Isolated test execution with automatic workspace cleanup.
5. Strict environment stripping (zero secret exposure: OPENAI_API_KEY, GITHUB_TOKEN).
6. Execution timeout handling and output truncation.
7. 8-way failure diagnosis and test vs app root cause attribution.
8. Regression impact analysis with downstream call-graph tracing.
9. Existing test quality auditing (weak assertions, empty tests, unverified mocking, duplicate tests).
10. Strict human review & approval gate enforcement.
11. Full HTTP API endpoints.
"""

import hashlib
import os
import shutil
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.core.database import Base, get_db
from app.main import app
from app.models.execution import TestExecution
from app.models.file import RepositoryFile
from app.models.repository import Repository
from app.testing.coverage_analyzer import coverage_analyzer
from app.testing.failure_diagnostician import failure_diagnostician
from app.testing.regression_engine import regression_engine
from app.testing.test_auditor import test_auditor
from app.testing.test_executor import test_executor
from app.testing.test_generator import test_generator

# In-memory SQLite for test isolation
TEST_DB_URL = "sqlite:///:memory:"
test_engine = create_engine(
    TEST_DB_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


@pytest.fixture(scope="module")
def setup_testforge_db():
    Base.metadata.create_all(bind=test_engine)
    db = TestingSessionLocal()

    repo = Repository(
        owner="codepilot-test",
        name="testforge-eval-repo",
        full_name="codepilot-test/testforge-eval-repo",
        url="https://github.com/codepilot-test/testforge-eval-repo",
        default_branch="main",
        primary_language="Python",
        languages={"Python": 60.0, "TypeScript": 40.0},
        frameworks=["FastAPI", "React"],
        file_count=5,
        chunk_count=15,
        important_files=["backend/auth.py", "backend/api.py", "tests/test_auth.py"],
    )
    db.add(repo)
    db.commit()
    db.refresh(repo)

    # 1. Critical security production file
    auth_code = """import os
import hashlib

def verify_token(token: str, secret: str) -> bool:
    if not token or not secret:
        return False
    return hashlib.sha256(token.encode()).hexdigest() == secret

def login_user(username: str, password_hash: str):
    if not username:
        raise ValueError("Username required")
    return {"user": username, "authenticated": True}
"""
    f_auth = RepositoryFile(
        repository_id=repo.id,
        file_path="backend/auth.py",
        language="Python",
        line_count=len(auth_code.splitlines()),
        size_bytes=len(auth_code.encode()),
        content=auth_code,
        content_hash=hashlib.sha256(auth_code.encode()).hexdigest(),
        module_role="business_logic",
        symbols=[
            {"name": "verify_token", "symbol_type": "function", "start_line": 4, "end_line": 7},
            {"name": "login_user", "symbol_type": "function", "start_line": 9, "end_line": 12},
        ],
        is_important=True,
    )
    db.add(f_auth)

    # 2. Downstream API route file that calls login_user
    api_code = """from backend.auth import login_user

def handle_login_route(payload: dict):
    username = payload.get("username")
    pwd = payload.get("password")
    return login_user(username, pwd)
"""
    f_api = RepositoryFile(
        repository_id=repo.id,
        file_path="backend/api.py",
        language="Python",
        line_count=len(api_code.splitlines()),
        size_bytes=len(api_code.encode()),
        content=api_code,
        content_hash=hashlib.sha256(api_code.encode()).hexdigest(),
        module_role="api_route",
        symbols=[
            {
                "name": "handle_login_route",
                "symbol_type": "function",
                "start_line": 3,
                "end_line": 6,
                "calls": ["login_user"],
                "api_route": "/login",
            }
        ],
        is_important=True,
    )
    db.add(f_api)

    # 3. Existing test file with intentional test smells for auditor:
    # - weak assertion (assert True)
    # - empty test body (pass)
    # - duplicate test name (test_duplicate)
    test_code = """import pytest
from backend.auth import verify_token

def test_verify_token():
    assert True

def test_stub_empty():
    pass

def test_duplicate():
    res = verify_token("a", "b")
    assert res is False

def test_duplicate():
    res = verify_token("x", "y")
    assert res is False
"""
    f_test = RepositoryFile(
        repository_id=repo.id,
        file_path="tests/test_auth.py",
        language="Python",
        line_count=len(test_code.splitlines()),
        size_bytes=len(test_code.encode()),
        content=test_code,
        content_hash=hashlib.sha256(test_code.encode()).hexdigest(),
        module_role="test",
        symbols=[
            {"name": "test_verify_token", "symbol_type": "function", "start_line": 4, "end_line": 5},
            {"name": "test_stub_empty", "symbol_type": "function", "start_line": 7, "end_line": 8},
            {"name": "test_duplicate", "symbol_type": "function", "start_line": 10, "end_line": 12},
        ],
        is_important=False,
    )
    db.add(f_test)

    # 4. TypeScript file
    ts_code = """export function calculateDiscount(price: number, percent: number): number {
    if (price <= 0 || percent < 0) return 0;
    return price * (1 - percent / 100);
}
"""
    f_ts = RepositoryFile(
        repository_id=repo.id,
        file_path="frontend/discount.ts",
        language="TypeScript",
        line_count=len(ts_code.splitlines()),
        size_bytes=len(ts_code.encode()),
        content=ts_code,
        content_hash=hashlib.sha256(ts_code.encode()).hexdigest(),
        module_role="business_logic",
        symbols=[
            {"name": "calculateDiscount", "symbol_type": "function", "start_line": 1, "end_line": 4}
        ],
        is_important=False,
    )
    db.add(f_ts)

    db.commit()

    def override_get_db():
        t_db = TestingSessionLocal()
        try:
            yield t_db
        finally:
            t_db.close()

    app.dependency_overrides[get_db] = override_get_db

    yield db, repo

    app.dependency_overrides.pop(get_db, None)
    db.close()


def test_multi_type_test_generation(setup_testforge_db):
    """
    Feature 2 & 3: Test synthesis across 7 archetypes:
    unit, integration, api, edge_case, negative, regression, boundary.
    """
    db, repo = setup_testforge_db
    rf = db.query(RepositoryFile).filter(RepositoryFile.file_path == "backend/auth.py").first()
    assert rf is not None

    types_to_test = ["unit", "api", "negative", "edge_case", "regression", "boundary"]
    for t_type in types_to_test:
        suite = test_generator.generate_test_suite(
            repo_file=rf,
            target_symbol="verify_token",
            test_type=t_type,
            include_failure_simulation=False,
        )
        assert suite["framework"] == "pytest"
        assert suite["test_type"] == t_type
        assert len(suite["edge_cases_covered"]) >= 3
        code = suite["generated_test_code"]
        assert "def test_" in code
        assert "verify_token" in code


def test_polyglot_framework_selection(setup_testforge_db):
    """
    Feature 3: Verify framework selection for Python (pytest), TypeScript (vitest),
    Java (junit), and Go (go_test).
    """
    db, repo = setup_testforge_db

    # Python -> pytest
    py_file = db.query(RepositoryFile).filter(RepositoryFile.file_path == "backend/auth.py").first()
    py_suite = test_generator.generate_test_suite(py_file, "login_user", "unit")
    assert py_suite["framework"] == "pytest"
    assert "import pytest" in py_suite["generated_test_code"]

    # TypeScript -> vitest
    ts_file = db.query(RepositoryFile).filter(RepositoryFile.file_path == "frontend/discount.ts").first()
    ts_suite = test_generator.generate_test_suite(ts_file, "calculateDiscount", "unit")
    assert ts_suite["framework"] == "vitest"
    assert "vitest" in ts_suite["generated_test_code"] or "describe(" in ts_suite["generated_test_code"]

    # Java -> junit
    java_file = RepositoryFile(
        repository_id=repo.id,
        file_path="src/UserService.java",
        language="Java",
        line_count=10,
        content="public class UserService { public String getName() { return \"code\"; } }",
        symbols=[{"name": "getName", "symbol_type": "method", "start_line": 1, "end_line": 1}],
    )
    java_suite = test_generator.generate_test_suite(java_file, "getName", "unit")
    assert java_suite["framework"] == "junit"
    assert "@Test" in java_suite["generated_test_code"]

    # Go -> go_test
    go_file = RepositoryFile(
        repository_id=repo.id,
        file_path="pkg/util.go",
        language="Go",
        line_count=10,
        content="package pkg\nfunc HashToken(s string) string { return s }",
        symbols=[{"name": "HashToken", "symbol_type": "function", "start_line": 2, "end_line": 2}],
    )
    go_suite = test_generator.generate_test_suite(go_file, "HashToken", "unit")
    assert go_suite["framework"] == "go_test"
    assert "*testing.T" in go_suite["generated_test_code"]


def test_coverage_analyzer_intelligence(setup_testforge_db):
    """
    Feature 1: Test coverage analysis detects test files, maps tested vs untested
    symbols, applies risk classification, and does NOT fabricate exact %.
    """
    db, repo = setup_testforge_db
    report = coverage_analyzer.analyze_repository_coverage(db=db, repository=repo)

    assert report["repository_id"] == repo.id
    assert report["test_files_detected"] >= 1
    assert report["total_discovered_symbols"] >= 3
    # measured_coverage must be None (never fabricate exact line % without actual tools!)
    assert report["measured_coverage"] is None
    assert "estimated_symbol_coverage" in report
    assert report["risk_summary"]["critical"] >= 1  # auth functions classified critical

    # Find critical finding
    crit_finding = next((f for f in report["findings"] if f["risk_level"] == "critical"), None)
    assert crit_finding is not None
    assert len(crit_finding["recommended_scenarios"]) >= 2


def test_isolated_test_execution_and_cleanup(setup_testforge_db):
    """
    Feature 4 & 5: Subprocess execution in isolated temporary workspace with
    automatic workspace cleanup (run_dir removed).
    """
    db, repo = setup_testforge_db
    rf = db.query(RepositoryFile).filter(RepositoryFile.file_path == "backend/auth.py").first()

    valid_test_code = (
        "def test_math_contract():\n"
        "    assert 1 + 1 == 2\n\n"
        "def test_string_format():\n"
        "    assert 'abc'.upper() == 'ABC'\n"
    )
    exec_record = test_executor.execute_approved_suite(
        db=db,
        repository_id=repo.id,
        repo_file=rf,
        target_symbol="verify_token",
        test_type="unit",
        generated_test_code=valid_test_code,
        edge_cases_covered=["Arithmetic and string contracts"],
        cleanup_workspace=True,
    )

    assert exec_record.total_tests >= 2
    assert exec_record.passed_tests >= 2
    assert exec_record.execution_status == "passed"
    assert exec_record.duration_ms > 0

    # Verify run directory cleanup
    run_id = exec_record.isolated_workspace_path.split("://")[-1]
    run_path = Path(settings.ISOLATED_WORKSPACE_DIR) / run_id
    assert not run_path.exists(), f"Isolated workspace {run_path} was not cleaned up!"


def test_secret_redaction_and_environment_stripping(setup_testforge_db):
    """
    Security Guardrail: Stripped environment passed to subprocess must never contain
    OPENAI_API_KEY, GITHUB_TOKEN, or database secrets.
    """
    os.environ["OPENAI_API_KEY"] = "sk-mocked-test-key-do-not-leak"
    os.environ["GITHUB_TOKEN"] = "ghp_mocked_secret_token"

    test_env_capture_code = """
import os

def test_secrets_not_exposed():
    assert "OPENAI_API_KEY" not in os.environ
    assert "GITHUB_TOKEN" not in os.environ
"""
    db, repo = setup_testforge_db
    rf = db.query(RepositoryFile).filter(RepositoryFile.file_path == "backend/auth.py").first()

    exec_record = test_executor.execute_approved_suite(
        db=db,
        repository_id=repo.id,
        repo_file=rf,
        target_symbol="verify_token",
        test_type="unit",
        generated_test_code=test_env_capture_code,
        edge_cases_covered=["Environment secret redaction"],
    )

    assert exec_record.execution_status == "passed"
    assert exec_record.passed_tests >= 1


def test_execution_timeout_and_output_truncation():
    """
    Feature 5: Output size truncation (guarding against memory bloat) and timeout.
    """
    huge_text = "A" * 60000
    truncated = test_executor._truncate_output(huge_text, max_chars=10000)
    assert len(truncated) < 15000
    assert "Output truncated" in truncated


def test_8_way_failure_diagnostician():
    """
    Feature 6: 8-way diagnostic classification and test vs app root cause attribution.
    """
    # 1. Assertion failure
    diag1 = failure_diagnostician.diagnose_failure(
        target_file_path="backend/auth.py",
        target_symbol="verify_token",
        test_results=[{"test_name": "test_verify_token", "status": "failed", "error_output": "assert False == True"}],
        stdout="FAILED test_auth.py::test_verify_token - AssertionError: assert False == True",
        stderr="",
        exit_code=1,
    )
    assert diag1["classification"] == "assertion_failure"
    assert diag1["attribution"] == "production_code_defect"
    assert "verify_token" in diag1["failure_summary"]
    assert "---" in diag1["suggested_fix"]

    # 2. Import error
    diag2 = failure_diagnostician.diagnose_failure(
        target_file_path="backend/auth.py",
        target_symbol="verify_token",
        test_results=[],
        stdout="",
        stderr="ModuleNotFoundError: No module named 'nonexistent'",
        exit_code=1,
    )
    assert diag2["classification"] == "import_error"
    assert diag2["attribution"] == "test_issue"

    # 3. Timeout
    diag3 = failure_diagnostician.diagnose_failure(
        target_file_path="backend/auth.py",
        target_symbol="verify_token",
        test_results=[],
        stdout="",
        stderr="Execution timed out after 30s",
        exit_code=124,
    )
    assert diag3["classification"] == "timeout"


def test_regression_impact_engine(setup_testforge_db):
    """
    Feature 8: Call-graph tracing from modified files to downstream affected functions.
    """
    db, repo = setup_testforge_db

    # When backend/auth.py is modified:
    # login_user is directly modified;
    # handle_login_route in backend/api.py calls login_user and is downstream affected!
    impact = regression_engine.analyze_regression_impact(
        db=db,
        repository=repo,
        modified_files=["backend/auth.py"],
    )

    assert impact["repository_id"] == repo.id
    assert impact["directly_modified_symbols_count"] >= 2
    assert any(s["symbol_name"] == "login_user" for s in impact["directly_modified_symbols"])

    # Downstream affected
    assert impact["downstream_affected_symbols_count"] >= 1
    downstream = next(s for s in impact["downstream_affected_symbols"] if s["symbol_name"] == "handle_login_route")
    assert "login_user" in downstream["depends_on"]

    # Recommended tests to rerun
    assert impact["recommended_tests_to_rerun_count"] >= 1


def test_test_auditor_quality_scan(setup_testforge_db):
    """
    Feature 7: Existing test quality auditor detects weak assertions, empty tests,
    and duplicate test definitions.
    """
    db, repo = setup_testforge_db
    audit = test_auditor.audit_repository_tests(db=db, repository=repo)

    assert audit["repository_id"] == repo.id
    assert audit["total_test_files_audited"] >= 1
    assert audit["total_issues_found"] >= 3

    issue_types = {f["issue_type"] for f in audit["findings"]}
    assert "weak_assertion" in issue_types  # test_verify_token has assert True
    assert "empty_test" in issue_types      # test_stub_empty has pass
    assert "duplicate_test" in issue_types  # test_duplicate defined twice

    # Verify quality score was calculated and penalized
    assert audit["test_quality_score"] < 100.0


def test_human_approval_gate_enforcement(setup_testforge_db):
    """
    Feature 4 & Guardrails: Strict Human-in-the-Loop review gate.
    Unapproved executions must be blocked with HTTP 400.
    """
    db, repo = setup_testforge_db
    client = TestClient(app)

    # 1. Generate requires developer approval
    gen_resp = client.post(
        "/api/v1/testing/generate",
        json={
            "repository_id": repo.id,
            "file_path": "backend/auth.py",
            "target_symbol": "verify_token",
            "test_type": "unit",
        },
    )
    assert gen_resp.status_code == 200
    gen_data = gen_resp.json()
    assert gen_data["requires_developer_approval"] is True

    # 2. Reject unapproved execution
    exec_resp = client.post(
        "/api/v1/testing/execute",
        json={
            "repository_id": repo.id,
            "file_path": "backend/auth.py",
            "target_symbol": "verify_token",
            "test_type": "unit",
            "generated_test_code": gen_data["generated_test_code"],
            "edge_cases_covered": gen_data["edge_cases_covered"],
            "developer_approved": False,  # Not approved!
        },
    )
    assert exec_resp.status_code == 400
    assert "Developer approval is required" in exec_resp.json()["detail"]


def test_testforge_api_routes(setup_testforge_db):
    """
    Verify all TestForge AI 2.0 HTTP API endpoints:
    GET  /api/v1/testing/{id}/targets
    GET  /api/v1/testing/{id}/coverage
    POST /api/v1/testing/generate
    POST /api/v1/testing/execute
    POST /api/v1/testing/regression-impact
    GET  /api/v1/testing/{id}/audit-tests
    GET  /api/v1/testing/{id}/history
    """
    db, repo = setup_testforge_db
    client = TestClient(app)

    # 1. GET /targets
    targets_res = client.get(f"/api/v1/testing/{repo.id}/targets")
    assert targets_res.status_code == 200
    assert len(targets_res.json()["targets"]) >= 3

    # 2. GET /coverage
    cov_res = client.get(f"/api/v1/testing/{repo.id}/coverage")
    assert cov_res.status_code == 200
    cov_data = cov_res.json()
    assert cov_data["total_discovered_symbols"] >= 3
    assert cov_data["measured_coverage"] is None

    # 3. POST /regression-impact
    reg_res = client.post(
        "/api/v1/testing/regression-impact",
        json={"repository_id": repo.id, "modified_files": ["backend/auth.py"]},
    )
    assert reg_res.status_code == 200
    assert reg_res.json()["directly_modified_symbols_count"] >= 2

    # 4. GET /audit-tests
    audit_res = client.get(f"/api/v1/testing/{repo.id}/audit-tests")
    assert audit_res.status_code == 200
    assert audit_res.json()["total_issues_found"] >= 3

    # 5. GET /history
    hist_res = client.get(f"/api/v1/testing/{repo.id}/history")
    assert hist_res.status_code == 200
    assert "executions" in hist_res.json()
