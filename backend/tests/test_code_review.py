import hashlib
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.code_review.agent import code_review_agent
from app.core.database import Base, get_db
from app.main import app
from app.models.execution import ApprovalRequest, CodeReviewRecord
from app.models.file import RepositoryFile
from app.models.repository import Repository

from sqlalchemy.pool import StaticPool

# Isolated in-memory SQLite database for test suite
TEST_DATABASE_URL = "sqlite:///:memory:"
test_engine = create_engine(
    TEST_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture(scope="module")
def setup_review_db():
    Base.metadata.create_all(bind=test_engine)
    db = TestingSessionLocal()
    app.dependency_overrides[get_db] = override_get_db

    # Seed repository
    repo = Repository(
        owner="codepilot-test",
        name="codepilot-review-test",
        full_name="codepilot-test/codepilot-review-test",
        url="https://github.com/codepilot-test/codepilot-review-test",
        default_branch="main",
        primary_language="Python",
        languages={"Python": 70.0, "TypeScript": 30.0},
        frameworks=["FastAPI", "React"],
        file_count=3,
        chunk_count=10,
        important_files=["src/service.py", "src/client.ts"],
    )
    db.add(repo)
    db.commit()
    db.refresh(repo)

    # Seed Python file with multiple defects:
    # 1. mutable default (line 5)
    # 2. SQL injection via string concatenation (line 9)
    # 3. Silent exception swallowing (line 12-13)
    py_code = """import os
import sqlite3

class OrderService:
    def process_orders(self, orders=[]):
        conn = sqlite3.connect(":memory:")
        cursor = conn.cursor()
        for order_id in orders:
            cursor.execute("SELECT * FROM orders WHERE id = '" + str(order_id) + "'")
            try:
                self.ship(order_id)
            except:
                pass

    def ship(self, order_id):
        return True
"""
    f1 = RepositoryFile(
        repository_id=repo.id,
        file_path="src/service.py",
        language="Python",
        line_count=len(py_code.splitlines()),
        size_bytes=len(py_code.encode()),
        content=py_code,
        content_hash=hashlib.sha256(py_code.encode()).hexdigest(),
        module_role="business_logic",
        is_important=True,
    )
    db.add(f1)

    # Seed TypeScript file with:
    # 1. loose equality (line 4)
    # 2. empty catch block (line 7)
    ts_code = """export class PaymentGateway {
    charge(amount: number, currency: string) {
        if (currency == 'USD') {
            try {
                this.executeCharge(amount);
            } catch (err) {}
        }
    }
    executeCharge(amount: number) {
        return amount > 0;
    }
}
"""
    f2 = RepositoryFile(
        repository_id=repo.id,
        file_path="src/client.ts",
        language="TypeScript",
        line_count=len(ts_code.splitlines()),
        size_bytes=len(ts_code.encode()),
        content=ts_code,
        content_hash=hashlib.sha256(ts_code.encode()).hexdigest(),
        module_role="integration",
        is_important=True,
    )
    db.add(f2)
    db.commit()

    yield db, repo
    app.dependency_overrides.pop(get_db, None)
    db.close()


def test_code_review_single_file_ast(setup_review_db):
    """
    Verify single file review identifies SQL injection, mutable default argument,
    and swallowed exceptions with exact line citations.
    """
    db, repo = setup_review_db
    result = code_review_agent.review_file(db=db, repository_id=repo.id, file_path="src/service.py")

    assert result.repository_id == repo.id
    assert result.mode == "file"
    assert result.verdict == "changes_requested"
    assert result.quality_score < 70.0
    assert result.total_comments >= 3

    categories = [c.category for c in result.comments]
    assert "security" in categories
    assert "logical_bug" in categories
    assert "error_handling" in categories

    # Verify SQL injection citation
    sql_comment = next(c for c in result.comments if c.category == "security")
    assert sql_comment.severity == "critical"
    assert sql_comment.start_line == 9
    assert "SQL Injection" in sql_comment.title
    assert sql_comment.suggested_improvement != ""

    # Verify mutable default citation
    mut_comment = next(c for c in result.comments if c.category == "logical_bug")
    assert mut_comment.severity == "high"
    assert mut_comment.start_line == 5
    assert "Mutable Default" in mut_comment.title
    assert mut_comment.suggested_diff is not None

    # Verify swallowed exception citation
    err_comment = next(c for c in result.comments if c.category == "error_handling")
    assert err_comment.severity == "high"
    assert err_comment.start_line == 12


def test_code_review_multi_file(setup_review_db):
    """
    Verify multi-file review reviews both Python and TypeScript files,
    detecting polyglot defects (loose equality, empty catch).
    """
    db, repo = setup_review_db
    result = code_review_agent.review_files(
        db=db, repository_id=repo.id, file_paths=["src/service.py", "src/client.ts"]
    )

    assert result.mode == "files"
    assert len(result.reviewed_files) == 2
    assert "src/client.ts" in result.reviewed_files

    # Check TypeScript defects found
    ts_comments = [c for c in result.comments if c.file_path == "src/client.ts"]
    assert len(ts_comments) >= 2

    # Loose equality
    eq_comment = next((c for c in ts_comments if "Loose Equality" in c.title), None)
    assert eq_comment is not None
    assert eq_comment.start_line == 3 or eq_comment.start_line == 4

    # Empty catch block
    catch_comment = next((c for c in ts_comments if "Empty Catch" in c.title), None)
    assert catch_comment is not None


def test_code_review_git_diff_parser_and_review(setup_review_db):
    """
    Verify Git diff parser processes unified diffs and anchors comments to hunk line numbers.
    """
    db, repo = setup_review_db

    sample_diff = """diff --git a/backend/runner.py b/backend/runner.py
index 1234567..89abcdef 100644
--- a/backend/runner.py
+++ b/backend/runner.py
@@ -10,6 +10,8 @@ def execute_command(user_input):
+    import os
+    os.system("echo " + user_input)
     return True
"""
    parsed = code_review_agent.parse_git_diff(sample_diff)
    assert len(parsed) == 1
    assert parsed[0].new_path == "backend/runner.py"
    assert len(parsed[0].added_lines) == 2

    diff_result = code_review_agent.review_diff(
        db=db, repository_id=repo.id, diff_text=sample_diff, diff_name="Feature Diff"
    )

    assert diff_result.mode == "diff"
    assert diff_result.total_comments >= 1
    sec_comment = next(c for c in diff_result.comments if c.category == "security")
    assert "Command Injection" in sec_comment.title
    assert sec_comment.diff_hunk is not None
    assert "os.system" in sec_comment.diff_hunk


def test_multi_language_defect_patterns():
    """
    Verify AST pattern matching across Java, Go, Rust, C/C++, and Python async blocking.
    """
    # Java reference comparison and empty catch
    java_code = """public class AuthService {
    public boolean verifyToken(String a, String b) {
        if (a == "SECRET") {
            try {
                process();
            } catch (Exception e) {}
        }
        return true;
    }
}"""
    j_comments = code_review_agent.analyze_source_ast("AuthService.java", java_code, "Java")
    assert any("Reference Equality" in c.title for c in j_comments)
    assert any("Empty Catch" in c.title for c in j_comments)

    # Go ignored error
    go_code = """package main
func handleReq() {
    _ = writeToDisk()
}"""
    go_comments = code_review_agent.analyze_source_ast("main.go", go_code, "Go")
    assert any("Unhandled Return Value" in c.title for c in go_comments)

    # Rust unwrap in production
    rust_code = """pub fn compute_metrics() -> i32 {
    let val = parse_num().unwrap();
    val * 2
}"""
    rust_comments = code_review_agent.analyze_source_ast("lib.rs", rust_code, "Rust")
    assert any(".unwrap()" in c.title for c in rust_comments)

    # C/C++ unsafe strcpy
    c_code = """void copy_buffer(char *src) {
    char dest[32];
    strcpy(dest, src);
}"""
    c_comments = code_review_agent.analyze_source_ast("engine.c", c_code, "C")
    assert any("Unsafe Memory Function" in c.title for c in c_comments)

    # Python async blocking time.sleep
    py_async = """import time
async def fetch_data():
    time.sleep(5)
    return True"""
    async_comments = code_review_agent.analyze_source_ast("async_handler.py", py_async, "Python")
    assert any("Synchronous Blocking Call" in c.title for c in async_comments)


def test_automated_pr_generator_and_human_approval_guardrail(setup_review_db):
    """
    Verify automated PR proposal generation creates unified diff, conventional commit message,
    and explicitly enqueues proposal in approval queue (NEVER auto-merges!).
    """
    db, repo = setup_review_db

    proposal = code_review_agent.generate_automated_pr_proposal(
        db=db,
        repository_id=repo.id,
        title="fix(security): sanitize sql queries and remove mutable default",
        target_files=["src/service.py"],
        commit_message="fix(security): sanitize sql queries and remove mutable default",
    )

    assert proposal.title == "fix(security): sanitize sql queries and remove mutable default"
    assert proposal.branch_name.startswith("codepilot/")
    assert proposal.base_branch == "main"
    assert proposal.status == "pending_approval"
    assert proposal.approval_id is not None
    assert "--- a/src/service.py" in proposal.unified_diff
    assert len(proposal.verification_checklist) >= 4

    # Verify strict human approval record in database
    approval_rec = db.query(ApprovalRequest).filter(ApprovalRequest.id == proposal.approval_id).first()
    assert approval_rec is not None
    assert approval_rec.status == "pending"
    assert approval_rec.tool_name == "create_pull_request"
    assert "Human-in-the-Loop Guardrail" in approval_rec.proposed_payload.get("body", "")
    assert approval_rec.reviewed_at is None  # Guardrail: never auto-approved!


def test_code_review_api_endpoints(setup_review_db):
    """
    Verify HTTP API endpoints:
    POST /api/v1/code-review/review
    POST /api/v1/code-review/generate-pr
    GET  /api/v1/code-review/{id}/history
    GET  /api/v1/code-review/{id}/summary
    """
    db, repo = setup_review_db
    client = TestClient(app)

    # 1. POST /review (mode="file")
    resp = client.post(
        "/api/v1/code-review/review",
        json={"repository_id": repo.id, "mode": "file", "file_path": "src/service.py"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["repository_id"] == repo.id
    assert data["verdict"] == "changes_requested"
    assert len(data["comments"]) >= 3

    # 2. POST /generate-pr
    pr_resp = client.post(
        "/api/v1/code-review/generate-pr",
        json={
            "repository_id": repo.id,
            "title": "fix: mitigate sql injection in service",
            "target_files": ["src/service.py"],
        },
    )
    assert pr_resp.status_code == 200
    pr_data = pr_resp.json()
    assert pr_data["status"] == "pending_approval"
    assert pr_data["approval_id"] is not None

    # 3. GET /{id}/history
    hist_resp = client.get(f"/api/v1/code-review/{repo.id}/history")
    assert hist_resp.status_code == 200
    hist_data = hist_resp.json()
    assert hist_data["count"] >= 1
    assert hist_data["history"][0]["mode"] == "file"

    # 4. GET /{id}/summary
    summary_resp = client.get(f"/api/v1/code-review/{repo.id}/summary")
    assert summary_resp.status_code == 200
    sum_data = summary_resp.json()
    assert sum_data["repository_id"] == repo.id
    assert sum_data["total_reviews"] >= 1
    assert sum_data["latest_verdict"] == "changes_requested"
