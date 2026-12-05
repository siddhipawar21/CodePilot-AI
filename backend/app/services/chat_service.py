from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from app.agents.orchestrator import orchestrator
from app.models.conversation import Citation, Conversation, Message
from app.models.repository import Repository


class ChatService:
    """Manages repository-grounded conversations, message history, and verified source citations."""

    def ask_question(
        self,
        db: Session,
        repository: Repository,
        question: str,
        conversation_id: Optional[int] = None,
        file_path_filter: Optional[str] = None,
        language_filter: Optional[str] = None,
    ) -> Dict[str, Any]:
        conversation = None
        if conversation_id:
            conversation = (
                db.query(Conversation)
                .filter(
                    Conversation.id == conversation_id,
                    Conversation.repository_id == repository.id,
                )
                .first()
            )

        if not conversation:
            conversation = Conversation(
                repository_id=repository.id,
                title=question[:80],
            )
            db.add(conversation)
            db.commit()
            db.refresh(conversation)

        # Fetch recent history
        past_msgs = (
            db.query(Message)
            .filter(Message.conversation_id == conversation.id)
            .order_by(Message.id.asc())
            .all()
        )
        history_payload = [{"role": m.role, "content": m.content} for m in past_msgs[-6:]]

        # Save user message
        user_msg = Message(
            conversation_id=conversation.id,
            role="user",
            content=question,
            verification_status="user_query",
            confidence_score=1.0,
        )
        db.add(user_msg)
        db.commit()

        # Run Agent Orchestrator
        result = orchestrator.answer_repository_question(
            db=db,
            repository=repository,
            question=question,
            conversation_history=history_payload,
            file_path_filter=file_path_filter,
            language_filter=language_filter,
        )

        # Save assistant message and citations
        assistant_msg = Message(
            conversation_id=conversation.id,
            role="assistant",
            content=result["answer"],
            verification_status=result["verification_status"],
            confidence_score=result["confidence_score"],
            latency_ms=result["latency_ms"],
            agent_trace=result["agent_trace"],
        )
        db.add(assistant_msg)
        db.flush()

        for cit in result["citations"]:
            db.add(
                Citation(
                    message_id=assistant_msg.id,
                    chunk_uid=cit.get("chunk_uid", ""),
                    file_path=cit["file_path"],
                    symbol_name=cit.get("symbol_name", ""),
                    symbol_type=cit.get("symbol_type", "code"),
                    start_line=cit["start_line"],
                    end_line=cit["end_line"],
                    snippet=cit.get("snippet", ""),
                    relevance_score=cit.get("relevance_score", 0.0),
                )
            )

        db.commit()
        db.refresh(assistant_msg)

        return {
            "conversation_id": conversation.id,
            "message_id": assistant_msg.id,
            "repository_id": repository.id,
            "repository_name": repository.full_name,
            "question": question,
            "answer": result["answer"],
            "verification_status": result["verification_status"],
            "confidence_score": result["confidence_score"],
            "latency_ms": result["latency_ms"],
            "agent_trace": result["agent_trace"],
            "citations": result["citations"],
            "retrieval_status": result.get("retrieval_status"),
            "abstention_reason": result.get("abstention_reason"),
            "generation_mode": result.get("generation_mode"),
            "retrieval_diagnostics": result.get("retrieval_diagnostics", {}),
            "rejected_citations": result.get("rejected_citations", []),
        }

    def list_conversations(self, db: Session, repository_id: int) -> List[Dict[str, Any]]:
        convs = (
            db.query(Conversation)
            .filter(Conversation.repository_id == repository_id)
            .order_by(Conversation.updated_at.desc())
            .limit(15)
            .all()
        )
        out = []
        for c in convs:
            msgs = (
                db.query(Message)
                .filter(Message.conversation_id == c.id)
                .order_by(Message.id.asc())
                .all()
            )
            out.append(
                {
                    "id": c.id,
                    "repository_id": c.repository_id,
                    "title": c.title,
                    "created_at": c.created_at.isoformat() if c.created_at else None,
                    "messages": [
                        {
                            "id": m.id,
                            "role": m.role,
                            "content": m.content,
                            "verification_status": m.verification_status,
                            "confidence_score": m.confidence_score,
                            "latency_ms": m.latency_ms,
                            "agent_trace": m.agent_trace or [],
                            "citations": [
                                {
                                    "chunk_uid": cit.chunk_uid,
                                    "file_path": cit.file_path,
                                    "symbol_name": cit.symbol_name,
                                    "symbol_type": cit.symbol_type,
                                    "start_line": cit.start_line,
                                    "end_line": cit.end_line,
                                    "snippet": cit.snippet,
                                    "relevance_score": cit.relevance_score,
                                }
                                for cit in m.citations
                            ],
                        }
                        for m in msgs
                    ],
                }
            )
        return out


chat_service = ChatService()
