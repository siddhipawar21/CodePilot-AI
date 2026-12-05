"""
Lexical retrieval support: BM25 over code chunks, a repository vocabulary, and a targeted line-level
search over the *original file contents*.

Why this exists: dense vectors alone miss exact identifiers ("where is `echo` defined?"). BM25 and exact
symbol lookup cover identifiers, and the vocabulary/targeted search let the agent tell apart
"the term does not exist in this repository" from "retrieval failed to surface it".
"""
import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple

from sqlalchemy.orm import Session

from app.models.chunk import CodeChunk
from app.models.file import RepositoryFile
from app.rag.embeddings import tokenize_code_text
from app.rag.query_analysis import QueryProfile, stem

BM25_K1 = 1.5
BM25_B = 0.75
WINDOW_RADIUS = 12
MAX_TARGETED_SPAN = 80


def _chunk_to_dict(chunk: CodeChunk) -> Dict[str, Any]:
    return {
        "chunk_uid": chunk.chunk_uid,
        "repository_id": chunk.repository_id,
        "repository_url": chunk.repository_url,
        "branch": chunk.branch,
        "commit_sha": chunk.commit_sha,
        "file_path": chunk.file_path,
        "language": chunk.language,
        "symbol_name": chunk.symbol_name,
        "symbol_type": chunk.symbol_type,
        "start_line": chunk.start_line,
        "end_line": chunk.end_line,
        "content": chunk.content,
        "docstring": chunk.docstring or "",
    }


def _weighted_tokens(chunk: CodeChunk) -> List[str]:
    """Field-weighted token stream: symbol name x4, path x2, docstring x2, content x1."""
    tokens: List[str] = []
    name_tokens = tokenize_code_text(chunk.symbol_name or "")
    path_tokens = tokenize_code_text(chunk.file_path or "")
    doc_tokens = tokenize_code_text(chunk.docstring or "")
    body_tokens = tokenize_code_text(chunk.content or "")
    tokens.extend(name_tokens * 4)
    tokens.extend(path_tokens * 2)
    tokens.extend(doc_tokens * 2)
    tokens.extend(body_tokens)
    return [stem(t) for t in tokens]


@dataclass
class RepoSearchIndex:
    repository_id: int
    signature: Tuple[int, int, int]
    docs: List[Dict[str, Any]] = field(default_factory=list)
    doc_lengths: List[int] = field(default_factory=list)
    postings: Dict[str, List[Tuple[int, int]]] = field(default_factory=dict)
    avg_len: float = 1.0
    vocab: Set[str] = field(default_factory=set)
    symbol_index: Dict[str, List[int]] = field(default_factory=dict)   # lower-cased name -> doc ids
    case_index: Dict[str, List[int]] = field(default_factory=dict)     # exact-case name -> doc ids

    def bm25(self, terms: List[str], limit: int = 30) -> List[Tuple[int, float]]:
        n_docs = max(1, len(self.docs))
        scores: Dict[int, float] = defaultdict(float)
        for term in {stem(t) for t in terms}:
            posting = self.postings.get(term)
            if not posting:
                continue
            df = len(posting)
            idf = math.log(1.0 + (n_docs - df + 0.5) / (df + 0.5))
            for doc_idx, tf in posting:
                dl = self.doc_lengths[doc_idx]
                denom = tf + BM25_K1 * (1.0 - BM25_B + BM25_B * dl / self.avg_len)
                scores[doc_idx] += idf * (tf * (BM25_K1 + 1.0)) / denom
        ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
        return ranked[:limit]

    def vocab_contains(self, term: str) -> bool:
        return term.lower() in self.vocab or stem(term) in self.vocab


class SearchIndexCache:
    """Per-repository search index. Rebuilt automatically when chunk rows change."""

    def __init__(self) -> None:
        self._cache: Dict[int, RepoSearchIndex] = {}

    def invalidate(self, repository_id: Optional[int] = None) -> None:
        if repository_id is None:
            self._cache.clear()
        else:
            self._cache.pop(repository_id, None)

    def _signature(self, db: Session, repository_id: int) -> Tuple[int, int, int]:
        from sqlalchemy import func

        chunk_count, max_chunk_id = db.query(func.count(CodeChunk.id), func.max(CodeChunk.id)).filter(
            CodeChunk.repository_id == repository_id
        ).one()
        file_count = db.query(func.count(RepositoryFile.id)).filter(RepositoryFile.repository_id == repository_id).scalar()
        return (int(chunk_count or 0), int(max_chunk_id or 0), int(file_count or 0))

    def get(self, db: Session, repository_id: int) -> RepoSearchIndex:
        signature = self._signature(db, repository_id)
        cached = self._cache.get(repository_id)
        if cached and cached.signature == signature:
            return cached

        index = RepoSearchIndex(repository_id=repository_id, signature=signature)
        chunks = db.query(CodeChunk).filter(CodeChunk.repository_id == repository_id).all()
        postings: Dict[str, List[Tuple[int, int]]] = defaultdict(list)
        for doc_idx, chunk in enumerate(chunks):
            index.docs.append(_chunk_to_dict(chunk))
            tokens = _weighted_tokens(chunk)
            index.doc_lengths.append(max(1, len(tokens)))
            for term, tf in Counter(tokens).items():
                postings[term].append((doc_idx, tf))
            sym_raw = chunk.symbol_name or ""
            sym = sym_raw.lower()
            if sym and chunk.symbol_type != "module":
                index.symbol_index.setdefault(sym, []).append(doc_idx)
                index.case_index.setdefault(sym_raw, []).append(doc_idx)
                if "." in sym:
                    index.symbol_index.setdefault(sym.rsplit(".", 1)[-1], []).append(doc_idx)
                    index.case_index.setdefault(sym_raw.rsplit(".", 1)[-1], []).append(doc_idx)
        index.postings = dict(postings)
        index.avg_len = (sum(index.doc_lengths) / len(index.doc_lengths)) if index.doc_lengths else 1.0

        # Vocabulary comes from the *whole files* (not just chunks) so absence claims are reliable.
        vocab: Set[str] = set()
        for (content, path) in db.query(RepositoryFile.content, RepositoryFile.file_path).filter(
            RepositoryFile.repository_id == repository_id
        ):
            for tok in tokenize_code_text(content or ""):
                vocab.add(tok)
                vocab.add(stem(tok))
            for tok in tokenize_code_text(path or ""):
                vocab.add(tok)
                vocab.add(stem(tok))
        index.vocab = vocab
        self._cache[repository_id] = index
        return index


search_index_cache = SearchIndexCache()


# --------------------------------------------------------------------------------------------------
# Targeted search over original file contents (the "look harder before giving up" step)
# --------------------------------------------------------------------------------------------------
def _enclosing_symbol(symbols: List[Dict[str, Any]], line_no: int) -> Optional[Dict[str, Any]]:
    best: Optional[Dict[str, Any]] = None
    for sym in symbols or []:
        start, end = int(sym.get("start_line", 0)), int(sym.get("end_line", 0))
        if start <= line_no <= end and (end - start) <= 400:
            if best is None or (end - start) < (int(best["end_line"]) - int(best["start_line"])):
                best = sym
    return best


def targeted_search(
    db: Session,
    repository_id: int,
    profile: QueryProfile,
    file_filter: Optional[str] = None,
    limit: int = 8,
) -> List[Dict[str, Any]]:
    """
    Scan every indexed file for definition lines of the requested identifiers and for the distinctive
    query keywords. Returns chunk-shaped candidates anchored to real line ranges (symbol bounds when
    the hit sits inside a known symbol, otherwise a small window).
    """
    idents = [i for i in profile.identifiers]
    ident_defs: List[re.Pattern] = []
    for ident in idents:
        base = re.escape(ident.split(".")[-1])
        ident_defs.append(
            re.compile(rf"^\s*(?:async\s+def|def|class|function|const|let|var|type|interface|func)\s+{base}\b|^\s*{base}\s*=")
        )
    keyword_res = [(kw, re.compile(rf"\b{re.escape(kw)}", re.IGNORECASE)) for kw in profile.keywords[:8]]
    if not ident_defs and not keyword_res:
        return []

    files = db.query(RepositoryFile).filter(RepositoryFile.repository_id == repository_id).all()
    candidates: List[Tuple[float, Dict[str, Any]]] = []

    for rf in files:
        if file_filter and file_filter.lower() not in rf.file_path.lower():
            continue
        lines = (rf.content or "").splitlines()
        if not lines:
            continue
        per_file_hits: List[Tuple[float, int]] = []
        for idx, line in enumerate(lines, start=1):
            score = 0.0
            for pat in ident_defs:
                if pat.search(line):
                    score += 5.0
            if keyword_res:
                matched = sum(1 for _, pat in keyword_res if pat.search(line))
                score += matched * 0.6
            if score > 0:
                per_file_hits.append((score, idx))
        if not per_file_hits:
            continue
        per_file_hits.sort(reverse=True)
        used_ranges: List[Tuple[int, int]] = []
        for score, line_no in per_file_hits[:3]:
            sym = _enclosing_symbol(rf.symbols or [], line_no)
            if sym:
                start, end = int(sym["start_line"]), min(int(sym["end_line"]), int(sym["start_line"]) + MAX_TARGETED_SPAN)
                name, sym_type = sym.get("name", rf.file_path), sym.get("symbol_type", "function")
            else:
                start, end = max(1, line_no - WINDOW_RADIUS), min(len(lines), line_no + WINDOW_RADIUS)
                name, sym_type = f"{rf.file_path.rsplit('/', 1)[-1]}:L{start}-L{end}", "module"
            if any(not (end < a or start > b) for a, b in used_ranges):
                continue
            used_ranges.append((start, end))
            # Window-level keyword density as the tie-breaker
            window_text = "\n".join(lines[start - 1 : end])
            density = sum(len(pat.findall(window_text)) for _, pat in keyword_res)
            candidates.append(
                (
                    score + min(density, 10) * 0.1,
                    {
                        "chunk_uid": f"targeted_{rf.id}_{start}_{end}",
                        "repository_id": repository_id,
                        "file_path": rf.file_path,
                        "language": rf.language,
                        "symbol_name": name,
                        "symbol_type": sym_type,
                        "start_line": start,
                        "end_line": end,
                        "content": "\n".join(lines[start - 1 : end]),
                        "docstring": (sym or {}).get("docstring", "") if sym else "",
                        "retrieval_sources": ["targeted_search"],
                        "targeted_score": score,
                    },
                )
            )
    candidates.sort(key=lambda x: x[0], reverse=True)
    out = [c for _, c in candidates[:limit]]
    max_score = max((c["targeted_score"] for c in out), default=1.0) or 1.0
    for c in out:
        c["vector_score"] = round(min(0.9, c["targeted_score"] / (max_score + 5.0) + 0.15), 4)
    return out
