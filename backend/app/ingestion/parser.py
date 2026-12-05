import ast
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from app.ingestion.tree_sitter_engine import (
    ExtractedSymbol,
    ParsedFileResult,
    tree_sitter_engine,
)

HAS_TREE_SITTER = True


JS_IMPORT_RE = re.compile(
    r"""(?:import\s+.*?\s+from\s+['"]([^'"]+)['"]|require\(\s*['"]([^'"]+)['"]\s*\))"""
)
JS_SYMBOL_RE = re.compile(
    r"""^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?(?:(function|class|interface|type)\s+([A-Za-z0-9_$]+)|(?:const|let|var)\s+([A-Za-z0-9_$]+)\s*=\s*(?:async\s*)?(?:\([^)]*\)|[A-Za-z0-9_$]+)\s*=>)"""
)
JAVA_GO_CPP_SYMBOL_RE = re.compile(
    r"""^\s*(?:public|private|protected|static|final|func|class|struct|interface|void|int|string|bool|auto|[A-Za-z0-9_<>:*&]+)\s+([A-Za-z0-9_]+)\s*(?:\([^;{]*\))?\s*\{?"""
)
MD_HEADING_RE = re.compile(r"^(#{1,3})\s+(.+)$")


def _find_brace_block_end(lines: List[str], start_idx: int) -> int:
    """Find the closing line index (1-based) of a brace-delimited block."""
    depth = 0
    opened = False
    for idx in range(start_idx, len(lines)):
        line = lines[idx]
        for ch in line:
            if ch == "{":
                depth += 1
                opened = True
            elif ch == "}":
                depth -= 1
                if opened and depth <= 0:
                    return idx + 1
        if not opened and idx > start_idx + 3:
            break
    return min(len(lines), start_idx + 45)


def parse_python_file(file_path: str, content: str) -> ParsedFileResult:
    lines = content.splitlines()
    result = ParsedFileResult(
        file_path=file_path,
        language="Python",
        line_count=len(lines),
        parser_engine="python-ast+tree-sitter" if HAS_TREE_SITTER else "python-ast",
    )
    try:
        tree = ast.parse(content)
    except SyntaxError:
        return parse_generic_code(file_path, "Python", content)

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                result.imports.append(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                result.imports.append(node.module)

    def _start_with_decorators(n: ast.AST) -> int:
        """Definition start line including any decorators (so citations cover `@click.command` etc.)."""
        lines_ = [getattr(n, "lineno", 1)]
        lines_.extend(getattr(d, "lineno", lines_[0]) for d in getattr(n, "decorator_list", []) or [])
        return min(lines_)

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            start = _start_with_decorators(node)
            end = getattr(node, "end_lineno", start)
            doc = ast.get_docstring(node) or ""
            args = [a.arg for a in node.args.args]
            sig = f"def {node.name}({', '.join(args)})"
            result.symbols.append(
                ExtractedSymbol(
                    name=node.name,
                    symbol_type="function",
                    start_line=start,
                    end_line=end,
                    docstring=doc,
                    signature=sig,
                )
            )
        elif isinstance(node, ast.ClassDef):
            start = _start_with_decorators(node)
            end = getattr(node, "end_lineno", start)
            doc = ast.get_docstring(node) or ""
            result.symbols.append(
                ExtractedSymbol(
                    name=node.name,
                    symbol_type="class",
                    start_line=start,
                    end_line=end,
                    docstring=doc,
                    signature=f"class {node.name}",
                )
            )
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    m_start = _start_with_decorators(item)
                    m_end = getattr(item, "end_lineno", m_start)
                    m_doc = ast.get_docstring(item) or ""
                    m_args = [a.arg for a in item.args.args]
                    result.symbols.append(
                        ExtractedSymbol(
                            name=f"{node.name}.{item.name}",
                            symbol_type="method",
                            start_line=m_start,
                            end_line=m_end,
                            docstring=m_doc,
                            parent=node.name,
                            signature=f"def {item.name}({', '.join(m_args)})",
                        )
                    )

    return result


def parse_js_ts_file(file_path: str, language: str, content: str) -> ParsedFileResult:
    lines = content.splitlines()
    result = ParsedFileResult(
        file_path=file_path,
        language=language,
        line_count=len(lines),
        parser_engine="ts-structural+tree-sitter" if HAS_TREE_SITTER else "ts-structural",
    )

    for match in JS_IMPORT_RE.finditer(content):
        imp = match.group(1) or match.group(2)
        if imp:
            result.imports.append(imp)

    for idx, line in enumerate(lines):
        m = JS_SYMBOL_RE.match(line)
        if m:
            kind = m.group(1) or "function"
            name = m.group(2) or m.group(3)
            if not name:
                continue
            end_line = _find_brace_block_end(lines, idx)
            sym_type = "class" if kind in ("class", "interface") else "function"
            result.symbols.append(
                ExtractedSymbol(
                    name=name,
                    symbol_type=sym_type,
                    start_line=idx + 1,
                    end_line=end_line,
                    signature=line.strip()[:120],
                )
            )

    return result


def parse_markdown_file(file_path: str, content: str) -> ParsedFileResult:
    lines = content.splitlines()
    result = ParsedFileResult(
        file_path=file_path,
        language="Markdown",
        line_count=len(lines),
        parser_engine="markdown-section",
    )

    headings = []
    for idx, line in enumerate(lines):
        m = MD_HEADING_RE.match(line)
        if m:
            headings.append((idx + 1, m.group(2).strip()))

    for i, (start_line, title) in enumerate(headings):
        end_line = headings[i + 1][0] - 1 if i + 1 < len(headings) else len(lines)
        result.symbols.append(
            ExtractedSymbol(
                name=title[:120],
                symbol_type="doc_section",
                start_line=start_line,
                end_line=max(start_line, end_line),
                signature=title[:120],
            )
        )

    return result


def parse_generic_code(file_path: str, language: str, content: str) -> ParsedFileResult:
    lines = content.splitlines()
    result = ParsedFileResult(
        file_path=file_path,
        language=language,
        line_count=len(lines),
        parser_engine="structural",
    )

    if language in ("Java", "Go", "C", "C++"):
        for idx, line in enumerate(lines):
            stripped = line.strip()
            if not stripped or stripped.startswith("//") or stripped.startswith("/*"):
                continue
            if stripped.startswith(("import ", "#include ", "package ")):
                result.imports.append(stripped)
                continue
            m = JAVA_GO_CPP_SYMBOL_RE.match(line)
            if m and ("(" in line or "class " in line or "struct " in line or "func " in line):
                name = m.group(1)
                if name in ("if", "for", "while", "switch", "return", "catch"):
                    continue
                end_line = _find_brace_block_end(lines, idx)
                sym_type = "class" if ("class " in line or "struct " in line) else "function"
                result.symbols.append(
                    ExtractedSymbol(
                        name=name,
                        symbol_type=sym_type,
                        start_line=idx + 1,
                        end_line=end_line,
                        signature=stripped[:120],
                    )
                )

    return result


def parse_source_file(file_path: str, language: str, content: str) -> ParsedFileResult:
    """Parse a source file and extract symbols, line ranges, and imports via Tree-sitter."""
    if language == "Markdown":
        return parse_markdown_file(file_path, content)

    # Use Tree-sitter engine for all 10 supported programming languages
    ts_result = tree_sitter_engine.parse_file(file_path, language, content)
    if ts_result.parser_engine.startswith("tree-sitter"):
        return ts_result

    if language == "Python":
        return parse_python_file(file_path, content)
    if language in ("JavaScript", "TypeScript"):
        return parse_js_ts_file(file_path, language, content)
    return parse_generic_code(file_path, language, content)


def serialize_symbols(symbols: List[ExtractedSymbol]) -> List[Dict[str, Any]]:
    return [
        {
            "name": s.name,
            "symbol_type": s.symbol_type,
            "start_line": s.start_line,
            "end_line": s.end_line,
            "docstring": s.docstring,
            "parent": s.parent,
            "signature": s.signature,
            "decorators": getattr(s, "decorators", []),
            "inheritance": getattr(s, "inheritance", []),
            "calls": getattr(s, "calls", []),
            "is_exported": getattr(s, "is_exported", False),
            "api_route": getattr(s, "api_route", None),
        }
        for s in symbols
    ]
