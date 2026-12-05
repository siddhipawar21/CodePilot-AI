"""
Hybrid, repository-scoped retrieval.

Pipeline
    query analysis -> [dense vectors (Qdrant)] + [BM25 keyword] + [exact symbol / file-hint lookup]
    -> reciprocal-rank fusion -> feature reranking -> evidence assessment
    -> (if evidence is weak) targeted search over original files -> final status

The retriever never answers; it only returns candidates plus an honest assessment:
    sufficient                  evidence found by normal hybrid retrieval
    sufficient_after_targeted   evidence only found by the targeted fallback search
    insufficient_retrieval      the question's terms exist in the repository but no coherent source was found
    not_found_in_repository     the question's distinctive terms do not occur anywhere in the repository
"""
from collections import defaultdict
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.core.logging import logger
from app.models.file import RepositoryFile
from app.rag.embeddings import embedding_service
from app.rag.lexical import RepoSearchIndex, search_index_cache, targeted_search
from app.rag.query_analysis import QueryProfile, analyze_query, stem
from app.rag.reranker import rerank_candidates
from app.rag.vector_store import vector_store

RRF_K = 60
SOURCE_WEIGHTS = {"vector": 1.0, "bm25": 1.2, "symbol": 2.5, "file_hint": 1.0, "overview": 0.8, "targeted_search": 1.5}
EVIDENCE_OK = 0.5      # share of distinctive query terms that must appear in the retrieved text
EVIDENCE_WEAK = 0.34   # minimum share accepted when the targeted fallback search found the material
VOCAB_MISSING = 0.55   # below this share of query terms present in the repo => information is missing


def _passes_filters(item: Dict[str, Any], file_filter: Optional[str], language: Optional[str], symbol_type: Optional[str]) -> bool:
    if file_filter and file_filter.lower() not in (item.get("file_path") or "").lower():
        return False
    if language and (item.get("language") or "").lower() != language.lower():
        return False
    if symbol_type and item.get("symbol_type") != symbol_type:
        return False
    return True


def _term_hits(terms: List[str], text: str) -> int:
    lowered = text.lower()
    return sum(1 for s in {stem(t) for t in terms} if s and s in lowered)


class HybridCodeRetriever:
    def retrieve(
        self,
        db: Session,
        repository_id: int,
        query: str,
        top_k: int = 6,
        file_path_filter: Optional[str] = None,
        language_filter: Optional[str] = None,
        symbol_type_filter: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Backward-compatible entry point: returns only the reranked chunks."""
        return self.retrieve_with_diagnostics(
            db, repository_id, query, top_k, file_path_filter, language_filter, symbol_type_filter
        )["chunks"]

    # ------------------------------------------------------------------------------------------
    def retrieve_with_diagnostics(
        self,
        db: Session,
        repository_id: int,
        query: str,
        top_k: int = 6,
        file_path_filter: Optional[str] = None,
        language_filter: Optional[str] = None,
        symbol_type_filter: Optional[str] = None,
    ) -> Dict[str, Any]:
        profile = analyze_query(query)
        index = search_index_cache.get(db, repository_id)
        pool_size = max(30, top_k * 5)
        filt = (file_path_filter, language_filter, symbol_type_filter)

        ranked_lists: Dict[str, List[Dict[str, Any]]] = {}

        # 1) Dense semantic search (scoped to this repository inside Qdrant)
        query_vector = embedding_service.embed_query(query)
        vector_hits = vector_store.search(repository_id=repository_id, query_vector=query_vector, limit=pool_size)
        ranked_lists["vector"] = [h for h in vector_hits if _passes_filters(h, *filt)]

        # 2) BM25 keyword search over symbol names, paths, docstrings and code
        bm25_terms = list(profile.keywords) + [i.split(".")[-1].lower() for i in profile.identifiers]
        bm25_hits: List[Dict[str, Any]] = []
        for doc_idx, score in index.bm25(bm25_terms, limit=pool_size):
            doc = dict(index.docs[doc_idx])
            doc["bm25_score"] = round(score, 4)
            if _passes_filters(doc, *filt):
                bm25_hits.append(doc)
        ranked_lists["bm25"] = bm25_hits

        # 3) Exact symbol lookup for identifiers named in the question
        ranked_lists["symbol"] = [h for h in self._symbol_lookup(index, profile) if _passes_filters(h, *filt)]

        # 4) File-hint lookup (question names a file or module)
        ranked_lists["file_hint"] = [h for h in self._file_hint_lookup(index, profile) if _passes_filters(h, *filt)]

        # 5) Broad questions additionally get repository overview material (README / entrypoints)
        if profile.is_broad or profile.intent in ("architecture", "documentation"):
            ranked_lists["overview"] = [h for h in self._overview_chunks(db, repository_id, index) if _passes_filters(h, *filt)]

        fused = self._fuse(ranked_lists)
        reranked = rerank_candidates(query=query, candidates=fused, top_k=top_k, profile=profile)
        assessment = self._assess(reranked, profile, index)

        # Targeted search: before declaring information unavailable, scan the original files directly.
        fallback_used = False
        if assessment["level"] == "weak":
            fallback_used = True
            extra = targeted_search(db, repository_id, profile, file_filter=file_path_filter, limit=8)
            ranked_lists["targeted_search"] = [h for h in extra if _passes_filters(h, *filt)]
            fused = self._fuse(ranked_lists)
            reranked = rerank_candidates(query=query, candidates=fused, top_k=top_k, profile=profile)
            assessment = self._assess(reranked, profile, index)

        status = self._final_status(assessment, profile, fallback_used, bool(reranked))

        # Targeted symbol expansion & multi-hop code retrieval for execution flows
        flow_analysis = None
        expanded_hops: List[str] = []
        if (getattr(profile, "wants_execution_flow", False) or getattr(profile, "wants_definition", False)) and reranked:
            from app.rag.flow_analysis import (
                extract_function_flow,
                extract_python_function_flow,
                is_overload_or_stub,
                multi_hop_symbol_expansion,
            )

            primary_chunk = next(
                (c for c in reranked if c.get("symbol_type") in ("method", "function") and not is_overload_or_stub(c.get("content", ""))),
                None,
            )
            if primary_chunk:
                chunk_lang = primary_chunk.get("language") or "Python"
                parent_cls = primary_chunk.get("symbol_name", "").split(".")[0] if "." in primary_chunk.get("symbol_name", "") else None
                flow_obj = extract_function_flow(
                    content=primary_chunk.get("content", ""),
                    file_path=primary_chunk.get("file_path", ""),
                    base_line=primary_chunk.get("start_line", 1),
                    parent_class=parent_cls,
                    language=chunk_lang,
                )
                if flow_obj:
                    flow_analysis = flow_obj
                    hops = multi_hop_symbol_expansion(
                        db=db,
                        repository_id=repository_id,
                        flow=flow_obj,
                        index_cache=search_index_cache,
                        max_hops=6,
                    )
                    seen_keys = {(c.get("file_path"), c.get("start_line"), c.get("end_line")) for c in reranked}
                    for h_chunk in hops:
                        sym_n = h_chunk.get("symbol_name", "")
                        if sym_n and sym_n not in expanded_hops:
                            expanded_hops.append(sym_n)
                        key = (h_chunk.get("file_path"), h_chunk.get("start_line"), h_chunk.get("end_line"))
                        if key not in seen_keys:
                            seen_keys.add(key)
                            reranked.append(h_chunk)

        diagnostics = {
            "status": status,
            "fallback_search_used": fallback_used,
            "intent": profile.intent,
            "identifiers": profile.identifiers,
            "file_hints": profile.file_hints,
            "keywords": profile.keywords,
            "evidence_score": assessment["evidence_score"],
            "vocabulary_coverage": assessment["vocab_coverage"],
            "exact_symbol_match": assessment["exact_symbol_match"],
            "missing_terms": assessment["missing_terms"],
            "missing_identifiers": assessment["missing_identifiers"],
            "candidate_counts": {name: len(items) for name, items in ranked_lists.items()},
            "wants_definition": profile.wants_definition,
            "wants_execution_flow": getattr(profile, "wants_execution_flow", False),
            "flow_analysis": flow_analysis,
            "expanded_hops": expanded_hops,
        }
        logger.info(
            f"Retrieval repo={repository_id} status={status} intent={profile.intent} "
            f"evidence={assessment['evidence_score']:.2f} fallback={fallback_used} chunks={len(reranked)}"
        )
        return {"chunks": reranked, "status": status, "diagnostics": diagnostics, "profile": profile}

    # ------------------------------------------------------------------------------------------
    def _symbol_lookup(self, index: RepoSearchIndex, profile: QueryProfile) -> List[Dict[str, Any]]:
        """
        Exact symbol lookup. Matching is case-SENSITIVE first (`Command` is the class, `command` the
        decorator). Only if an identifier has no exact-case match do we fall back to case-insensitive
        matches, so a mistyped capital still finds the symbol.
        """
        hits: List[Dict[str, Any]] = []
        seen = set()
        for ident in profile.identifiers:
            full, short = ident, ident.split(".")[-1]
            exact_ids = list(index.case_index.get(full, [])) + (list(index.case_index.get(short, [])) if short != full else [])
            ids = exact_ids
            if not ids:
                ids = list(index.symbol_index.get(full.lower(), [])) + list(index.symbol_index.get(short.lower(), []))
            for doc_idx in ids:
                if doc_idx in seen:
                    continue
                seen.add(doc_idx)
                doc = dict(index.docs[doc_idx])
                doc["exact_symbol_match"] = True
                hits.append(doc)

        def kind_rank(d: Dict[str, Any]) -> int:
            t = d.get("symbol_type")
            if profile.kind_hint == "class":
                return {"class": 0, "function": 2, "method": 3}.get(t, 5)
            if profile.kind_hint == "function":
                return {"function": 0, "method": 1, "class": 3}.get(t, 5)
            return {"class": 0, "function": 1, "method": 2}.get(t, 5)

        def is_stub(d: Dict[str, Any]) -> int:
            from app.rag.flow_analysis import is_overload_or_stub
            return 1 if is_overload_or_stub(d.get("content") or "") else 0

        hits.sort(key=lambda d: (kind_rank(d), is_stub(d), -len(d.get("content") or ""), (d.get("symbol_name") or "").count(".")))
        return hits

    def _file_hint_lookup(self, index: RepoSearchIndex, profile: QueryProfile) -> List[Dict[str, Any]]:
        if not profile.file_hints:
            return []
        hints = [h.lower() for h in profile.file_hints]
        hits = [dict(d) for d in index.docs if any(h in (d.get("file_path") or "").lower() for h in hints)]
        order = {"class": 0, "function": 1, "method": 2, "doc_section": 3}
        hits.sort(key=lambda d: (order.get(d.get("symbol_type"), 5), d.get("start_line", 0)))
        return hits[:30]

    def _overview_chunks(self, db: Session, repository_id: int, index: RepoSearchIndex) -> List[Dict[str, Any]]:
        rows = (
            db.query(RepositoryFile.file_path)
            .filter(RepositoryFile.repository_id == repository_id)
            .filter((RepositoryFile.is_important == True) | (RepositoryFile.file_path.ilike("readme%")))  # noqa: E712
            .limit(12)
            .all()
        )
        paths = {p for (p,) in rows}
        picked: List[Dict[str, Any]] = []
        per_file: Dict[str, int] = defaultdict(int)
        for doc in index.docs:
            if doc["file_path"] in paths and per_file[doc["file_path"]] < 3:
                per_file[doc["file_path"]] += 1
                picked.append(dict(doc))
        return picked[:20]

    # ------------------------------------------------------------------------------------------
    def _fuse(self, ranked_lists: Dict[str, List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
        """Reciprocal-rank fusion keyed by (file, start, end) so one code region merges across sources."""
        merged: Dict[Tuple[str, int, int], Dict[str, Any]] = {}
        rrf: Dict[Tuple[str, int, int], float] = defaultdict(float)
        sources: Dict[Tuple[str, int, int], List[str]] = defaultdict(list)
        for name, items in ranked_lists.items():
            weight = SOURCE_WEIGHTS.get(name, 1.0)
            for rank, item in enumerate(items, start=1):
                key = (item.get("file_path", ""), int(item.get("start_line", 0)), int(item.get("end_line", 0)))
                rrf[key] += weight / (RRF_K + rank)
                if name not in sources[key]:
                    sources[key].append(name)
                if key not in merged:
                    merged[key] = dict(item)
                else:
                    base = merged[key]
                    for field_name in ("bm25_score", "exact_symbol_match", "targeted_score"):
                        if field_name in item and field_name not in base:
                            base[field_name] = item[field_name]
                    if "vector_score" in item and item["vector_score"] > base.get("vector_score", 0):
                        base["vector_score"] = item["vector_score"]
        fused: List[Dict[str, Any]] = []
        for key, item in merged.items():
            item["rrf_score"] = rrf[key]
            item["retrieval_sources"] = sources[key]
            fused.append(item)
        fused.sort(key=lambda x: x["rrf_score"], reverse=True)
        return fused

    def _assess(self, chunks: List[Dict[str, Any]], profile: QueryProfile, index: RepoSearchIndex) -> Dict[str, Any]:
        distinctive = list(profile.keywords)
        ident_tokens = [i.split(".")[-1] for i in profile.identifiers]
        exact = any(c.get("exact_symbol_match") for c in chunks[:5])

        texts = " ".join(
            f"{c.get('file_path','')} {c.get('symbol_name','')} {c.get('docstring','')} {c.get('content','')}" for c in chunks
        )
        stems = {stem(t) for t in distinctive}
        evidence = (_term_hits(distinctive, texts) / len(stems)) if stems else (1.0 if chunks else 0.0)

        # Single-chunk coherence: highest share of query terms contained within a single candidate chunk
        best_chunk_cov = 0.0
        for c in chunks[:4]:
            c_text = f"{c.get('file_path','')} {c.get('symbol_name','')} {c.get('docstring','')} {c.get('content','')}"
            c_hits = _term_hits(distinctive, c_text)
            c_cov = (c_hits / len(stems)) if stems else 1.0
            if c_cov > best_chunk_cov:
                best_chunk_cov = c_cov

        missing_terms = [t for t in distinctive if not index.vocab_contains(t)]
        missing_identifiers = [i for i in ident_tokens if not index.vocab_contains(i.lower())]
        for ident in missing_identifiers:
            if ident.lower() not in missing_terms:
                missing_terms.append(ident.lower())
        total_terms = len(set(distinctive) | {t.lower() for t in ident_tokens}) or 1
        vocab_coverage = 1.0 - (len(set(missing_terms)) / total_terms)

        if missing_terms and not exact:
            level = "missing_info"
        elif exact:
            level = "ok"
        elif profile.is_broad and vocab_coverage >= VOCAB_MISSING:
            level = "ok"
        elif chunks and best_chunk_cov >= 0.50 and evidence >= EVIDENCE_OK:
            level = "ok"
        else:
            level = "weak"

        return {
            "level": level,
            "evidence_score": round(evidence, 3),
            "best_chunk_coverage": round(best_chunk_cov, 3),
            "vocab_coverage": round(vocab_coverage, 3),
            "exact_symbol_match": exact,
            "missing_terms": missing_terms,
            "missing_identifiers": missing_identifiers,
        }

    def _final_status(self, assessment: Dict[str, Any], profile: QueryProfile, fallback_used: bool, has_chunks: bool) -> str:
        # An explicitly named class/function that exists nowhere in the repository is missing information.
        if (
            profile.wants_definition
            and profile.identifiers
            and len(assessment["missing_identifiers"]) == len(profile.identifiers)
            and not assessment["exact_symbol_match"]
        ):
            return "not_found_in_repository"
        if assessment["level"] == "missing_info" or (assessment["missing_terms"] and not assessment["exact_symbol_match"]):
            return "not_found_in_repository"
        if assessment["level"] == "ok" and has_chunks:
            return "sufficient"
        if fallback_used and has_chunks and (assessment["exact_symbol_match"] or assessment["evidence_score"] >= EVIDENCE_WEAK):
            return "sufficient_after_targeted"
        if assessment["vocab_coverage"] < VOCAB_MISSING:
            return "not_found_in_repository"
        return "insufficient_retrieval"


retriever = HybridCodeRetriever()
