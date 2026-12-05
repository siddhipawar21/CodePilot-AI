import os
import sys
import time

os.environ["FORCE_OFFLINE_AI"] = "1"
sys.path.insert(0, "backend")

from app.core.config import settings
settings.FORCE_OFFLINE_AI = True

from fastapi.testclient import TestClient
from app.main import app

print("Starting debug test runner...")
client = TestClient(app)

print("Step 1: Health")
t0 = time.time()
r = client.get("/health")
print(f"Health: {r.status_code} in {time.time()-t0:.2f}s")

print("Step 1b: AI test")
t0 = time.time()
r = client.get("/api/v1/ai/test")
print(f"AI test: {r.status_code} in {time.time()-t0:.2f}s")

print("Step 2: Overview")
t0 = time.time()
r = client.get("/api/v1/repositories/overview")
repo_id = r.json()["repositories"][0]["id"]
print(f"Overview: {r.status_code} (repo_id={repo_id}) in {time.time()-t0:.2f}s")

print("Step 3: Repo details")
t0 = time.time()
r = client.get(f"/api/v1/repositories/{repo_id}")
sample_file = r.json()["important_files"][0]
print(f"Details: {r.status_code} (sample={sample_file}) in {time.time()-t0:.2f}s")

print("Step 4: Chat ask")
t0 = time.time()
r = client.post("/api/v1/chat/ask", json={"repository_id": repo_id, "question": "How does the RAG hybrid retriever work?"})
print(f"Chat ask: {r.status_code} in {time.time()-t0:.2f}s")

print("Step 4b: Negative query")
t0 = time.time()
r = client.post("/api/v1/chat/ask", json={"repository_id": repo_id, "question": "Where is the Solidity blockchain contract?"})
print(f"Negative: {r.status_code} in {time.time()-t0:.2f}s")

print("Step 5: Architecture")
t0 = time.time()
r = client.get(f"/api/v1/architecture/{repo_id}")
print(f"Architecture: {r.status_code} in {time.time()-t0:.2f}s")

print("Step 6: Onboarding")
t0 = time.time()
r = client.post("/api/v1/onboarding/generate", json={"repository_id": repo_id, "experience_level": "Beginner", "preferred_language": "Python", "area_of_interest": "RAG", "contribution_type": "Feature"})
print(f"Onboarding: {r.status_code} in {time.time()-t0:.2f}s")

print("Step 7: Quality")
t0 = time.time()
r = client.get(f"/api/v1/repositories/{repo_id}/quality")
print(f"Quality: {r.status_code} in {time.time()-t0:.2f}s")

print("Step 8: MCP")
t0 = time.time()
r = client.post("/api/v1/mcp/invoke", json={"repository_id": repo_id, "tool_name": "list_issues", "arguments": {"state": "open"}})
print(f"MCP: {r.status_code} in {time.time()-t0:.2f}s")

print("Step 9: Testing generate")
t0 = time.time()
r = client.post("/api/v1/testing/generate", json={"repository_id": repo_id, "file_path": sample_file, "target_symbol": "", "test_type": "unit"})
gen = r.json()
print(f"Testing generate: {r.status_code} in {time.time()-t0:.2f}s")

print("Step 9b: Testing execute")
t0 = time.time()
r = client.post("/api/v1/testing/execute", json={
    "repository_id": repo_id,
    "file_path": sample_file,
    "target_symbol": gen["target_symbol"],
    "test_type": "unit",
    "generated_test_code": gen["generated_test_code"],
    "edge_cases_covered": gen["edge_cases_covered"],
    "developer_approved": True,
})
print(f"Testing execute: {r.status_code} in {time.time()-t0:.2f}s")

print("Step 10: Sync")
t0 = time.time()
r = client.post(f"/api/v1/sync/{repo_id}/trigger")
print(f"Sync: {r.status_code} in {time.time()-t0:.2f}s")

print("Step 10b: Evaluate")
t0 = time.time()
r = client.post(f"/api/v1/chat/evaluate/{repo_id}")
print(f"Evaluate: {r.status_code} in {time.time()-t0:.2f}s")

print("ALL STEPS COMPLETED!")
