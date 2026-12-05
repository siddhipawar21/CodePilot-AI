"""
Citation verification.

Rules enforced here (never relaxed to "make a citation fit"):
  1. The cited file must exist in the indexed repository (RepositoryFile rows for that repository).
  2. The cited line range must lie inside the real file (1 <= start <= end <= line_count).
  3. When a retrieved chunk carries its text, that text must equal the original file's lines at the
     cited range. If it does not, the chunk is relocated by exact-text search; if it cannot be
     relocated it is REJECTED. Line numbers are never clamped or invented.
  4. Citations that appear inside a generated answer must correspond to retrieved, verified source
     ranges; anything else is removed and reported.
Canonical display format (used everywhere):
    Source:
    <file_path>
    Lines: <start>–<end>
"""
import re
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from sqlalchemy.orm import Session

from app.core.logging import logger
from app.models.file import RepositoryFile

DEFAULT_SNIPPET_LINES = 80
REMOVED_MARKER = "[unverified citation removed]"

_EXT = r"(?:py|md|ts|tsx|js|jsx|mjs|go|java|c|cc|cpp|h|hpp|json|ya?ml|toml|rst|txt)"
_PATH = rf"[\w./\\-]+\.{_EXT}"
_RANGE = r"(?P<s>\d+)(?:\s*(?:[–—-]|to)\s*L?(?P<e>\d+))?"

SOURCE_BLOCK_RE = re.compile(
    rf"Source:\s*\n?\s*`?(?P<path>[\w./\\-]+\.[A-Za-z0-9]+)`?\s*\n\s*Lines?:\s*{_RANGE}", re.IGNORECASE
)
INLINE_RE = re.compile(
    rf"`?(?P<path>{_PATH})`?\s*[\(\[:,]?\s*\(?\s*(?:lines?|L)\s*:?\s*{_RANGE}\)?", re.IGNORECASE
)
COLON_RE = re.compile(rf"(?P<path>{_PATH}):{_RANGE}", re.IGNORECASE)
BACKTICK_PATH_RE = re.compile(rf"`(?P<path>[\w./\\-]*{_PATH})`", re.IGNORECASE)


def format_citation(file_path: str, start_line: int, end_line: int) -> str:
    return f"Source:\n{file_path}\nLines: {start_line}–{end_line}"


def normalize_path(path: str) -> str:
    cleaned = path.replace("\\", "/").strip()
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return cleaned.strip("/")


def _rstrip_lines(text: str) -> List[str]:
    lines = [ln.rstrip() for ln in text.splitlines()]
    while lines and not lines[-1]:
        lines.pop()
    return lines


def _locate_block(file_lines: List[str], block: List[str]) -> Optional[int]:
    """Return the 1-based start line where `block` occurs verbatim in `file_lines`, or None."""
    if not block:
        return None
    n, m = len(file_lines), len(block)
    first = block[0]
    for i in range(0, n - m + 1):
        if file_lines[i] == first and file_lines[i : i + m] == block:
            return i + 1
    return None


# --------------------------------------------------------------------------------------------------
# Verifying retrieved chunks against the original source
# --------------------------------------------------------------------------------------------------
def verify_chunks(
    db: Session,
    repository_id: int,
    retrieved_chunks: List[Dict[str, Any]],
    max_snippet_lines: int = DEFAULT_SNIPPET_LINES,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Return (verified_citations, rejected) for retrieved chunks. Each rejection records its reason."""
    if not retrieved_chunks:
        return [], []

    paths = list({c.get("file_path", "") for c in retrieved_chunks if c.get("file_path")})
    files = (
        db.query(RepositoryFile)
        .filter(RepositoryFile.repository_id == repository_id, RepositoryFile.file_path.in_(paths))
        .all()
    )
    file_map: Dict[str, RepositoryFile] = {f.file_path: f for f in files}
    line_cache: Dict[str, List[str]] = {}

    verified: List[Dict[str, Any]] = []
    rejected: List[Dict[str, Any]] = []
    seen = set()

    for chunk in retrieved_chunks:
        f_path = chunk.get("file_path", "")
        repo_file = file_map.get(f_path)
        base_reject = {"file_path": f_path, "start_line": chunk.get("start_line"), "end_line": chunk.get("end_line"),
                       "symbol_name": chunk.get("symbol_name", "")}
        if not repo_file:
            rejected.append({**base_reject, "reason": "file_not_in_indexed_repository"})
            continue

        if f_path not in line_cache:
            line_cache[f_path] = [ln.rstrip() for ln in (repo_file.content or "").splitlines()]
        file_lines = line_cache[f_path]
        total = len(file_lines)

        try:
            start, end = int(chunk.get("start_line", 0)), int(chunk.get("end_line", 0))
        except (TypeError, ValueError):
            rejected.append({**base_reject, "reason": "non_numeric_line_range"})
            continue

        chunk_text = chunk.get("content") or ""
        chunk_lines = _rstrip_lines(chunk_text) if chunk_text else []
        relocated = False
        in_bounds = 1 <= start <= end <= total
        content_ok = False

        if in_bounds and chunk_lines:
            actual = file_lines[start - 1 : end]
            while actual and not actual[-1]:
                actual = actual[:-1]
            content_ok = actual == chunk_lines
        elif in_bounds and not chunk_lines:
            content_ok = True  # nothing to compare against; range itself is valid

        if not (in_bounds and content_ok):
            new_start = _locate_block(file_lines, chunk_lines) if chunk_lines else None
            if new_start is None:
                reason = "range_out_of_bounds" if not in_bounds else "content_does_not_match_source"
                rejected.append({**base_reject, "reason": reason})
                continue
            start, end = new_start, new_start + len(chunk_lines) - 1
            relocated = True

        key = (f_path, start, end)
        if key in seen:
            continue
        seen.add(key)

        snippet_lines = file_lines[start - 1 : end]
        extent = None
        for sym in repo_file.symbols or []:
            if sym.get("name") == chunk.get("symbol_name") and int(sym.get("start_line", -1)) == start:
                extent = {"start_line": int(sym["start_line"]), "end_line": int(sym["end_line"])}
                break
        verified.append(
            {
                "chunk_uid": chunk.get("chunk_uid", ""),
                "file_path": f_path,
                "language": repo_file.language,
                "symbol_name": chunk.get("symbol_name", ""),
                "symbol_type": chunk.get("symbol_type", "code"),
                "docstring": chunk.get("docstring", "") or "",
                "symbol_extent": extent,  # full symbol bounds from the parsed symbol table (if the chunk is a partial view)
                "start_line": start,
                "end_line": end,
                "snippet": "\n".join(snippet_lines[:max_snippet_lines]),
                "snippet_truncated": len(snippet_lines) > max_snippet_lines,
                "relevance_score": float(chunk.get("relevance_score", 0.0)),
                "retrieval_sources": chunk.get("retrieval_sources", []),
                "exact_symbol_match": bool(chunk.get("exact_symbol_match", False)),
                "verified": True,
                "verification": {
                    "file_exists": True,
                    "range_within_file": True,
                    "content_matches_source": bool(chunk_lines) or None,
                    "relocated": relocated,
                    "file_line_count": total,
                },
                "formatted_citation": format_citation(f_path, start, end),
            }
        )

    if rejected:
        logger.warning(f"Citation verification rejected {len(rejected)} chunk(s): "
                       + "; ".join(f"{r['file_path']}:{r.get('start_line')}-{r.get('end_line')} ({r['reason']})" for r in rejected[:5]))
    return verified, rejected


def validate_and_format_citations(
    db: Session,
    repository_id: int,
    retrieved_chunks: List[Dict[str, Any]],
    max_snippet_lines: int = DEFAULT_SNIPPET_LINES,
) -> List[Dict[str, Any]]:
    """Backward-compatible wrapper that returns only verified citations."""
    verified, _ = verify_chunks(db, repository_id, retrieved_chunks, max_snippet_lines)
    return verified


def verify_citation_against_source(
    db: Session, repository_id: int, file_path: str, start_line: int, end_line: int
) -> Dict[str, Any]:
    """Independent check of a single (file, range) reference against the stored original file."""
    path = normalize_path(file_path)
    rf = (
        db.query(RepositoryFile)
        .filter(RepositoryFile.repository_id == repository_id, RepositoryFile.file_path == path)
        .first()
    )
    if not rf:
        return {"valid": False, "reason": "file_not_in_indexed_repository"}
    lines = (rf.content or "").splitlines()
    if not (1 <= start_line <= end_line <= len(lines)):
        return {"valid": False, "reason": "range_out_of_bounds", "line_count": len(lines)}
    if not any(ln.strip() for ln in lines[start_line - 1 : end_line]):
        return {"valid": False, "reason": "range_is_blank", "line_count": len(lines)}
    return {"valid": True, "reason": "ok", "line_count": len(lines)}


# --------------------------------------------------------------------------------------------------
# Verifying citations that appear inside a generated answer
# --------------------------------------------------------------------------------------------------
def extract_citation_references(answer: str) -> List[Dict[str, Any]]:
    """Find every file/line reference in an answer, in the three formats the system may emit."""
    matches: List[Tuple[int, int, str, int, int]] = []
    for pattern in (SOURCE_BLOCK_RE, INLINE_RE, COLON_RE):
        for m in pattern.finditer(answer):
            s = int(m.group("s"))
            e = int(m.group("e")) if m.group("e") else s
            matches.append((m.start(), m.end(), normalize_path(m.group("path")), s, e))
    matches.sort(key=lambda t: (t[0], -(t[1] - t[0])))
    refs: List[Dict[str, Any]] = []
    last_end = -1
    for start_pos, end_pos, path, s, e in matches:
        if start_pos < last_end:
            continue  # overlaps a longer match already kept
        last_end = end_pos
        refs.append({"span": (start_pos, end_pos), "file_path": path, "start_line": s, "end_line": max(s, e)})
    return refs


def _merge_ranges(ranges: Iterable[Tuple[int, int]]) -> List[Tuple[int, int]]:
    merged: List[List[int]] = []
    for a, b in sorted(ranges):
        if merged and a <= merged[-1][1] + 1:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    return [(a, b) for a, b in merged]


def verify_answer_citations(
    answer: str,
    verified_citations: List[Dict[str, Any]],
    known_paths: Optional[Set[str]] = None,
) -> Dict[str, Any]:
    """
    Check every citation embedded in `answer` against the retrieved + verified source ranges.
    A reference passes only if its range lies inside the union of verified ranges for that file.
    Returns the cleaned answer (rejected references replaced by a marker) and a full report.
    """
    ranges_by_path: Dict[str, List[Tuple[int, int]]] = {}
    for c in verified_citations:
        ranges_by_path.setdefault(normalize_path(c["file_path"]), []).append((int(c["start_line"]), int(c["end_line"])))
    merged = {p: _merge_ranges(r) for p, r in ranges_by_path.items()}

    refs = extract_citation_references(answer)
    accepted: List[Dict[str, Any]] = []
    rejected: List[Dict[str, Any]] = []
    for ref in refs:
        path, s, e = ref["file_path"], ref["start_line"], ref["end_line"]
        if path not in merged:
            reason = "file_not_in_indexed_repository" if (known_paths is not None and path not in known_paths) \
                else "file_not_in_retrieved_sources"
            rejected.append({**ref, "reason": reason})
        elif not any(a <= s and e <= b for a, b in merged[path]):
            rejected.append({**ref, "reason": "line_range_outside_verified_source"})
        else:
            accepted.append(ref)

    cleaned = answer
    for ref in sorted(rejected, key=lambda r: r["span"][0], reverse=True):
        a, b = ref["span"]
        cleaned = cleaned[:a] + REMOVED_MARKER + cleaned[b:]

    unverified_paths: List[str] = []
    if known_paths is not None:
        for m in BACKTICK_PATH_RE.finditer(cleaned):
            p = normalize_path(m.group("path"))
            if "/" in p and p not in known_paths and p not in unverified_paths:
                unverified_paths.append(p)

    return {
        "cleaned_answer": cleaned,
        "references_found": len(refs),
        "accepted": [{k: v for k, v in r.items() if k != "span"} for r in accepted],
        "rejected": [{k: v for k, v in r.items() if k != "span"} for r in rejected],
        "unverified_paths": unverified_paths,
    }
