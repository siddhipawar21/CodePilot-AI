"""
CodePilot AI — Multi-Language Tree-Sitter Code Intelligence Engine

Supports deep AST parsing and symbol extraction for 10 languages:
- Python
- JavaScript
- TypeScript / TSX
- Java
- C
- C++
- Go
- PHP
- Ruby
- Rust

Extracts:
- Classes, Functions, Methods, Interfaces, Structs, Enums, Traits, Impls
- Imports, Exports, Dependencies
- Inheritance (superclasses, implemented interfaces)
- Decorators and Annotations
- Function calls (direct, indirect, self, object)
- API route declarations
- Language-specific symbol tables and cross-file symbol resolution
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

import tree_sitter
from tree_sitter import Language, Node, Parser

# Import language grammar bindings
import tree_sitter_c
import tree_sitter_cpp
import tree_sitter_go
import tree_sitter_java
import tree_sitter_javascript
import tree_sitter_php
import tree_sitter_python
import tree_sitter_ruby
import tree_sitter_rust
import tree_sitter_typescript


@dataclass
class ExtractedSymbol:
    name: str
    symbol_type: str  # function, class, method, interface, struct, enum, trait, impl, module, doc_section
    start_line: int
    end_line: int
    docstring: str = ""
    parent: Optional[str] = None
    signature: str = ""
    decorators: List[str] = field(default_factory=list)
    inheritance: List[str] = field(default_factory=list)
    calls: List[Dict[str, Any]] = field(default_factory=list)
    is_exported: bool = False
    api_route: Optional[Dict[str, str]] = None


@dataclass
class ParsedFileResult:
    file_path: str
    language: str
    line_count: int
    symbols: List[ExtractedSymbol] = field(default_factory=list)
    imports: List[str] = field(default_factory=list)
    exports: List[str] = field(default_factory=list)
    dependencies: List[str] = field(default_factory=list)
    api_routes: List[Dict[str, Any]] = field(default_factory=list)
    symbol_table: Dict[str, Any] = field(default_factory=dict)
    parser_engine: str = "tree-sitter"


# Common API Route Decorator / Call regex patterns
HTTP_METHODS = ("get", "post", "put", "delete", "patch", "options", "head")
ROUTE_PATH_RE = re.compile(r"""['"]([/A-Za-z0-9_{}:.*-]+)['"]""")


class TreeSitterEngine:
    """Multi-language AST Parser and Code Intelligence Engine powered by Tree-sitter."""

    def __init__(self):
        self._languages: Dict[str, Language] = {
            "python": Language(tree_sitter_python.language()),
            "javascript": Language(tree_sitter_javascript.language()),
            "typescript": Language(tree_sitter_typescript.language_typescript()),
            "tsx": Language(tree_sitter_typescript.language_tsx()),
            "java": Language(tree_sitter_java.language()),
            "c": Language(tree_sitter_c.language()),
            "cpp": Language(tree_sitter_cpp.language()),
            "go": Language(tree_sitter_go.language()),
            "ruby": Language(tree_sitter_ruby.language()),
            "rust": Language(tree_sitter_rust.language()),
            "php": Language(tree_sitter_php.language_php()),
        }

    def get_language_key(self, language: str, file_path: str = "") -> Optional[str]:
        lang_lower = (language or "").lower()
        ext = Path(file_path).suffix.lower() if file_path else ""

        if lang_lower in ("python", "py"):
            return "python"
        if lang_lower in ("typescript", "ts"):
            return "tsx" if ext in (".tsx", ".jsx") else "typescript"
        if lang_lower in ("javascript", "js"):
            return "tsx" if ext in (".jsx", ".tsx") else "javascript"
        if lang_lower in ("java",):
            return "java"
        if lang_lower in ("c",):
            return "c"
        if lang_lower in ("c++", "cpp", "cxx"):
            return "cpp"
        if lang_lower in ("go", "golang"):
            return "go"
        if lang_lower in ("ruby", "rb"):
            return "ruby"
        if lang_lower in ("rust", "rs"):
            return "rust"
        if lang_lower in ("php",):
            return "php"
        return None

    def parse_file(self, file_path: str, language: str, content: str) -> ParsedFileResult:
        lines = content.splitlines()
        lang_key = self.get_language_key(language, file_path)
        if not lang_key or lang_key not in self._languages:
            # Fall back to structural/generic line count
            return ParsedFileResult(
                file_path=file_path,
                language=language,
                line_count=len(lines),
                parser_engine="generic-fallback",
            )

        lang_obj = self._languages[lang_key]
        parser = Parser(lang_obj)
        content_bytes = content.encode("utf-8", errors="replace")
        tree = parser.parse(content_bytes)

        result = ParsedFileResult(
            file_path=file_path,
            language=language,
            line_count=len(lines),
            parser_engine=f"tree-sitter-{lang_key}",
        )

        extractor = _LanguageExtractor(
            lang_key=lang_key,
            source_bytes=content_bytes,
            lines=lines,
            file_path=file_path,
        )
        extractor.extract_file(tree.root_node, result)

        # Build language-specific symbol table
        for sym in result.symbols:
            result.symbol_table[sym.name] = {
                "name": sym.name,
                "symbol_type": sym.symbol_type,
                "start_line": sym.start_line,
                "end_line": sym.end_line,
                "parent": sym.parent,
                "signature": sym.signature,
                "decorators": sym.decorators,
                "inheritance": sym.inheritance,
                "is_exported": sym.is_exported,
                "api_route": sym.api_route,
                "calls_count": len(sym.calls),
            }

        return result


class _LanguageExtractor:
    """Helper traversing Tree-sitter AST nodes to extract symbols, calls, and relationships."""

    def __init__(self, lang_key: str, source_bytes: bytes, lines: List[str], file_path: str):
        self.lang_key = lang_key
        self.source_bytes = source_bytes
        self.lines = lines
        self.file_path = file_path

    def text(self, node: Node) -> str:
        return self.source_bytes[node.start_byte : node.end_byte].decode("utf-8", errors="replace")

    def line_span(self, node: Node) -> Tuple[int, int]:
        s = node.start_point.row + 1
        e = node.end_point.row + 1
        return s, max(s, e)

    def extract_docstring_or_comment(self, node: Node) -> str:
        # Check previous sibling for comments or first statement for docstring
        comments: List[str] = []
        prev = node.prev_named_sibling
        while prev and prev.type in ("comment", "line_comment", "block_comment"):
            c_text = self.text(prev).strip()
            comments.insert(0, c_text)
            prev = prev.prev_named_sibling

        if comments:
            return "\n".join(comments)

        # In Python or JS, check for string literal at start of body
        body = node.child_by_field_name("body")
        if body and body.children:
            first_stmt = next((c for c in body.children if c.is_named), None)
            if first_stmt:
                if first_stmt.type in ("expression_statement", "string"):
                    txt = self.text(first_stmt).strip().strip("'\"`")
                    if len(txt) > 2:
                        return txt[:300]
        return ""

    def extract_file(self, root: Node, result: ParsedFileResult) -> None:
        if self.lang_key == "python":
            self._extract_python(root, result)
        elif self.lang_key in ("javascript", "typescript", "tsx"):
            self._extract_js_ts(root, result)
        elif self.lang_key == "java":
            self._extract_java(root, result)
        elif self.lang_key == "go":
            self._extract_go(root, result)
        elif self.lang_key in ("c", "cpp"):
            self._extract_c_cpp(root, result)
        elif self.lang_key == "rust":
            self._extract_rust(root, result)
        elif self.lang_key == "ruby":
            self._extract_ruby(root, result)
        elif self.lang_key == "php":
            self._extract_php(root, result)

    # -------------------------------------------------------------------------
    # 1. PYTHON
    # -------------------------------------------------------------------------
    def _extract_python(self, root: Node, result: ParsedFileResult) -> None:
        for node in root.children:
            if not node.is_named:
                continue

            # Imports
            if node.type == "import_statement":
                for child in node.children:
                    if child.type == "dotted_name":
                        name_val = self.text(child).strip()
                        if name_val:
                            result.imports.append(name_val)
                            result.dependencies.append(name_val.split(".")[0])
            elif node.type == "import_from_statement":
                mod_node = node.child_by_field_name("module_name")
                mod_name = self.text(mod_node) if mod_node else self.text(node).split()[1]
                result.imports.append(mod_name)
                result.dependencies.append(mod_name.split(".")[0])
                for child in node.children:
                    if child.type == "dotted_name" and child != mod_node:
                        result.imports.append(self.text(child).strip())

            # Decorated definition (wraps class or function)
            elif node.type == "decorated_definition":
                decorators = [self.text(d).strip() for d in node.children if d.type == "decorator"]
                target = next((c for c in node.children if c.type in ("function_definition", "class_definition")), None)
                if target:
                    s_line, _ = self.line_span(node)
                    _, e_line = self.line_span(target)
                    self._parse_python_symbol(target, result, parent=None, decorators=decorators, override_start=s_line)

            elif node.type == "class_definition":
                self._parse_python_symbol(node, result, parent=None)
            elif node.type == "function_definition":
                self._parse_python_symbol(node, result, parent=None)

    def _parse_python_symbol(
        self,
        node: Node,
        result: ParsedFileResult,
        parent: Optional[str] = None,
        decorators: Optional[List[str]] = None,
        override_start: Optional[int] = None,
    ) -> None:
        name_node = node.child_by_field_name("name")
        if not name_node:
            return
        name = self.text(name_node)
        full_name = f"{parent}.{name}" if parent else name
        s_line, e_line = self.line_span(node)
        start_line = override_start or s_line
        decs = list(decorators or [])

        # Inheritance for classes
        inheritance: List[str] = []
        if node.type == "class_definition":
            args = node.child_by_field_name("superclasses")
            if args:
                for arg in args.children:
                    if arg.is_named and arg.type not in ("keyword_argument",):
                        t = self.text(arg).strip()
                        if t and t not in (",", "(", ")"):
                            inheritance.append(t)

        # Signature
        params_node = node.child_by_field_name("parameters")
        ret_node = node.child_by_field_name("return_type")
        ret_suffix = f" -> {self.text(ret_node)}" if ret_node else ""
        sig = f"def {name}{self.text(params_node)}{ret_suffix}" if params_node else f"class {name}"
        if node.type == "class_definition" and inheritance:
            sig = f"class {name}({', '.join(inheritance)})"

        # Check API routes in decorators (e.g., @app.get("/items"))
        api_route = None
        for dec in decs:
            dec_low = dec.lower()
            for m in HTTP_METHODS:
                if f".{m}(" in dec_low or f"@{m}(" in dec_low:
                    match = ROUTE_PATH_RE.search(dec)
                    path = match.group(1) if match else "/"
                    api_route = {"method": m.upper(), "path": path}
                    result.api_routes.append({"method": m.upper(), "path": path, "symbol": full_name, "file": self.file_path})
                    break

        sym_type = "class" if node.type == "class_definition" else "method" if parent else "function"
        doc = self.extract_docstring_or_comment(node)
        calls = self._extract_calls(node)

        symbol = ExtractedSymbol(
            name=full_name,
            symbol_type=sym_type,
            start_line=start_line,
            end_line=e_line,
            docstring=doc,
            parent=parent,
            signature=sig[:140],
            decorators=decs,
            inheritance=inheritance,
            calls=calls,
            is_exported=not name.startswith("_"),
            api_route=api_route,
        )
        result.symbols.append(symbol)

        # Parse methods inside class body
        if node.type == "class_definition":
            body = node.child_by_field_name("body")
            if body:
                for child in body.children:
                    if child.type == "function_definition":
                        self._parse_python_symbol(child, result, parent=name)
                    elif child.type == "decorated_definition":
                        sub_decs = [self.text(d).strip() for d in child.children if d.type == "decorator"]
                        target = next((c for c in child.children if c.type == "function_definition"), None)
                        if target:
                            sub_s, _ = self.line_span(child)
                            self._parse_python_symbol(target, result, parent=name, decorators=sub_decs, override_start=sub_s)

    # -------------------------------------------------------------------------
    # 2. JAVASCRIPT & TYPESCRIPT
    # -------------------------------------------------------------------------
    def _extract_js_ts(self, root: Node, result: ParsedFileResult) -> None:
        pending_decorators: List[str] = []
        for node in root.children:
            if not node.is_named:
                continue

            if node.type == "decorator":
                pending_decorators.append(self.text(node).strip())
                continue

            # Imports
            if node.type == "import_statement":
                pending_decorators = []
                src = node.child_by_field_name("source")
                if src:
                    imp_val = self.text(src).strip("'\"`")
                    result.imports.append(imp_val)
                    if not imp_val.startswith((".", "/")):
                        result.dependencies.append(imp_val.split("/")[0])

            # Export statement (e.g. export class, export function, export interface)
            elif node.type == "export_statement":
                decorators: List[str] = pending_decorators + [self.text(d).strip() for d in node.children if d.type == "decorator"]
                pending_decorators = []
                for sub in node.children:
                    if sub.type in ("class_declaration", "interface_declaration", "enum_declaration", "function_declaration", "type_alias_declaration"):
                        self._parse_js_ts_symbol(sub, result, parent=None, is_exported=True, decorators=decorators)
                    elif sub.type == "lexical_declaration":
                        self._parse_js_ts_var_declarator(sub, result, is_exported=True)

            elif node.type in ("class_declaration", "interface_declaration", "enum_declaration", "function_declaration", "type_alias_declaration"):
                decorators = pending_decorators
                pending_decorators = []
                self._parse_js_ts_symbol(node, result, parent=None, is_exported=False, decorators=decorators)
            elif node.type == "lexical_declaration":
                pending_decorators = []
                self._parse_js_ts_var_declarator(node, result, is_exported=False)
            else:
                pending_decorators = []

    def _parse_js_ts_symbol(
        self,
        node: Node,
        result: ParsedFileResult,
        parent: Optional[str] = None,
        is_exported: bool = False,
        decorators: Optional[List[str]] = None,
    ) -> None:
        name_node = node.child_by_field_name("name")
        if not name_node:
            return
        name = self.text(name_node)
        full_name = f"{parent}.{name}" if parent else name
        s_line, e_line = self.line_span(node)
        decs = list(decorators or [])

        # Inheritance & interfaces
        inheritance: List[str] = []
        for child in node.children:
            if child.type == "class_heritage":
                for sub in child.children:
                    if sub.type in ("extends_clause", "implements_clause"):
                        for target in sub.children:
                            if target.is_named and target.type not in ("extends", "implements"):
                                inheritance.append(self.text(target).strip())

        sym_type = "class"
        if node.type == "interface_declaration":
            sym_type = "interface"
        elif node.type == "enum_declaration":
            sym_type = "enum"
        elif node.type == "function_declaration":
            sym_type = "method" if parent else "function"
        elif node.type == "method_definition":
            sym_type = "method"

        # Check API routes
        api_route = None
        for dec in decs:
            dec_low = dec.lower()
            for m in HTTP_METHODS:
                if f"@{m}(" in dec_low or f".{m}(" in dec_low:
                    match = ROUTE_PATH_RE.search(dec)
                    path = match.group(1) if match else "/"
                    api_route = {"method": m.upper(), "path": path}
                    result.api_routes.append({"method": m.upper(), "path": path, "symbol": full_name, "file": self.file_path})
                    break

        calls = self._extract_calls(node)
        doc = self.extract_docstring_or_comment(node)
        sig = self.lines[s_line - 1].strip() if s_line <= len(self.lines) else f"{sym_type} {name}"

        symbol = ExtractedSymbol(
            name=full_name,
            symbol_type=sym_type,
            start_line=s_line,
            end_line=e_line,
            docstring=doc,
            parent=parent,
            signature=sig[:140],
            decorators=decs,
            inheritance=inheritance,
            calls=calls,
            is_exported=is_exported,
            api_route=api_route,
        )
        result.symbols.append(symbol)
        if is_exported:
            result.exports.append(full_name)

        # Parse methods in class / interface body
        body = node.child_by_field_name("body")
        if body:
            pending_m_decs: List[str] = []
            for child in body.children:
                if not child.is_named:
                    continue
                if child.type == "decorator":
                    pending_m_decs.append(self.text(child).strip())
                elif child.type == "method_definition":
                    m_decs = pending_m_decs + [self.text(d).strip() for d in child.children if d.type == "decorator"]
                    pending_m_decs = []
                    self._parse_js_ts_symbol(child, result, parent=name, is_exported=is_exported, decorators=m_decs)
                else:
                    pending_m_decs = []

    def _parse_js_ts_var_declarator(self, node: Node, result: ParsedFileResult, is_exported: bool = False) -> None:
        for child in node.children:
            if child.type == "variable_declarator":
                name_n = child.child_by_field_name("name")
                val_n = child.child_by_field_name("value")
                if name_n and val_n and val_n.type in ("arrow_function", "function_expression"):
                    name = self.text(name_n)
                    s_line, e_line = self.line_span(child)
                    calls = self._extract_calls(val_n)
                    doc = self.extract_docstring_or_comment(node)
                    sig = self.lines[s_line - 1].strip() if s_line <= len(self.lines) else f"const {name} = () =>"

                    symbol = ExtractedSymbol(
                        name=name,
                        symbol_type="function",
                        start_line=s_line,
                        end_line=e_line,
                        docstring=doc,
                        signature=sig[:140],
                        calls=calls,
                        is_exported=is_exported,
                    )
                    result.symbols.append(symbol)
                    if is_exported:
                        result.exports.append(name)

    # -------------------------------------------------------------------------
    # 3. JAVA
    # -------------------------------------------------------------------------
    def _extract_java(self, root: Node, result: ParsedFileResult) -> None:
        for node in root.children:
            if not node.is_named:
                continue

            if node.type == "import_declaration":
                result.imports.append(self.text(node).replace("import", "").replace(";", "").strip())
            elif node.type in ("class_declaration", "interface_declaration", "enum_declaration"):
                self._parse_java_type(node, result, parent=None)

    def _parse_java_type(self, node: Node, result: ParsedFileResult, parent: Optional[str] = None) -> None:
        name_n = node.child_by_field_name("name")
        if not name_n:
            return
        name = self.text(name_n)
        full_name = f"{parent}.{name}" if parent else name
        s_line, e_line = self.line_span(node)

        # Modifiers / Annotations
        decorators: List[str] = []
        modifiers = node.child_by_field_name("modifiers") or next((c for c in node.children if c.type == "modifiers"), None)
        is_public = False
        if modifiers:
            for mod in modifiers.children:
                if mod.type in ("marker_annotation", "annotation"):
                    decorators.append(self.text(mod).strip())
                elif mod.type == "public":
                    is_public = True

        # Inheritance
        inheritance: List[str] = []
        super_cls = node.child_by_field_name("superclass")
        if super_cls:
            inheritance.append(self.text(super_cls).replace("extends", "").strip())
        super_intf = node.child_by_field_name("interfaces")
        if super_intf:
            for item in super_intf.children:
                if item.is_named and item.type not in ("implements", ","):
                    inheritance.append(self.text(item).strip())

        sym_type = "class"
        if node.type == "interface_declaration":
            sym_type = "interface"
        elif node.type == "enum_declaration":
            sym_type = "enum"

        doc = self.extract_docstring_or_comment(node)
        sig = self.lines[s_line - 1].strip() if s_line <= len(self.lines) else f"{sym_type} {name}"

        symbol = ExtractedSymbol(
            name=full_name,
            symbol_type=sym_type,
            start_line=s_line,
            end_line=e_line,
            docstring=doc,
            parent=parent,
            signature=sig[:140],
            decorators=decorators,
            inheritance=inheritance,
            is_exported=is_public,
        )
        result.symbols.append(symbol)
        if is_public:
            result.exports.append(full_name)

        # Methods inside body
        body = node.child_by_field_name("body")
        if body:
            for child in body.children:
                if child.type in ("method_declaration", "constructor_declaration"):
                    self._parse_java_method(child, result, parent=name)

    def _parse_java_method(self, node: Node, result: ParsedFileResult, parent: str) -> None:
        name_n = node.child_by_field_name("name")
        if not name_n:
            return
        name = self.text(name_n)
        full_name = f"{parent}.{name}"
        s_line, e_line = self.line_span(node)

        decorators: List[str] = []
        modifiers = node.child_by_field_name("modifiers") or next((c for c in node.children if c.type == "modifiers"), None)
        is_public = False
        if modifiers:
            for mod in modifiers.children:
                if mod.type in ("marker_annotation", "annotation"):
                    decorators.append(self.text(mod).strip())
                elif mod.type == "public":
                    is_public = True

        # API Route annotations (@GetMapping, @PostMapping, etc.)
        api_route = None
        for dec in decorators:
            dec_low = dec.lower()
            for m in HTTP_METHODS:
                if f"@{m}mapping" in dec_low or f"@{m}" in dec_low:
                    match = ROUTE_PATH_RE.search(dec)
                    path = match.group(1) if match else "/"
                    api_route = {"method": m.upper(), "path": path}
                    result.api_routes.append({"method": m.upper(), "path": path, "symbol": full_name, "file": self.file_path})
                    break

        calls = self._extract_calls(node)
        doc = self.extract_docstring_or_comment(node)
        sig = self.lines[s_line - 1].strip() if s_line <= len(self.lines) else f"def {name}()"

        symbol = ExtractedSymbol(
            name=full_name,
            symbol_type="method",
            start_line=s_line,
            end_line=e_line,
            docstring=doc,
            parent=parent,
            signature=sig[:140],
            decorators=decorators,
            calls=calls,
            is_exported=is_public,
            api_route=api_route,
        )
        result.symbols.append(symbol)

    # -------------------------------------------------------------------------
    # 4. GO
    # -------------------------------------------------------------------------
    def _extract_go(self, root: Node, result: ParsedFileResult) -> None:
        for node in root.children:
            if not node.is_named:
                continue

            # Imports
            if node.type == "import_declaration":
                def _collect_go_imports(curr):
                    if curr.type == "import_spec":
                        path_n = curr.child_by_field_name("path") or next((c for c in curr.children if c.type == "interpreted_string_literal"), None)
                        if path_n:
                            val = self.text(path_n).strip('"')
                            if val and val not in result.imports:
                                result.imports.append(val)
                                result.dependencies.append(val.split("/")[-1])
                        return
                    elif curr.type == "interpreted_string_literal":
                        val = self.text(curr).strip('"')
                        if val and val not in result.imports:
                            result.imports.append(val)
                            result.dependencies.append(val.split("/")[-1])
                        return
                    for ch in curr.children:
                        _collect_go_imports(ch)

                _collect_go_imports(node)

            # Type declarations (struct / interface)
            elif node.type == "type_declaration":
                for spec in node.children:
                    if spec.type == "type_spec":
                        name_n = spec.child_by_field_name("name")
                        type_n = spec.child_by_field_name("type")
                        if name_n:
                            name = self.text(name_n)
                            s_line, e_line = self.line_span(spec)
                            kind = "struct" if type_n and type_n.type == "struct_type" else "interface" if type_n and type_n.type == "interface_type" else "type"
                            doc = self.extract_docstring_or_comment(node)
                            is_exported = name[0].isupper() if name else False

                            symbol = ExtractedSymbol(
                                name=name,
                                symbol_type=kind,
                                start_line=s_line,
                                end_line=e_line,
                                docstring=doc,
                                signature=f"type {name} {kind}",
                                is_exported=is_exported,
                            )
                            result.symbols.append(symbol)
                            if is_exported:
                                result.exports.append(name)

            # Functions & Methods
            elif node.type in ("function_declaration", "method_declaration"):
                name_n = node.child_by_field_name("name")
                if not name_n:
                    continue
                name = self.text(name_n)
                s_line, e_line = self.line_span(node)
                is_exported = name[0].isupper() if name else False

                parent = None
                receiver_n = node.child_by_field_name("receiver")
                if receiver_n:
                    rec_text = self.text(receiver_n).strip("()")
                    # Extract type name from receiver like (u *User)
                    parts = rec_text.split()
                    if len(parts) >= 2:
                        parent = parts[-1].strip("*")
                    else:
                        parent = rec_text.strip("*")

                full_name = f"{parent}.{name}" if parent else name
                calls = self._extract_calls(node)
                doc = self.extract_docstring_or_comment(node)
                sig = self.lines[s_line - 1].strip() if s_line <= len(self.lines) else f"func {name}()"

                symbol = ExtractedSymbol(
                    name=full_name,
                    symbol_type="method" if parent else "function",
                    start_line=s_line,
                    end_line=e_line,
                    docstring=doc,
                    parent=parent,
                    signature=sig[:140],
                    calls=calls,
                    is_exported=is_exported,
                )
                result.symbols.append(symbol)
                if is_exported:
                    result.exports.append(full_name)

    # -------------------------------------------------------------------------
    # 5. C & C++
    # -------------------------------------------------------------------------
    def _extract_c_cpp(self, root: Node, result: ParsedFileResult) -> None:
        for node in root.children:
            if not node.is_named:
                continue

            # Includes
            if node.type == "preproc_include":
                path_n = node.child_by_field_name("path")
                if path_n:
                    result.imports.append(self.text(path_n).strip("<>\""))

            # Namespaces (C++)
            elif node.type == "namespace_definition":
                body = node.child_by_field_name("body") or next((c for c in node.children if c.type == "declaration_list"), None)
                if body:
                    self._extract_c_cpp(body, result)

            # Structs / Classes / Enums
            elif node.type in ("struct_specifier", "class_specifier", "enum_specifier"):
                self._parse_c_type(node, result)

            elif node.type == "declaration":
                for sub in node.children:
                    if sub.type in ("struct_specifier", "class_specifier", "enum_specifier"):
                        self._parse_c_type(sub, result)

            # Function definitions
            elif node.type == "function_definition":
                decl = node.child_by_field_name("declarator")
                if decl:
                    # In C/C++, name can be nested inside function_declarator
                    name = self._find_c_function_name(decl)
                    if name:
                        s_line, e_line = self.line_span(node)
                        calls = self._extract_calls(node)
                        sig = self.lines[s_line - 1].strip() if s_line <= len(self.lines) else f"{name}()"

                        symbol = ExtractedSymbol(
                            name=name,
                            symbol_type="function",
                            start_line=s_line,
                            end_line=e_line,
                            signature=sig[:140],
                            calls=calls,
                            is_exported=True,
                        )
                        result.symbols.append(symbol)

    def _parse_c_type(self, node: Node, result: ParsedFileResult) -> None:
        name_n = node.child_by_field_name("name")
        if name_n:
            name = self.text(name_n)
            s_line, e_line = self.line_span(node)
            sym_type = "class" if node.type == "class_specifier" else "struct" if node.type == "struct_specifier" else "enum"

            inheritance: List[str] = []
            for child in node.children:
                if child.type == "base_class_clause":
                    for sub in child.children:
                        if sub.is_named and sub.type not in ("public", "protected", "private", ":"):
                            inheritance.append(self.text(sub).strip())

            symbol = ExtractedSymbol(
                name=name,
                symbol_type=sym_type,
                start_line=s_line,
                end_line=e_line,
                signature=f"{sym_type} {name}",
                inheritance=inheritance,
                is_exported=True,
            )
            result.symbols.append(symbol)

            # Methods inside class/struct body
            body = node.child_by_field_name("body") or next((c for c in node.children if c.type == "field_declaration_list"), None)
            if body:
                for child in body.children:
                    if child.type == "function_definition":
                        decl = child.child_by_field_name("declarator")
                        if decl:
                            m_name = self._find_c_function_name(decl)
                            if m_name:
                                m_s, m_e = self.line_span(child)
                                m_calls = self._extract_calls(child)
                                m_sig = self.lines[m_s - 1].strip() if m_s <= len(self.lines) else f"{m_name}()"
                                m_sym = ExtractedSymbol(
                                    name=f"{name}::{m_name}",
                                    symbol_type="method",
                                    start_line=m_s,
                                    end_line=m_e,
                                    parent=name,
                                    signature=m_sig[:140],
                                    calls=m_calls,
                                    is_exported=True,
                                )
                                result.symbols.append(m_sym)

    def _find_c_function_name(self, node: Node) -> Optional[str]:
        if node.type in ("identifier", "field_identifier"):
            return self.text(node)
        for child in node.children:
            if child.is_named:
                res = self._find_c_function_name(child)
                if res:
                    return res
        return None

    # -------------------------------------------------------------------------
    # 6. RUST
    # -------------------------------------------------------------------------
    def _extract_rust(self, root: Node, result: ParsedFileResult) -> None:
        pending_attrs: List[str] = []
        for node in root.children:
            if not node.is_named:
                continue

            if node.type == "attribute_item":
                pending_attrs.append(self.text(node).strip())
                continue

            # Uses
            if node.type == "use_declaration":
                pending_attrs = []
                arg = node.child_by_field_name("argument")
                if arg:
                    result.imports.append(self.text(arg).strip())

            # Struct / Enum / Trait
            elif node.type in ("struct_item", "enum_item", "trait_item"):
                name_n = node.child_by_field_name("name")
                if name_n:
                    name = self.text(name_n)
                    s_line, e_line = self.line_span(node)
                    sym_type = "struct" if node.type == "struct_item" else "enum" if node.type == "enum_item" else "trait"
                    is_pub = any(c.type == "visibility_modifier" for c in node.children)

                    # Extract attributes like #[derive(Debug)]
                    decorators = pending_attrs + [self.text(a).strip() for a in node.children if a.type == "attribute_item"]
                    pending_attrs = []

                    symbol = ExtractedSymbol(
                        name=name,
                        symbol_type=sym_type,
                        start_line=s_line,
                        end_line=e_line,
                        signature=f"{sym_type} {name}",
                        decorators=decorators,
                        is_exported=is_pub,
                    )
                    result.symbols.append(symbol)
                    if is_pub:
                        result.exports.append(name)
                else:
                    pending_attrs = []

            # Impl item (e.g. impl Runner for AppConfig)
            elif node.type == "impl_item":
                pending_attrs = []
                trait_n = node.child_by_field_name("trait")
                type_n = node.child_by_field_name("type")
                type_name = self.text(type_n) if type_n else "Impl"
                trait_name = self.text(trait_n) if trait_n else ""
                s_line, e_line = self.line_span(node)

                # Extract methods in impl
                body = node.child_by_field_name("body") or next((c for c in node.children if c.type == "declaration_list"), None)
                if body:
                    pending_impl_attrs: List[str] = []
                    for child in body.children:
                        if not child.is_named:
                            continue
                        if child.type == "attribute_item":
                            pending_impl_attrs.append(self.text(child).strip())
                        elif child.type == "function_item":
                            m_name_n = child.child_by_field_name("name")
                            if m_name_n:
                                m_name = self.text(m_name_n)
                                full_m_name = f"{type_name}.{m_name}"
                                m_s, m_e = self.line_span(child)
                                calls = self._extract_calls(child)
                                is_pub = any(c.type == "visibility_modifier" for c in child.children)
                                m_decs = pending_impl_attrs + [self.text(a).strip() for a in child.children if a.type == "attribute_item"]
                                pending_impl_attrs = []

                                symbol = ExtractedSymbol(
                                    name=full_m_name,
                                    symbol_type="method",
                                    start_line=m_s,
                                    end_line=m_e,
                                    parent=type_name,
                                    signature=f"fn {m_name}(&self)",
                                    inheritance=[trait_name] if trait_name else [],
                                    decorators=m_decs,
                                    calls=calls,
                                    is_exported=is_pub,
                                )
                                result.symbols.append(symbol)
                        else:
                            pending_impl_attrs = []

            # Global functions
            elif node.type == "function_item":
                name_n = node.child_by_field_name("name")
                if name_n:
                    name = self.text(name_n)
                    s_line, e_line = self.line_span(node)
                    calls = self._extract_calls(node)
                    is_pub = any(c.type == "visibility_modifier" for c in node.children)
                    decorators = pending_attrs + [self.text(a).strip() for a in node.children if a.type == "attribute_item"]
                    pending_attrs = []

                    # Check route annotations like #[get("/health")]
                    api_route = None
                    for dec in decorators:
                        dec_low = dec.lower()
                        for m in HTTP_METHODS:
                            if f"#[{m}(" in dec_low:
                                match = ROUTE_PATH_RE.search(dec)
                                path = match.group(1) if match else "/"
                                api_route = {"method": m.upper(), "path": path}
                                result.api_routes.append({"method": m.upper(), "path": path, "symbol": name, "file": self.file_path})
                                break

                    symbol = ExtractedSymbol(
                        name=name,
                        symbol_type="function",
                        start_line=s_line,
                        end_line=e_line,
                        signature=f"fn {name}()",
                        decorators=decorators,
                        calls=calls,
                        is_exported=is_pub,
                        api_route=api_route,
                    )
                    result.symbols.append(symbol)
                    if is_pub:
                        result.exports.append(name)
                else:
                    pending_attrs = []
            else:
                pending_attrs = []

    # -------------------------------------------------------------------------
    # 7. RUBY
    # -------------------------------------------------------------------------
    def _extract_ruby(self, root: Node, result: ParsedFileResult) -> None:
        self._traverse_ruby_nodes(root, result, parent=None)

    def _traverse_ruby_nodes(self, node: Node, result: ParsedFileResult, parent: Optional[str] = None) -> None:
        for child in node.children:
            if not child.is_named:
                continue

            if child.type == "call":
                method_n = child.child_by_field_name("method")
                if method_n and self.text(method_n) == "require":
                    arg = child.child_by_field_name("arguments")
                    if arg:
                        result.imports.append(self.text(arg).strip("'\""))

            elif child.type in ("class", "module"):
                name_n = child.child_by_field_name("name")
                if name_n:
                    name = self.text(name_n)
                    full_name = f"{parent}::{name}" if parent else name
                    s_line, e_line = self.line_span(child)
                    super_n = child.child_by_field_name("superclass")
                    inheritance = [self.text(super_n).replace("<", "").strip()] if super_n else []

                    symbol = ExtractedSymbol(
                        name=full_name,
                        symbol_type="module" if child.type == "module" else "class",
                        start_line=s_line,
                        end_line=e_line,
                        parent=parent,
                        signature=f"{child.type} {name}",
                        inheritance=inheritance,
                        is_exported=True,
                    )
                    result.symbols.append(symbol)

                    body = child.child_by_field_name("body")
                    if body:
                        self._traverse_ruby_nodes(body, result, parent=full_name)

            elif child.type in ("method", "singleton_method"):
                name_n = child.child_by_field_name("name")
                if name_n:
                    name = self.text(name_n)
                    full_name = f"{parent}.{name}" if parent else name
                    s_line, e_line = self.line_span(child)
                    calls = self._extract_calls(child)

                    symbol = ExtractedSymbol(
                        name=full_name,
                        symbol_type="method" if parent else "function",
                        start_line=s_line,
                        end_line=e_line,
                        parent=parent,
                        signature=f"def {name}",
                        calls=calls,
                        is_exported=True,
                    )
                    result.symbols.append(symbol)

    # -------------------------------------------------------------------------
    # 8. PHP
    # -------------------------------------------------------------------------
    def _extract_php(self, root: Node, result: ParsedFileResult) -> None:
        self._traverse_php_nodes(root, result, parent=None)

    def _traverse_php_nodes(self, node: Node, result: ParsedFileResult, parent: Optional[str] = None) -> None:
        for child in node.children:
            if not child.is_named:
                continue

            if child.type == "namespace_use_declaration":
                result.imports.append(self.text(child).replace("use", "").replace(";", "").strip())

            elif child.type in ("class_declaration", "interface_declaration", "enum_declaration"):
                name_n = child.child_by_field_name("name")
                if name_n:
                    name = self.text(name_n)
                    full_name = f"{parent}\\{name}" if parent else name
                    s_line, e_line = self.line_span(child)

                    inheritance: List[str] = []
                    base_c = next((c for c in child.children if c.type == "base_clause"), None)
                    if base_c:
                        inheritance.append(self.text(base_c).replace("extends", "").strip())
                    intf_c = next((c for c in child.children if c.type == "class_interface_clause"), None)
                    if intf_c:
                        for part in self.text(intf_c).replace("implements", "").split(","):
                            clean_part = part.strip()
                            if clean_part:
                                inheritance.append(clean_part)

                    sym_type = "class" if child.type == "class_declaration" else "interface" if child.type == "interface_declaration" else "enum"
                    symbol = ExtractedSymbol(
                        name=full_name,
                        symbol_type=sym_type,
                        start_line=s_line,
                        end_line=e_line,
                        parent=parent,
                        signature=f"{sym_type} {name}",
                        inheritance=inheritance,
                        is_exported=True,
                    )
                    result.symbols.append(symbol)

                    body = child.child_by_field_name("body")
                    if body:
                        self._traverse_php_nodes(body, result, parent=full_name)

            elif child.type in ("method_declaration", "function_definition"):
                name_n = child.child_by_field_name("name")
                if name_n:
                    name = self.text(name_n)
                    full_name = f"{parent}->{name}" if parent else name
                    s_line, e_line = self.line_span(child)
                    calls = self._extract_calls(child)

                    symbol = ExtractedSymbol(
                        name=full_name,
                        symbol_type="method" if parent else "function",
                        start_line=s_line,
                        end_line=e_line,
                        parent=parent,
                        signature=f"function {name}()",
                        calls=calls,
                        is_exported=True,
                    )
                    result.symbols.append(symbol)

    # -------------------------------------------------------------------------
    # CALLS & INVOCATION EXTRACTION (COMMON ACROSS ALL LANGUAGES)
    # -------------------------------------------------------------------------
    def _extract_calls(self, scope_node: Node) -> List[Dict[str, Any]]:
        calls: List[Dict[str, Any]] = []
        seen = set()

        def visit(n: Node):
            # Target call types across Tree-sitter grammars:
            # Python: call
            # JS/TS/Go/C/CPP/Rust: call_expression
            # Java: method_invocation
            # Ruby: call
            # PHP: member_call_expression, scoped_call_expression, function_call_expression
            if n.type in (
                "call",
                "call_expression",
                "method_invocation",
                "member_call_expression",
                "scoped_call_expression",
                "function_call_expression",
            ):
                call_info = self._analyze_call_node(n)
                if call_info and (call_info["target_name"], call_info["line_number"]) not in seen:
                    seen.add((call_info["target_name"], call_info["line_number"]))
                    calls.append(call_info)

            for child in n.children:
                if child.is_named:
                    visit(child)

        visit(scope_node)
        return calls[:30]

    def _analyze_call_node(self, node: Node) -> Optional[Dict[str, Any]]:
        line_no = node.start_point.row + 1
        raw_expr = self.text(node).splitlines()[0][:80] if self.text(node) else ""

        # 1. Python: call -> function child
        if self.lang_key == "python":
            fn = node.child_by_field_name("function")
            if not fn:
                return None
            if fn.type == "attribute":
                obj = fn.child_by_field_name("object")
                attr = fn.child_by_field_name("attribute")
                obj_name = self.text(obj) if obj else ""
                attr_name = self.text(attr) if attr else ""
                call_type = "self" if obj_name == "self" else "object"
                return {
                    "target_name": f"{obj_name}.{attr_name}",
                    "expression": raw_expr,
                    "call_type": call_type,
                    "line_number": line_no,
                }
            elif fn.type == "identifier":
                return {
                    "target_name": self.text(fn),
                    "expression": raw_expr,
                    "call_type": "direct",
                    "line_number": line_no,
                }

        # 2. JS / TS: call_expression -> function child
        elif self.lang_key in ("javascript", "typescript", "tsx"):
            fn = node.child_by_field_name("function")
            if not fn:
                return None
            if fn.type == "member_expression":
                obj = fn.child_by_field_name("object")
                prop = fn.child_by_field_name("property")
                obj_name = self.text(obj) if obj else ""
                prop_name = self.text(prop) if prop else ""
                call_type = "self" if obj_name == "this" else "object"
                return {
                    "target_name": f"{obj_name}.{prop_name}",
                    "expression": raw_expr,
                    "call_type": call_type,
                    "line_number": line_no,
                }
            elif fn.type == "identifier":
                return {
                    "target_name": self.text(fn),
                    "expression": raw_expr,
                    "call_type": "direct",
                    "line_number": line_no,
                }

        # 3. Java: method_invocation -> object and name
        elif self.lang_key == "java":
            name_n = node.child_by_field_name("name")
            obj_n = node.child_by_field_name("object")
            name_str = self.text(name_n) if name_n else ""
            if obj_n:
                obj_str = self.text(obj_n)
                call_type = "self" if obj_str == "this" else "object"
                return {
                    "target_name": f"{obj_str}.{name_str}",
                    "expression": raw_expr,
                    "call_type": call_type,
                    "line_number": line_no,
                }
            elif name_str:
                return {
                    "target_name": name_str,
                    "expression": raw_expr,
                    "call_type": "direct",
                    "line_number": line_no,
                }

        # 4. Go: call_expression -> function
        elif self.lang_key == "go":
            fn = node.child_by_field_name("function")
            if not fn:
                return None
            if fn.type == "selector_expression":
                operand = fn.child_by_field_name("operand")
                field_n = fn.child_by_field_name("field")
                op_str = self.text(operand) if operand else ""
                field_str = self.text(field_n) if field_n else ""
                return {
                    "target_name": f"{op_str}.{field_str}",
                    "expression": raw_expr,
                    "call_type": "object",
                    "line_number": line_no,
                }
            elif fn.type == "identifier":
                return {
                    "target_name": self.text(fn),
                    "expression": raw_expr,
                    "call_type": "direct",
                    "line_number": line_no,
                }

        # 5. C/CPP/Rust/Ruby/PHP general fallback
        target = raw_expr.split("(")[0].strip()
        if target:
            call_type = "self" if any(s in target for s in ("this->", "this.", "self.", "$this->")) else "direct"
            return {
                "target_name": target,
                "expression": raw_expr,
                "call_type": call_type,
                "line_number": line_no,
            }

        return None


# Global singleton engine
tree_sitter_engine = TreeSitterEngine()
