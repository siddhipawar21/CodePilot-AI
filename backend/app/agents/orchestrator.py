import time
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from app.agents.planning_agent import planning_agent
from app.agents.verification_agent import verification_agent
from app.models.file import RepositoryFile
from app.models.repository import Repository
from app.rag.answer_generator import build_answer
from app.rag.citations import verify_chunks
from app.rag.retriever import retriever


class AgentOrchestrator:
    """
    Coordinates the multi-agent RAG workflow:
    PlanningAgent -> HybridCodeRetriever (+ targeted search) -> CitationVerifier -> AnswerGenerator
    -> citation re-verification -> VerificationAgent.
    """

    def answer_repository_question(
        self,
        db: Session,
        repository: Repository,
        question: str,
        conversation_history: Optional[List[Dict[str, str]]] = None,
        file_path_filter: Optional[str] = None,
        language_filter: Optional[str] = None,
        top_k: int = 6,
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        trace: List[Dict[str, Any]] = []

        # Step 1: Planning
        plan = planning_agent.create_plan(question)
        trace.append({"agent": "PlanningAgent", "status": "completed", "detail": f"Intent: {plan['intent']}"})

        # Step 2: Hybrid retrieval (vector + BM25 + exact symbol + file hints, fused and reranked),
        #         with a targeted search of the original files before any "unavailable" verdict.
        retrieval = retriever.retrieve_with_diagnostics(
            db=db,
            repository_id=repository.id,
            query=question,
            top_k=top_k + (2 if plan["intent"] == "architecture_analysis" else 0),
            file_path_filter=file_path_filter,
            language_filter=language_filter,
        )
        raw_chunks = retrieval["chunks"]
        diag = retrieval["diagnostics"]
        trace.append(
            {
                "agent": "HybridCodeRetriever",
                "status": "completed",
                "detail": (
                    f"status={retrieval['status']}; {len(raw_chunks)} chunks; evidence={diag['evidence_score']}; "
                    f"targeted_search={'yes' if diag['fallback_search_used'] else 'no'}; sources={diag['candidate_counts']}"
                ),
            }
        )

        # Step 3: Citation verification against the original source files
        validated, rejected = verify_chunks(db, repository.id, raw_chunks)
        trace.append(
            {
                "agent": "CitationVerifier",
                "status": "completed",
                "detail": f"Verified {len(validated)} citation(s); rejected {len(rejected)}"
                + (f" ({', '.join(sorted({r['reason'] for r in rejected}))})" if rejected else ""),
            }
        )

        # Step 4: Grounded answer (verified facts / inferences / limits), citations re-verified afterwards
        known_paths = {p for (p,) in db.query(RepositoryFile.file_path).filter(RepositoryFile.repository_id == repository.id)}
        result = build_answer(
            repository_name=repository.full_name,
            question=question,
            validated_citations=validated,
            conversation_history=conversation_history,
            retrieval_status=retrieval["status"],
            retrieval_info=diag,
            rejected_chunks=rejected,
            known_paths=known_paths,
            indexed_file_count=len(known_paths),
            candidates_for_pointers=validated,
        )
        trace.append(
            {
                "agent": "AnswerGenerator",
                "status": "completed",
                "detail": f"mode={result.generation_mode}; abstention={result.abstention_reason or 'none'}",
            }
        )

        # Step 5: Final verification
        verification = verification_agent.verify_response(
            answer_markdown=result.answer,
            validated_citations=validated if result.abstention_reason is None else [],
            initial_status=result.verification_status,
            initial_confidence=result.confidence,
        )
        trace.append({"agent": "VerificationAgent", "status": "completed", "detail": verification["notes"]})

        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        # Abstentions still expose the closest verified material as pointers, but flagged so the UI can
        # distinguish "evidence for the answer" from "places to look".
        return {
            "answer": result.answer,
            "citations": [] if result.abstention_reason in ("not_in_repository", "insufficient_retrieval") else validated,
            "verification_status": verification["verification_status"],
            "confidence_score": verification["confidence_score"],
            "latency_ms": latency_ms,
            "agent_trace": trace,
            "retrieval_status": retrieval["status"],
            "abstention_reason": result.abstention_reason,
            "generation_mode": result.generation_mode,
            "retrieval_diagnostics": diag,
            "rejected_citations": rejected,
            "answer_citation_report": {
                k: v for k, v in result.citation_report.items() if k != "cleaned_answer"
            },
        }


orchestrator = AgentOrchestrator()
