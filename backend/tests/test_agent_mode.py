import hashlib
from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.main import app
from app.models.execution import AgentTaskRecord
from app.models.file import RepositoryFile
from app.models.repository import Repository


def _seed_agent_repo(db):
    old = db.query(Repository).filter(Repository.full_name == "codepilot-test/agent-mode-test").first()
    if old:
        db.delete(old)
        db.commit()

    repo = Repository(
        name="agent-mode-test",
        owner="codepilot-test",
        full_name="codepilot-test/agent-mode-test",
        url="https://github.com/codepilot-test/agent-mode-test",
        description="Controlled repo for CodePilot Agent Mode testing",
        primary_language="Python",
        languages={"Python": 100.0},
        frameworks=["FastAPI"],
        default_branch="main",
        status="ready",
    )
    db.add(repo)
    db.flush()

    buggy_code = '''def compute_ratio(total: float, count: float) -> float:
    return total / count
'''
    db.add(
        RepositoryFile(
            repository_id=repo.id,
            file_path="app/math_utils.py",
            language="Python",
            module_role="service",
            line_count=2,
            size_bytes=len(buggy_code.encode("utf-8")),
            content_hash=hashlib.sha256(buggy_code.encode("utf-8")).hexdigest(),
            content=buggy_code,
            imports=[],
            symbols=[{"name": "compute_ratio", "symbol_type": "function", "start_line": 1, "end_line": 2}],
            is_important=True,
        )
    )
    db.commit()
    db.refresh(repo)
    return repo


def test_agent_mode_full_workflow_and_security_gates():
    db = SessionLocal()
    repo_id = None
    try:
        repo = _seed_agent_repo(db)
        repo_id = repo.id
    finally:
        db.close()

    client = TestClient(app)
    try:
        # Step 1: Create Agent Task -> plan, diff, pre-flight, pending approval
        res = client.post(
            "/api/v1/agent/tasks",
            json={
                "repository_id": repo_id,
                "task_prompt": "Fix the division by zero bug in compute_ratio and add regression tests",
                "target_file_hint": "app/math_utils.py",
                "use_llm": False,
            },
        )
        assert res.status_code == 200
        task = res.json()
        task_id = task["id"]
        approval_token = task["patch_approval"]["approval_token"]

        assert task["status"] == "patch_proposed"
        assert task["patch_approval"]["status"] == "pending"
        assert len(task["implementation_plan"]) >= 3
        assert len(task["proposed_patches"]) == 1
        assert "raise ValueError" in task["proposed_patches"][0]["patched_content"]
        assert "@@" in task["combined_diff"]

        # Security Gate 1: Applying unapproved patch MUST return 403
        blocked_unapproved = client.post(
            f"/api/v1/agent/task/{task_id}/apply-and-generate-tests",
            json={"approval_token": approval_token},
        )
        assert blocked_unapproved.status_code == 403

        # Security Gate 2: Forged approval token MUST return 403
        blocked_forged = client.post(
            f"/api/v1/agent/task/{task_id}/apply-and-generate-tests",
            json={"approval_token": "forged-invalid-token-123456"},
        )
        assert blocked_forged.status_code == 403

        # Security Gate 3: Preparing PR before approval MUST return 403
        blocked_pr = client.post(
            f"/api/v1/agent/task/{task_id}/prepare-pr",
            json={"head_branch": "fix/zero-div"},
        )
        assert blocked_pr.status_code == 403

        # Step 2: Explicitly approve the patch
        rev = client.post(
            f"/api/v1/agent/task/{task_id}/review-patch",
            json={"decision": "approve", "reviewer_note": "Verified zero-division guard diff"},
        )
        assert rev.status_code == 200
        assert rev.json()["patch_approval"]["status"] == "approved"

        # Step 3: Apply approved patch in isolated workspace & generate TestForge regression tests
        applied = client.post(
            f"/api/v1/agent/task/{task_id}/apply-and-generate-tests",
            json={"approval_token": approval_token},
        )
        assert applied.status_code == 200
        applied_body = applied.json()
        assert applied_body["status"] == "tests_generated"
        test_token = applied_body["generated_test_info"]["test_approval_token"]
        assert applied_body["generated_test_info"]["approval_status"] == "pending"

        # Security Gate 4: Executing unapproved generated tests MUST return 403
        blocked_test = client.post(
            f"/api/v1/agent/task/{task_id}/execute-tests",
            json={"test_approval_token": test_token},
        )
        assert blocked_test.status_code == 403

        # Step 4: Explicitly approve generated regression tests
        app_t = client.post(
            f"/api/v1/agent/task/{task_id}/approve-tests",
            json={"decision": "approve", "reviewer_note": "Regression tests look clean"},
        )
        assert app_t.status_code == 200
        assert app_t.json()["generated_test_info"]["approval_status"] == "approved"

        # Step 5: Execute approved regression tests in isolated workspace
        exec_res = client.post(
            f"/api/v1/agent/task/{task_id}/execute-tests",
            json={"test_approval_token": test_token},
        )
        assert exec_res.status_code == 200
        exec_body = exec_res.json()
        assert exec_body["status"] == "tests_executed"
        assert exec_body["test_execution_result"]["total_tests"] >= 1
        assert exec_body["final_summary"] != ""

        # Step 6: Prepare human-approved MCP PR proposal
        pr_res = client.post(
            f"/api/v1/agent/task/{task_id}/prepare-pr",
            json={"head_branch": "fix/zero-division-guard"},
        )
        assert pr_res.status_code == 200
        pr_body = pr_res.json()
        assert pr_body["status"] == "pr_proposed"
        assert pr_body["mcp_pr_proposal"]["approval_status"] == "pending"
        assert pr_body["mcp_pr_proposal"]["tool_name"] == "prepare_pull_request"

        # Verify production RepositoryFile content in DB was NEVER overwritten
        db2 = SessionLocal()
        try:
            orig_rf = (
                db2.query(RepositoryFile)
                .filter(RepositoryFile.repository_id == repo_id, RepositoryFile.file_path == "app/math_utils.py")
                .first()
            )
            assert "raise ValueError" not in orig_rf.content
        finally:
            db2.close()
    finally:
        db = SessionLocal()
        try:
            r = db.query(Repository).filter(Repository.id == repo_id).first()
            if r:
                db.delete(r)
                db.commit()
        finally:
            db.close()


def test_agent_mode_tampered_patch_invalidates_approval():
    db = SessionLocal()
    repo_id = None
    try:
        repo = _seed_agent_repo(db)
        repo_id = repo.id
    finally:
        db.close()

    client = TestClient(app)
    try:
        res = client.post(
            "/api/v1/agent/tasks",
            json={
                "repository_id": repo_id,
                "task_prompt": "Add Google authentication to this project",
                "use_llm": False,
            },
        )
        assert res.status_code == 200
        task = res.json()
        task_id = task["id"]
        token = task["patch_approval"]["approval_token"]

        # Approve patch
        rev = client.post(
            f"/api/v1/agent/task/{task_id}/review-patch",
            json={"decision": "approve"},
        )
        assert rev.status_code == 200

        # Simulate patch content tampering after approval
        db2 = SessionLocal()
        try:
            rec = db2.query(AgentTaskRecord).filter(AgentTaskRecord.id == task_id).first()
            tampered = list(rec.proposed_patches)
            tampered[0] = dict(tampered[0])
            tampered[0]["patched_content"] += "\n# TAMPERED MALICIOUS LINE\n"
            rec.proposed_patches = tampered
            db2.commit()
        finally:
            db2.close()

        # Applying tampered patch MUST be blocked with 403 and invalidate approval!
        blocked = client.post(
            f"/api/v1/agent/task/{task_id}/apply-and-generate-tests",
            json={"approval_token": token},
        )
        assert blocked.status_code == 403
        assert "modified after approval" in blocked.json()["detail"].lower()
    finally:
        db = SessionLocal()
        try:
            r = db.query(Repository).filter(Repository.id == repo_id).first()
            if r:
                db.delete(r)
                db.commit()
        finally:
            db.close()
