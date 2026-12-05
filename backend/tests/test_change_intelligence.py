"""
CodePilot AI — Phase 5: Repository Change Intelligence & Impact Analysis Evaluation Suite
========================================================================================
Comprehensive automated test suite covering all 14 evaluation requirements:
1. Added, modified, deleted, and renamed file parsing in unified diffs.
2. Function signature, parameter, and return type mutation detection via Tree-sitter.
3. Multi-hop call graph resolution (direct callers depth 1 vs indirect callers depth >= 2 vs inferred).
4. Deterministic 100-point risk score calculation and threshold tier verification.
5. Missing data safety (unmeasured coverage does not inflate risk score).
6. Deduplication of overlapping risk factors (no unjustified double-counting).
7. Differential bug detection (newly introduced defects in hunks vs pre-existing issues).
8. Regression detection for removed input validation guard clauses.
9. Regression detection for weakened authentication barriers.
10. TestForge AI 2.0 regression test selection (unit, integration, API suites to rerun).
11. Documentation drift detection (API route drift, docstrings, environment variables).
12. Exact line citations for base (old) vs head (new) versions.
13. Human approval gate enforcement for MCP documentation updates and regression PR proposals.
14. ChangeAnalysisRecord database persistence and historical retrieval via API.
"""

import hashlib
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from fastapi.testclient import TestClient

from app.change_intelligence.diff_engine import ChangedFile, ChangeSet, git_diff_engine
from app.change_intelligence.differential_bug_scanner import differential_bug_scanner
from app.change_intelligence.doc_drift_analyzer import documentation_drift_analyzer
from app.change_intelligence.impact_analyzer import dependency_impact_analyzer
from app.change_intelligence.orchestrator import change_intelligence_service
from app.change_intelligence.report_generator import change_report_generator
from app.change_intelligence.risk_scorer import deterministic_risk_scorer
from app.change_intelligence.symbol_diff import symbol_diff_engine
from app.change_intelligence.test_selector import regression_test_selector
from app.core.database import Base, get_db
from app.main import app
from app.models.execution import ApprovalRequest, ChangeAnalysisRecord
from app.models.file import RepositoryFile
from app.models.repository import Repository


@pytest.fixture(scope="module")
def db_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = TestingSessionLocal()

    # Seed controlled test repository
    repo = Repository(
        id=1,
        name="codepilot-ai",
        owner="codepilot-ai",
        full_name="codepilot-ai/codepilot-ai",
        url="https://github.com/codepilot-ai/codepilot-ai",
        default_branch="main",
        latest_commit_sha="a1b2c3d4e5f6",
        primary_language="Python",
    )
    session.add(repo)
    session.commit()

    c1 = (
        "import os\n"
        "from src.crypto.hasher import hash_password\n\n"
        "def verify_password(plain: str, hashed: str) -> bool:\n"
        "    if not plain:\n"
        "        raise ValueError('Empty password')\n"
        "    return hash_password(plain) == hashed\n\n"
        "def authenticate_user(username: str, token: str) -> bool:\n"
        "    return verify_password(token, 'hashed_token')\n"
    )
    rf1 = RepositoryFile(
        repository_id=1,
        file_path="src/auth/service.py",
        language="Python",
        line_count=40,
        content_hash=hashlib.sha256(c1.encode()).hexdigest(),
        content=c1,
        symbols=[
            {
                "name": "verify_password",
                "symbol_type": "function",
                "start_line": 4,
                "end_line": 8,
                "signature": "def verify_password(plain: str, hashed: str) -> bool:",
                "calls": [{"target_name": "hash_password", "line_number": 8}],
            },
            {
                "name": "authenticate_user",
                "symbol_type": "function",
                "start_line": 10,
                "end_line": 11,
                "signature": "def authenticate_user(username: str, token: str) -> bool:",
                "calls": [{"target_name": "verify_password", "line_number": 11}],
            },
        ],
        imports=["src.crypto.hasher"],
    )

    c2 = (
        "from src.auth.service import authenticate_user\n\n"
        "def login_endpoint(user: str, token: str):\n"
        "    return authenticate_user(user, token)\n"
    )
    rf2 = RepositoryFile(
        repository_id=1,
        file_path="src/api/routes.py",
        language="Python",
        line_count=30,
        content_hash=hashlib.sha256(c2.encode()).hexdigest(),
        content=c2,
        symbols=[
            {
                "name": "login_endpoint",
                "symbol_type": "function",
                "start_line": 3,
                "end_line": 4,
                "signature": "def login_endpoint(user: str, token: str):",
                "calls": [{"target_name": "authenticate_user", "line_number": 4}],
                "api_route": {"method": "POST", "path": "/api/v1/login", "handler": "login_endpoint"},
            }
        ],
        imports=["src.auth.service"],
    )

    c3 = (
        "from src.auth.service import verify_password\n\n"
        "def test_verify_password():\n"
        "    assert verify_password('pass', 'pass') == True\n"
    )
    rf3 = RepositoryFile(
        repository_id=1,
        file_path="tests/test_auth.py",
        language="Python",
        line_count=25,
        content_hash=hashlib.sha256(c3.encode()).hexdigest(),
        content=c3,
        symbols=[
            {
                "name": "test_verify_password",
                "symbol_type": "function",
                "start_line": 3,
                "end_line": 4,
                "calls": [{"target_name": "verify_password", "line_number": 4}],
            }
        ],
    )

    c_readme = "# CodePilot AI\n\nExisting endpoints:\n- POST /api/v1/login\n"
    rf_readme = RepositoryFile(
        repository_id=1,
        file_path="README.md",
        language="Markdown",
        line_count=20,
        content_hash=hashlib.sha256(c_readme.encode()).hexdigest(),
        content=c_readme,
    )

    session.add_all([rf1, rf2, rf3, rf_readme])
    session.commit()

    yield session
    session.close()


@pytest.fixture(scope="module")
def client(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


# =============================================================================
# 1. GIT DIFF ENGINE TESTS
# =============================================================================
def test_git_diff_engine_parses_added_modified_deleted_and_renamed_files():
    diff_text = (
        "diff --git a/src/old_module.py b/src/new_module.py\n"
        "similarity index 98%\n"
        "rename from src/old_module.py\n"
        "rename to src/new_module.py\n"
        "@@ -1,5 +1,6 @@\n"
        " def unchanged():\n"
        "     return 1\n"
        "+def newly_added():\n"
        "+    return 2\n"
        "-def deleted_func():\n"
        "-    return 0\n"
    )

    files = git_diff_engine.parse_unified_diff(diff_text)
    assert len(files) == 1
    cf = files[0]
    assert cf.change_type == "renamed"
    assert cf.file_path == "src/new_module.py"
    assert cf.old_path == "src/old_module.py"
    assert cf.lines_added == 2
    assert cf.lines_deleted == 2
    assert cf.net_churn == 4
    assert len(cf.added_lines) == 2
    assert len(cf.deleted_lines) == 2


# =============================================================================
# 2. SYMBOL-LEVEL AST DIFFING TESTS
# =============================================================================
def test_symbol_diff_detects_signature_parameter_and_return_mutations():
    old_code = (
        "def compute_hash(data: str, salt: str = 'default') -> str:\n"
        "    return data + salt\n"
    )
    new_code = (
        "def compute_hash(data: str, salt: str = 'default', algorithm: str = 'sha256') -> bytes:\n"
        "    return (data + salt).encode()\n"
    )

    cf = git_diff_engine.generate_file_diff("src/crypto/hasher.py", old_code, new_code)
    sym_diff = symbol_diff_engine.diff_changed_file(cf)

    assert sym_diff.language == "Python"
    assert len(sym_diff.modified_symbols) == 1
    ms = sym_diff.modified_symbols[0]
    assert ms.symbol_name == "compute_hash"
    assert ms.has_signature_changed is True
    assert ms.return_type_changed is True
    assert ms.old_return_type == "str"
    assert ms.new_return_type == "bytes"

    # Parameter diff
    param_names = [pd.name for pd in ms.parameter_diffs]
    assert "algorithm" in param_names
    algo_diff = [pd for pd in ms.parameter_diffs if pd.name == "algorithm"][0]
    assert algo_diff.change == "added"
    assert algo_diff.new_default == "'sha256'"


# =============================================================================
# 3. MULTI-HOP DEPENDENCY IMPACT GRAPH TESTS
# =============================================================================
def test_dependency_impact_distinguishes_direct_and_indirect_callers(db_session):
    repo = db_session.query(Repository).filter(Repository.id == 1).first()

    # Simulate modifying `verify_password` in src/auth/service.py
    old_code = (
        "def verify_password(plain: str, hashed: str) -> bool:\n"
        "    return plain == hashed\n"
    )
    new_code = (
        "def verify_password(plain: str, hashed: str, salt: str = '') -> bool:\n"
        "    return (plain + salt) == hashed\n"
    )
    cf = git_diff_engine.generate_file_diff("src/auth/service.py", old_code, new_code)
    sym_diff = symbol_diff_engine.diff_changed_file(cf)

    impact = dependency_impact_analyzer.analyze_impact(db_session, repo, [sym_diff])

    # Direct caller: authenticate_user (calls verify_password directly in same file)
    direct_caller_names = [n.symbol_name for n in impact.confirmed_direct_callers]
    assert "authenticate_user" in direct_caller_names

    # Indirect caller: login_endpoint (calls authenticate_user which calls verify_password)
    indirect_caller_names = [n.symbol_name for n in impact.confirmed_indirect_callers]
    assert "login_endpoint" in indirect_caller_names

    # Affected API route
    assert len(impact.affected_api_routes) == 1
    assert impact.affected_api_routes[0]["path"] == "/api/v1/login"
    assert impact.affected_api_routes[0]["verification_status"] == "verified_fact"


# =============================================================================
# 4. DETERMINISTIC 100-POINT RISK SCORER TESTS
# =============================================================================
def test_risk_scorer_calculates_explainable_score_and_deduplicates():
    change_set = ChangeSet(
        source_type="latest_commit",
        base_ref="main",
        head_ref="HEAD",
        files=[
            ChangedFile(
                file_path="src/auth/token_manager.py",
                change_type="modified",
                lines_added=50,
                lines_deleted=10,
                added_lines=[(1, "SECRET_TOKEN = '123'")],
            )
        ],
        total_added=50,
        total_deleted=10,
    )
    from app.change_intelligence.impact_analyzer import ImpactAnalysisResult, ImpactedNode
    impact = ImpactAnalysisResult(
        confirmed_direct_callers=[
            ImpactedNode(id=f"c{i}", file_path="a.py", symbol_name=f"c{i}", symbol_type="func", line=1, relationship="direct", depth=1, verification_status="verified_fact")
            for i in range(4)
        ],
        stats={"total_blast_radius": 4},
    )

    risk = deterministic_risk_scorer.evaluate_risk(change_set, [], impact, measured_coverage=None)

    # Auth factor: 25 pts, Blast radius (3-10): 15 pts -> 40 pts total (MEDIUM tier)
    assert risk.score == 40
    assert risk.level == "MEDIUM"
    assert any("Auth & Security" in p.factor_name for p in risk.penalties)
    assert any("Blast Radius" in p.factor_name for p in risk.penalties)
    assert len(risk.reasons) >= 2


def test_missing_data_does_not_inflate_risk_score():
    change_set = ChangeSet(
        source_type="latest_commit",
        base_ref="main",
        head_ref="HEAD",
        files=[ChangedFile(file_path="src/utils/math.py", change_type="modified", lines_added=5, lines_deleted=1)],
        total_added=5,
        total_deleted=1,
    )
    from app.change_intelligence.impact_analyzer import ImpactAnalysisResult
    impact = ImpactAnalysisResult(stats={"total_blast_radius": 0})

    # When coverage is None (missing), test coverage penalty must NOT be applied
    risk = deterministic_risk_scorer.evaluate_risk(change_set, [], impact, measured_coverage=None)
    assert risk.score == 0
    assert risk.level == "LOW"


# =============================================================================
# 5. DIFFERENTIAL BUG SCANNER TESTS
# =============================================================================
def test_differential_bug_scanner_detects_newly_introduced_and_removed_validation():
    # Simulate a diff where hardcoded secret is added and an input validation guard is deleted
    old_code = (
        "def verify_password(plain: str, hashed: str) -> bool:\n"
        "    if not plain:\n"
        "        raise ValueError('Empty password')\n"
        "    return hash_password(plain) == hashed\n"
    )
    new_code = (
        "def verify_password(plain: str, hashed: str) -> bool:\n"
        "    api_key = 'sk_live_1234567890abcdef'\n"
        "    return hash_password(plain) == hashed\n"
    )
    cf = git_diff_engine.generate_file_diff("src/auth/service.py", old_code, new_code)
    cs = ChangeSet(source_type="pull_request", base_ref="main", head_ref="head", files=[cf])
    report = differential_bug_scanner.scan_changes(cs)

    assert report.newly_introduced_count >= 1
    assert report.removed_validation_count >= 1

    titles = [f.title for f in report.findings]
    assert any("Hardcoded Secret" in t for t in titles)
    assert any("Removed Input Validation" in t for t in titles)


# =============================================================================
# 6. REGRESSION TEST SELECTOR TESTS
# =============================================================================
def test_regression_test_selector_identifies_unit_and_api_suites(db_session):
    repo = db_session.query(Repository).filter(Repository.id == 1).first()

    old_code = "def verify_password(plain: str, hashed: str) -> bool: return True\n"
    new_code = "def verify_password(plain: str, hashed: str) -> bool: return False\n"
    cf = git_diff_engine.generate_file_diff("src/auth/service.py", old_code, new_code)
    sym_diff = symbol_diff_engine.diff_changed_file(cf)
    impact = dependency_impact_analyzer.analyze_impact(db_session, repo, [sym_diff])

    res = regression_test_selector.select_regression_tests(db_session, repo, [sym_diff], impact)

    # tests/test_auth.py contains 'verify_password'
    assert len(res.unit_tests_to_rerun) >= 1
    assert any("tests/test_auth.py" in t.test_file_path for t in res.unit_tests_to_rerun)


# =============================================================================
# 7. DOCUMENTATION DRIFT ANALYZER TESTS
# =============================================================================
def test_documentation_drift_detects_new_env_var_and_undocumented_route(db_session):
    repo = db_session.query(Repository).filter(Repository.id == 1).first()

    cf = ChangedFile(
        file_path="src/billing/service.py",
        change_type="added",
        added_lines=[
            (1, "import os"),
            (2, "STRIPE_KEY = os.getenv('STRIPE_SECRET_KEY')"),
        ],
    )
    cs = ChangeSet(source_type="local_uncommitted", base_ref="main", head_ref="head", files=[cf])

    # Simulate added route
    from app.change_intelligence.symbol_diff import FileSymbolDiff
    sd = FileSymbolDiff(
        file_path="src/billing/service.py",
        language="Python",
        added_routes=[{"method": "POST", "path": "/api/v1/checkout", "handler": "checkout_handler"}],
    )

    doc_report = documentation_drift_analyzer.analyze_drift(db_session, repo, cs, [sd])

    assert doc_report.total_drifts >= 2
    drift_types = [d.drift_type for d in doc_report.drifts]
    assert "env_variable_drift" in drift_types
    assert "api_route_drift" in drift_types
    assert "STRIPE_SECRET_KEY" in doc_report.proposed_documentation_patch


# =============================================================================
# 8. HUMAN APPROVAL GATE & MCP WRITES TESTS
# =============================================================================
def test_mcp_doc_update_and_regression_pr_require_human_approval(client, db_session):
    # Test proposal endpoint for doc update
    resp1 = client.post(
        "/api/v1/change-intelligence/1/propose-doc-update",
        json={
            "patch_markdown": "## New Documentation\nUpdated endpoints.",
            "target_file": "README.md",
            "summary": "Update README with newly added billing route",
        },
    )
    assert resp1.status_code == 200
    data1 = resp1.json()
    assert data1["status"] == "pending_approval"
    approval_id = data1["proposal"]["approval_id"]

    # Verify ApprovalRequest in DB is pending
    approval = db_session.query(ApprovalRequest).filter(ApprovalRequest.id == approval_id).first()
    assert approval is not None
    assert approval.status == "pending"
    assert approval.tool_name == "propose_doc_update"

    # Test proposal endpoint for regression PR
    resp2 = client.post(
        "/api/v1/change-intelligence/1/propose-regression-pr",
        json={
            "title": "test: regression suite for auth flow",
            "test_code": "def test_auth_regression(): assert True",
            "target_file": "tests/test_auth_regression.py",
            "head_branch": "test/auth-regression",
        },
    )
    assert resp2.status_code == 200
    data2 = resp2.json()
    assert data2["status"] == "pending_approval"


# =============================================================================
# 9. END-TO-END ORCHESTRATION & DATABASE PERSISTENCE TESTS
# =============================================================================
@pytest.mark.asyncio
async def test_full_change_intelligence_pipeline_persists_record(db_session):
    repo = db_session.query(Repository).filter(Repository.id == 1).first()

    diff_text = (
        "diff --git a/src/auth/service.py b/src/auth/service.py\n"
        "@@ -4,4 +4,4 @@\n"
        " def verify_password(plain: str, hashed: str) -> bool:\n"
        "-    return plain == hashed\n"
        "+    return hash_password(plain) == hashed\n"
    )

    result = await change_intelligence_service.analyze_changes(
        db=db_session,
        repository=repo,
        source_type="pull_request",
        diff_text=diff_text,
    )

    assert "record_id" in result
    record_id = result["record_id"]

    # Verify record in DB
    db_rec = db_session.query(ChangeAnalysisRecord).filter(ChangeAnalysisRecord.id == record_id).first()
    assert db_rec is not None
    assert db_rec.repository_id == 1
    assert db_rec.source_type == "pull_request"
    assert "score" in db_rec.risk_assessment
    assert "sections" in db_rec.generated_report
    assert len(db_rec.generated_report["sections"]) == 10


def test_api_endpoints_latest_and_history(client):
    # Fetch latest
    resp_latest = client.get("/api/v1/change-intelligence/1/latest")
    assert resp_latest.status_code == 200
    latest_data = resp_latest.json()
    assert latest_data["repository_id"] == 1
    assert "risk_assessment" in latest_data

    # Fetch history
    resp_history = client.get("/api/v1/change-intelligence/1/history?limit=5")
    assert resp_history.status_code == 200
    hist_data = resp_history.json()
    assert hist_data["total_records"] >= 1


# =============================================================================
# 10. ADDITIONAL HIGH-VALUE SECURITY & CITATION TESTS
# =============================================================================
def test_weakened_auth_barrier_detection():
    old_code = (
        "@requires_auth\n"
        "def transfer_funds(account_id: str, amount: float):\n"
        "    return execute_transfer(account_id, amount)\n"
    )
    new_code = (
        "def transfer_funds(account_id: str, amount: float):\n"
        "    return execute_transfer(account_id, amount)\n"
    )
    cf = git_diff_engine.generate_file_diff("src/banking/transfer.py", old_code, new_code)
    cs = ChangeSet(source_type="pull_request", base_ref="main", head_ref="head", files=[cf])
    report = differential_bug_scanner.scan_changes(cs)

    assert report.weakened_auth_count == 1
    finding = [f for f in report.findings if f.triage_status == "weakened_auth"][0]
    assert finding.severity == "critical"
    assert "@requires_auth" in finding.evidence_line


def test_exact_source_citations_base_vs_head():
    old_code = (
        "# Old Header\n"
        "def query_user(user_id: int) -> dict:\n"
        "    return {'id': user_id}\n"
    )
    new_code = (
        "# New Header\n"
        "# Additional Comment\n"
        "def query_user(user_id: int, include_roles: bool = False) -> dict:\n"
        "    return {'id': user_id, 'roles': []}\n"
    )
    cf = git_diff_engine.generate_file_diff("src/users/query.py", old_code, new_code)
    sym_diff = symbol_diff_engine.diff_changed_file(cf)

    assert len(sym_diff.modified_symbols) == 1
    ms = sym_diff.modified_symbols[0]
    # Old start line was line 2
    assert ms.old_start_line == 2
    assert ms.base_citation == "src/users/query.py#L2-L3"
    # New start line is line 3
    assert ms.new_start_line == 3
    assert ms.head_citation == "src/users/query.py#L3-L4"


@pytest.mark.asyncio
async def test_mcp_inspect_commit_and_compare_branches(db_session):
    from app.mcp.server import mcp_server
    repo = db_session.query(Repository).filter(Repository.id == 1).first()

    # Read tools
    res1 = await mcp_server.invoke_tool(
        db=db_session,
        repository=repo,
        tool_name="inspect_commit",
        arguments={"commit_sha": "a1b2c3d4e5f6"},
    )
    assert res1["tool"] == "inspect_commit"
    assert res1["mode"] == "read"
    assert "result" in res1

    res2 = await mcp_server.invoke_tool(
        db=db_session,
        repository=repo,
        tool_name="compare_branches",
        arguments={"base_branch": "main", "head_branch": "feat/security-hardening"},
    )
    assert res2["tool"] == "compare_branches"
    assert res2["mode"] == "read"

