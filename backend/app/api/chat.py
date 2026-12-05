import asyncio
import json
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.rag.evaluation import retrieval_evaluator
from app.services.chat_service import chat_service
from app.services.repository_service import repository_service

router = APIRouter(prefix="/chat", tags=["AI Code Assistant & RAG"])


class ChatQuestionRequest(BaseModel):
    repository_id: int
    question: str = Field(..., min_length=2, max_length=2000)
    conversation_id: Optional[int] = None
    file_path_filter: Optional[str] = None
    language_filter: Optional[str] = None


@router.post("/ask")
def ask_repository_question(payload: ChatQuestionRequest, db: Session = Depends(get_db)):
    repo = repository_service.get_repository(db, payload.repository_id)
    if not repo:
        raise HTTPException(status_code=404, detail=f"Repository #{payload.repository_id} not found.")

    return chat_service.ask_question(
        db=db,
        repository=repo,
        question=payload.question,
        conversation_id=payload.conversation_id,
        file_path_filter=payload.file_path_filter,
        language_filter=payload.language_filter,
    )


@router.post("/stream")
async def stream_repository_question(payload: ChatQuestionRequest, db: Session = Depends(get_db)):
    repo = repository_service.get_repository(db, payload.repository_id)
    if not repo:
        raise HTTPException(status_code=404, detail=f"Repository #{payload.repository_id} not found.")

    result = chat_service.ask_question(
        db=db,
        repository=repo,
        question=payload.question,
        conversation_id=payload.conversation_id,
        file_path_filter=payload.file_path_filter,
        language_filter=payload.language_filter,
    )

    async def event_generator():
        answer_text = result["answer"]
        chunk_size = 48
        for i in range(0, len(answer_text), chunk_size):
            token_chunk = answer_text[i : i + chunk_size]
            yield f"data: {json.dumps({'type': 'token', 'content': token_chunk})}\n\n"
            await asyncio.sleep(0.01)

        final_meta = {
            "type": "complete",
            "conversation_id": result["conversation_id"],
            "message_id": result["message_id"],
            "verification_status": result["verification_status"],
            "confidence_score": result["confidence_score"],
            "latency_ms": result["latency_ms"],
            "agent_trace": result["agent_trace"],
            "citations": result["citations"],
        }
        yield f"data: {json.dumps(final_meta)}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@router.get("/conversations/{repo_id}")
def get_conversations(repo_id: int, db: Session = Depends(get_db)):
    return {"conversations": chat_service.list_conversations(db, repo_id)}


@router.post("/evaluate/{repo_id}")
def run_rag_evaluation(repo_id: int, db: Session = Depends(get_db)):
    repo = repository_service.get_repository(db, repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail=f"Repository #{repo_id} not found.")
    return retrieval_evaluator.run_evaluation(db, repo)


@router.get("/evaluate/{repo_id}")
def get_rag_evaluation(repo_id: int, db: Session = Depends(get_db)):
    repo = repository_service.get_repository(db, repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail=f"Repository #{repo_id} not found.")
    cached = retrieval_evaluator.last_run_By_repo.get(repo_id)
    if cached:
        return cached
    return retrieval_evaluator.run_evaluation(db, repo)
