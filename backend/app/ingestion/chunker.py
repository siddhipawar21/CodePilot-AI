import hashlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Tuple

from app.ingestion.parser import ParsedFileResult

MAX_GAP_WINDOW_LINES = 80
MIN_GAP_NONEMPTY_LINES = 3
LARGE_CLASS_LINES = 100
CLASS_HEADER_LINES = 35


@dataclass
class CodeChunkPayload:
    chunk_uid: str
    repository_id: int
    repository_url: str
    branch: str
    commit_sha: str
    file_path: str
    language: str
    symbol_name: str
    symbol_type: str
    start_line: int
    end_line: int
    content: str
    docstring: str
    content_hash: str
    metadata: Dict[str, Any] = field(default_factory=dict)


def _compute_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", errors="ignore")).hexdigest()


def _uncovered_runs(total_lines: int, extents: List[Tuple[int, int]]) -> List[Tuple[int, int]]:
    """Contiguous 1-based line runs not inside any symbol's full extent."""
    covered = [False] * (total_lines + 2)
    for start, end in extents:
        for ln in range(max(1, start), min(total_lines, end) + 1):
            covered[ln] = True
    runs: List[Tuple[int, int]] = []
    ln = 1
    while ln <= total_lines:
        if covered[ln]:
            ln += 1
            continue
        run_start = ln
        while ln <= total_lines and not covered[ln]:
            ln += 1
        runs.append((run_start, ln - 1))
    return runs


def _trim_blank(lines: List[str], start: int, end: int) -> Tuple[int, int]:
    while start <= end and not lines[start - 1].strip():
        start += 1
    while end >= start and not lines[end - 1].strip():
        end -= 1
    return start, end


def chunk_parsed_file(
    repository_id: int,
    repository_url: str,
    branch: str,
    commit_sha: str,
    file_path: str,
    language: str,
    content: str,
    parsed: ParsedFileResult,
    max_window_lines: int = MAX_GAP_WINDOW_LINES,
    overlap_lines: int = 0,
) -> List[CodeChunkPayload]:
    """
    Code-aware chunking with exact 1-based line ranges.

    1. One chunk per extracted symbol (function / class / method / documentation section).
       Very large classes get a header chunk (class line + docstring + first attributes); their methods
       are chunked individually.
    2. Every remaining stretch of the file that is not inside a symbol (module docstring, imports,
       constants, config tables, preamble text) becomes a `module` chunk, so questions about
       imports, configuration or module-level behaviour have source to retrieve.
    """
    lines = content.splitlines()
    if not lines:
        return []
    stem = Path(file_path).stem
    chunks: List[CodeChunkPayload] = []

    def add_chunk(name: str, sym_type: str, start: int, end: int, docstring: str, meta: Dict[str, Any]) -> None:
        snippet = "\n".join(lines[start - 1 : end])
        if not snippet.strip():
            return
        c_hash = _compute_hash(f"{repository_id}:{file_path}:{name}:{start}:{end}:{snippet}")
        chunks.append(
            CodeChunkPayload(
                chunk_uid=f"repo{repository_id}_{c_hash[:20]}",
                repository_id=repository_id,
                repository_url=repository_url,
                branch=branch,
                commit_sha=commit_sha,
                file_path=file_path,
                language=language,
                symbol_name=name,
                symbol_type=sym_type,
                start_line=start,
                end_line=end,
                content=snippet,
                docstring=docstring,
                content_hash=c_hash,
                metadata=meta,
            )
        )

    extents: List[Tuple[int, int]] = []
    for sym in parsed.symbols:
        start = max(1, sym.start_line)
        end = min(len(lines), max(start, sym.end_line))
        extents.append((start, end))
        chunk_end = end
        if sym.symbol_type == "class" and (end - start) > LARGE_CLASS_LINES:
            chunk_end = min(end, start + CLASS_HEADER_LINES)
        add_chunk(
            sym.name,
            sym.symbol_type,
            start,
            chunk_end,
            sym.docstring,
            {
                "signature": sym.signature,
                "parent": sym.parent,
                "imports": parsed.imports[:15],
                "decorators": getattr(sym, "decorators", []),
                "inheritance": getattr(sym, "inheritance", []),
                "is_exported": getattr(sym, "is_exported", False),
                "api_route": getattr(sym, "api_route", None),
            },
        )

    for run_start, run_end in _uncovered_runs(len(lines), extents):
        a, b = _trim_blank(lines, run_start, run_end)
        if b < a:
            continue
        nonempty = sum(1 for ln in lines[a - 1 : b] if ln.strip())
        if nonempty < MIN_GAP_NONEMPTY_LINES and parsed.symbols:
            continue
        pos = a
        while pos <= b:
            window_end = min(b, pos + max_window_lines - 1)
            label = f"{stem} (module header)" if pos == 1 else f"{stem}:L{pos}-L{window_end}"
            if pos == 1 and not parsed.symbols:
                label = f"{stem} (module)"
            add_chunk(label, "module", pos, window_end, "", {"imports": parsed.imports[:15]})
            if window_end >= b:
                break
            pos = window_end + 1 - max(0, overlap_lines)

    chunks.sort(key=lambda c: (c.start_line, c.end_line))
    return chunks
