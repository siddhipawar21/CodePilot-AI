import os
import sys
import json

os.environ["DATABASE_URL"] = "sqlite:///backend/eval_data/eval.db"
os.environ["FORCE_OFFLINE_AI"] = "1"
sys.path.insert(0, "backend")

from app.core.database import SessionLocal
from app.models.repository import Repository
from app.agents.orchestrator import orchestrator

db = SessionLocal()
repo = db.query(Repository).filter(Repository.full_name == "pallets/click").first()

for q in [
    "How is FastAPI dependency injection configured in this repository?",
    "Where is the async event loop runner or asyncio background worker defined in click?"
]:
    res = orchestrator.answer_repository_question(db, repo, q, top_k=4)
    print(f"Q: {q}")
    print(f"Status: {res['verification_status']} | Abstention: {res['abstention_reason']} | Citations: {len(res['citations'])}")
    print(f"Answer:\n{res['answer']}\n{'-'*60}")
