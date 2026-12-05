"""
CodePilot AI — Phase 10 End-to-End 10-Step Product Workflow Validation
======================================================================
Executes all 10 end-to-end engineering workflow steps against a controlled local repository
through real FastAPI endpoints, SQLite persistence, Qdrant retrieval, Tree-sitter AST,
Bug Detective, Change Intelligence, Security Auditor, TestForge AI, CodePilot Agent Mode,
and MCP Approval Workflow. Zero mocked/fabricated success responses.
"""

import hashlib
import subprocess
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.ingestion.indexer import repository_indexer
from app.ingestion.language_detector import detect_frameworks, detect_language, detect_module_role, is_important_file
from app.ingestion.repository_loader import RepositoryLoader
from app.main import app
from app.models.repository import IndexingJob, Repository


def _create_controlled_local_repo(root: Path) -> None:
    (root / "app" / "api").mkdir(parents=True)
    (root / "app" / "services").mkdir(parents=True)
    (root / "app" / "models").mkdir(parents=True)
    (root / "tests").mkdir(parents=True)

    (root / "requirements.txt").write_text("fastapi==0.115.0\npytest==8.0.0\npyyaml==5.3.1\n", encoding="utf-8")
    (root / ".env.example").write_text("APP_ENV=development\nAUTH_TOKEN_ISSUER=codepilot-demo\n", encoding="utf-8")

    (root / "app" / "main.py").write_text(
        '''from fastapi import FastAPI
from app.api.routes import router

app = FastAPI(title="Demo Billing Service")
app.include_router(router)
''',
        encoding="utf-8",
    )

    (root / "app" / "services" / "auth.py").write_text(
        '''"""Authentication service verifying bearer tokens."""
import hashlib


def verify_user_token(token: str) -> dict:
    """Validates non-empty authentication token and returns user claims."""
    if not token or not token.startswith("tok_"):
        raise ValueError("Invalid bearer token")
    digest = hashlib.sha256(token.encode("utf-8")).hexdigest()
    return {"authenticated": True, "token_fingerprint": digest[:12]}
''',
        encoding="utf-8",
    )

    (root / "app" / "services" / "billing.py").write_text(
        '''"""Billing calculation module with an intentional division-by-zero & security defect for demo."""
import subprocess


def calculate_unit_price(total_amount: float, quantity: float) -> float:
    return total_amount / quantity


def export_invoice_cli(invoice_id: str):
    return subprocess.run(f"echo {invoice_id}", shell=True, capture_output=True)
''',
        encoding="utf-8",
    )

    (root / "app" / "api" / "routes.py").write_text(
        '''from fastapi import APIRouter
from app.services.auth import verify_user_token
from app.services.billing import calculate_unit_price

router = APIRouter(prefix="/billing")


@router.get("/quote")
def get_quote(token: str, total: float, qty: float):
    user = verify_user_token(token)
    price = calculate_unit_price(total, qty)
    return {"user": user, "unit_price": price}
''',
        encoding="utf-8",
    )

    (root / "tests" / "test_auth.py").write_text(
        '''from app.services.auth import verify_user_token

def test_valid_token():
    res = verify_user_token("tok_demo123")
    assert res["authenticated"] is True
''',
        encoding="utf-8",
    )


def test_ten_step_product_workflow_e2e():
    client = TestClient(app)
    repo_id = None

    with tempfile.TemporaryDirectory(prefix="codepilot_demo_repo_") as tmpdir:
        repo_path = Path(tmpdir)
        _create_controlled_local_repo(repo_path)

        # Initialize git repo for realistic commit history
        subprocess.run(["git", "init"], cwd=repo_path, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.email", "demo@codepilot.ai"], cwd=repo_path, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "CodePilot Demo"], cwd=repo_path, check=True, capture_output=True)
        subprocess.run(["git", "add", "."], cwd=repo_path, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "feat: initial billing & auth service"], cwd=repo_path, check=True, capture_output=True)

        demo_url = "https://github.com/codepilot-test/controlled-e2e-demo"

        # Clean any stale demo repo
        db = SessionLocal()
        try:
            stale = db.query(Repository).filter(Repository.url == demo_url).first()
            if stale:
                db.delete(stale)
                db.commit()
        finally:
            db.close()

        try:
            # STEP 1 & 2: Connect & ingest controlled local git repository via real indexer (AST + Chunker + Qdrant)
            raw_files = []
            for p in sorted(repo_path.rglob("*")):
                if p.is_file() and ".git" not in p.parts:
                    rel = p.relative_to(repo_path).as_posix()
                    text = p.read_text(encoding="utf-8")
                    raw_files.append(
                        {
                            "file_path": rel,
                            "language": detect_language(rel) or "Text",
                            "content": text,
                            "size_bytes": len(text.encode("utf-8")),
                            "line_count": len(text.splitlines()),
                            "is_important": is_important_file(rel),
                            "module_role": detect_module_role(rel),
                        }
                    )
            loader = RepositoryLoader()
            head_sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo_path, text=True).strip()
            loaded_data = {
                "metadata": {
                    "owner": "codepilot-test",
                    "name": "controlled-e2e-demo",
                    "full_name": "codepilot-test/controlled-e2e-demo",
                    "url": demo_url,
                    "description": "Controlled local git repository for 10-step E2E validation",
                    "default_branch": "main",
                    "latest_commit_sha": head_sha,
                    "primary_language": "Python",
                    "languages": {"Python": 90.0, "Text": 10.0},
                    "frameworks": detect_frameworks(raw_files),
                    "file_count": len(raw_files),
                    "important_files": [f["file_path"] for f in raw_files if f["is_important"]],
                    "folder_tree": loader._build_folder_tree([f["file_path"] for f in raw_files]),
                },
                "files": raw_files,
            }

            db = SessionLocal()
            try:
                repo_obj = Repository(
                    name="controlled-e2e-demo",
                    owner="codepilot-test",
                    full_name="codepilot-test/controlled-e2e-demo",
                    url=demo_url,
                    status="indexing",
                )
                db.add(repo_obj)
                db.commit()
                db.refresh(repo_obj)
                job = IndexingJob(repository_id=repo_obj.id, status="running", stage="indexing", progress_percent=20, logs=[])
                db.add(job)
                db.commit()
                db.refresh(job)
                repo_obj = repository_indexer.index_loaded_repository(db=db, repository=repo_obj, job=job, loaded_data=loaded_data)
                repo_id = repo_obj.id
                assert repo_obj.file_count >= 5
                assert repo_obj.chunk_count >= 3
            finally:
                db.close()

            # Verify API exposes the ingested repository cleanly
            repo_get = client.get(f"/api/v1/repositories/{repo_id}")
            assert repo_get.status_code == 200
            assert repo_get.json()["file_count"] >= 5

            # STEP 3: Ask "Explain the architecture of this repository." + Architecture Graph
            arch_graph = client.get(f"/api/v1/architecture/{repo_id}")
            assert arch_graph.status_code == 200
            assert len(arch_graph.json()["api_endpoints"]) >= 1

            arch_qa = client.post(
                f"/api/v1/architecture/{repo_id}/ask",
                json={"question": "Explain the architecture of this repository."},
            )
            assert arch_qa.status_code == 200
            assert arch_qa.json()["answer"]
            assert len(arch_qa.json()["citations"]) >= 1

            # STEP 4: Ask "Where is authentication implemented?"
            auth_chat = client.post(
                "/api/v1/chat/ask",
                json={"repository_id": repo_id, "question": "Where is authentication implemented?"},
            )
            assert auth_chat.status_code == 200
            auth_body = auth_chat.json()
            assert any("auth.py" in c["file_path"] for c in auth_body["citations"])

            # STEP 5: Run Bug Detective
            bug_res = client.post(
                "/api/v1/bug-detective/investigate",
                json={"repository_id": repo_id, "mode": "repo"},
            )
            assert bug_res.status_code == 200
            assert "findings" in bug_res.json()

            # STEP 6: Analyze a diff with Change Intelligence
            sample_diff = """diff --git a/app/services/billing.py b/app/services/billing.py
--- a/app/services/billing.py
+++ b/app/services/billing.py
@@ -4,3 +4,5 @@ import subprocess
 def calculate_unit_price(total_amount: float, quantity: float) -> float:
+    if quantity == 0:
+        raise ValueError("quantity must be non-zero")
     return total_amount / quantity
"""
            ci_res = client.post(
                "/api/v1/change-intelligence/analyze",
                json={
                    "repository_id": repo_id,
                    "source_type": "local_uncommitted",
                    "diff_text": sample_diff,
                },
            )
            assert ci_res.status_code == 200, ci_res.text
            ci_body = ci_res.json()
            assert "risk_assessment" in ci_body
            assert ci_body["risk_assessment"]["level"].lower() in ("low", "medium", "high", "critical")

            # STEP 7: Run Security Auditor
            sec_res = client.post("/api/v1/security/scan", json={"repository_id": repo_id})
            assert sec_res.status_code == 200
            sec_body = sec_res.json()
            assert sec_body["total_findings"] >= 2  # shell=True + pyyaml==5.3.1
            sec_cats = {f["category"] for f in sec_body["findings"]}
            assert "Command Injection" in sec_cats
            assert "Vulnerable Dependencies" in sec_cats

            # STEP 8: TestForge — Generate, Approve, Execute test for untested billing.py
            gen_res = client.post(
                "/api/v1/testing/generate",
                json={
                    "repository_id": repo_id,
                    "file_path": "app/services/billing.py",
                    "target_symbol": "calculate_unit_price",
                    "test_type": "unit",
                },
            )
            assert gen_res.status_code == 200, gen_res.text
            gen_body = gen_res.json()
            tf_token = gen_body["approval_token"]

            tf_approve = client.post(
                "/api/v1/testing/approve",
                json={"approval_token": tf_token, "reviewer_note": "E2E demo approval"},
            )
            assert tf_approve.status_code == 200

            tf_exec = client.post(
                "/api/v1/testing/execute",
                json={
                    "repository_id": repo_id,
                    "file_path": "app/services/billing.py",
                    "target_symbol": "calculate_unit_price",
                    "test_type": "unit",
                    "generated_test_code": gen_body["generated_test_code"],
                    "edge_cases_covered": gen_body.get("edge_cases_covered", []),
                    "developer_approved": True,
                    "approval_token": tf_token,
                },
            )
            assert tf_exec.status_code == 200, tf_exec.text
            assert tf_exec.json()["total_tests"] >= 1

            # STEP 9: CodePilot Agent Mode — Plan -> Diff -> Approve -> Apply -> TestForge -> Execute -> Summary
            agent_create = client.post(
                "/api/v1/agent/tasks",
                json={
                    "repository_id": repo_id,
                    "task_prompt": "Fix the identified issue and add regression tests.",
                    "target_file_hint": "app/services/billing.py",
                    "use_llm": False,
                },
            )
            assert agent_create.status_code == 200, agent_create.text
            agent_task = agent_create.json()
            agent_id = agent_task["id"]
            patch_token = agent_task["patch_approval"]["approval_token"]
            assert "shell=False" in agent_task["proposed_patches"][0]["patched_content"]

            assert client.post(
                f"/api/v1/agent/task/{agent_id}/review-patch",
                json={"decision": "approve", "reviewer_note": "Approved in E2E demo"},
            ).status_code == 200

            applied = client.post(
                f"/api/v1/agent/task/{agent_id}/apply-and-generate-tests",
                json={"approval_token": patch_token},
            )
            assert applied.status_code == 200
            reg_token = applied.json()["generated_test_info"]["test_approval_token"]

            assert client.post(
                f"/api/v1/agent/task/{agent_id}/approve-tests",
                json={"decision": "approve"},
            ).status_code == 200

            executed = client.post(
                f"/api/v1/agent/task/{agent_id}/execute-tests",
                json={"test_approval_token": reg_token},
            )
            assert executed.status_code == 200
            assert executed.json()["final_summary"]

            # STEP 10: MCP Approval Workflow for Proposed Pull Request
            pr_prop = client.post(
                f"/api/v1/agent/task/{agent_id}/prepare-pr",
                json={"head_branch": "fix/billing-security-and-zero-div"},
            )
            assert pr_prop.status_code == 200
            approval_id = pr_prop.json()["mcp_pr_proposal"]["approval_id"]

            # Verify it shows up in MCP Approvals Queue and can be safely rejected (no external GitHub push in test)
            approvals_list = client.get(f"/api/v1/mcp/{repo_id}/approvals")
            assert approvals_list.status_code == 200
            assert any(a["approval_id"] == approval_id for a in approvals_list.json()["approvals"])

            decision = client.post(
                f"/api/v1/mcp/approvals/{approval_id}/decision",
                json={"decision": "reject", "reviewer_note": "Verified human gate in E2E demo"},
            )
            assert decision.status_code == 200
            assert decision.json()["approval_status"] == "rejected"

            # Verify Developer Onboarding Intelligence works on the ingested repo too
            onb = client.post(
                "/api/v1/onboarding/generate",
                json={"repository_id": repo_id, "learning_path": "Full-Stack Developer"},
            )
            assert onb.status_code == 200
            assert "AUTH_TOKEN_ISSUER" in {e["name"] for e in onb.json()["environment_variables"]}

            # Verify /health reports all engines online
            health = client.get("/api/v1/health")
            assert health.status_code == 200
            assert health.json()["engines"]["codepilot_agent_mode"] == "online"
            assert health.json()["engines"]["security_auditor"] == "online"
        finally:
            if repo_id:
                db = SessionLocal()
                try:
                    r = db.query(Repository).filter(Repository.id == repo_id).first()
                    if r:
                        db.delete(r)
                        db.commit()
                finally:
                    db.close()
