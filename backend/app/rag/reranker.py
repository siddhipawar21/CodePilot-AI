"""
Feature-based reranking of fused retrieval candidates.

Signals (all normalised to 0..1 before weighting):
    semantic  – dense cosine score from Qdrant
    fusion    – reciprocal-rank-fusion score across vector / BM25 / symbol / file-hint lists
    lexical   – how many distinctive query terms occur in symbol name, path, docstring, code
    symbol    – exact identifier match against the chunk's symbol name
Adjustments favour definitions for "where is X defined" questions, documentation for doc questions,
and push test/example code down unless the question is about tests.
"""
from collections import Counter
from typing import Any, Dict, List, Optional

from app.rag.query_analysis import QueryProfile, analyze_query, extract_keywords, stem

WEIGHTS = {"semantic": 0.18, "fusion": 0.27, "lexical": 0.30, "symbol": 0.25}
MAX_PER_FILE = 3


def extract_query_keywords(query: str) -> List[str]:
    """Kept for backward compatibility with earlier callers."""
    return extract_keywords(query)


def _is_test_path(path: str) -> bool:
    low = path.lower().replace("\\", "/")
    name = low.rsplit("/", 1)[-1]
    return "/tests/" in f"/{low}" or name.startswith("test_") or name.endswith("_test.py") or low.startswith("tests/")


def _is_example_path(path: str) -> bool:
    return path.lower().replace("\\", "/").startswith(("examples/", "example/"))


def _lexical_score(keywords: List[str], item: Dict[str, Any]) -> float:
    if not keywords:
        return 0.0
    stems = {stem(k) for k in keywords}
    name = (item.get("symbol_name") or "").lower()
    path = (item.get("file_path") or "").lower()
    doc = (item.get("docstring") or "").lower()
    body = (item.get("content") or "").lower()
    total = 0.0
    for s in stems:
        if s in name:
            total += 1.0
        elif s in path:
            total += 0.8
        elif s in doc:
            total += 0.7
        elif s in body:
            total += 0.45
    return min(1.0, total / len(stems))


def _symbol_score(profile: QueryProfile, item: Dict[str, Any]) -> float:
    """Case-sensitive exact name match scores highest; case-insensitive equality is only a weak signal."""
    name = item.get("symbol_name") or ""
    short = name.rsplit(".", 1)[-1]
    best = 0.0
    for ident in profile.identifiers:
        ident_short = ident.rsplit(".", 1)[-1]
        if name == ident:
            best = max(best, 1.0)
        elif short == ident_short:
            best = max(best, 0.9)
        elif short.lower() == ident_short.lower():
            best = max(best, 0.35)
        elif ident.lower() in name.lower():
            best = max(best, 0.3)
    if item.get("exact_symbol_match"):
        best = max(best, 0.9)
    return best


def _is_stub(item: Dict[str, Any]) -> bool:
    """`@overload` signatures whose body is just `...` — never the interesting implementation."""
    content = (item.get("content") or "").strip()
    if "@overload" in content or "@t.overload" in content:
        return True
    lines = [line.strip() for line in content.splitlines() if line.strip()]
    if not lines:
        return True
    if lines[-1].endswith("...") or lines[-1] == "pass":
        non_headers = [
            l for l in lines
            if not l.startswith(("@", "def ", "class ", '"""', "'''", "#", ":", "->"))
        ]
        if not non_headers or all(l in ("...", "pass") or l.endswith("...") for l in non_headers):
            return True
    return False


def rerank_candidates(
    query: str,
    candidates: List[Dict[str, Any]],
    top_k: int = 6,
    profile: Optional[QueryProfile] = None,
) -> List[Dict[str, Any]]:
    profile = profile or analyze_query(query)
    if not candidates:
        return []

    max_rrf = max((c.get("rrf_score", 0.0) for c in candidates), default=0.0) or 1.0
    scored: List[Dict[str, Any]] = []

    for item in candidates:
        path = (item.get("file_path") or "")
        sym_type = item.get("symbol_type") or ""
        semantic = max(0.0, min(1.0, float(item.get("vector_score", 0.0) or 0.0)))
        fusion = float(item.get("rrf_score", 0.0) or 0.0) / max_rrf
        lexical = _lexical_score(profile.keywords, item)
        symbol = _symbol_score(profile, item)

        score = (
            WEIGHTS["semantic"] * semantic
            + WEIGHTS["fusion"] * fusion
            + WEIGHTS["lexical"] * lexical
            + WEIGHTS["symbol"] * symbol
        )

        # --- adjustments ---
        if profile.wants_definition:
            if sym_type in ("class", "function", "method"):
                score += 0.12
            elif sym_type == "module":
                score -= 0.08
        if profile.kind_hint == "class":
            score += 0.10 if sym_type == "class" else (-0.07 if sym_type in ("function", "method") else 0.0)
        elif profile.kind_hint == "function":
            score += 0.08 if sym_type in ("function", "method") else (-0.07 if sym_type == "class" else 0.0)
        if _is_stub(item):
            score -= 0.22
        elif (profile.wants_definition or profile.wants_execution_flow) and len(item.get("content", "")) > 300:
            score += 0.10
        if profile.file_hints and any(h.lower() in path.lower() for h in profile.file_hints):
            score += 0.10
        if profile.intent == "documentation":
            if path.lower().endswith(".md"):
                score += 0.12
        elif profile.intent == "exact_location" and path.lower().endswith(".md") and symbol == 0.0:
            score -= 0.06
        if not profile.mentions_tests:
            if _is_test_path(path):
                score -= 0.12
            elif _is_example_path(path):
                score -= 0.06
        # Private helpers are rarely what a developer asks about unless named explicitly
        short_name = (item.get("symbol_name") or "").rsplit(".", 1)[-1]
        if short_name.startswith("_") and not short_name.startswith("__") and symbol == 0.0:
            score -= 0.03

        enriched = dict(item)
        enriched["relevance_score"] = round(max(0.0, min(1.0, score)), 4)
        enriched["score_breakdown"] = {
            "semantic": round(semantic, 3),
            "fusion": round(fusion, 3),
            "lexical": round(lexical, 3),
            "symbol": round(symbol, 3),
        }
        scored.append(enriched)

    scored.sort(key=lambda x: x["relevance_score"], reverse=True)

    # Deduplicate and keep file diversity (hinted files may exceed the per-file cap)
    selected: List[Dict[str, Any]] = []
    per_file: Counter = Counter()
    seen_ranges = set()
    for item in scored:
        key = (item.get("file_path"), item.get("start_line"), item.get("end_line"))
        if key in seen_ranges:
            continue
        hinted = bool(profile.file_hints) and any(h.lower() in (item.get("file_path") or "").lower() for h in profile.file_hints)
        cap = MAX_PER_FILE + (3 if hinted else 0) + (3 if getattr(profile, "wants_execution_flow", False) else 0)
        if per_file[item.get("file_path")] >= cap:
            continue
        seen_ranges.add(key)
        per_file[item.get("file_path")] += 1
        selected.append(item)
        if len(selected) >= top_k:
            break
    return selected
