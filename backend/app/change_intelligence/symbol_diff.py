"""
CodePilot AI — Symbol-Level AST Diffing Engine
==============================================
Feature 2: Symbol-Level Change Analysis
Uses Tree-sitter polyglot parsers to compute AST-level diffs:
- Added, removed, and modified functions and classes
- Signature changes (parameter additions, removals, reorderings, default values)
- Return type mutations
- Import mutations (added / removed dependencies)
- Intra-function call additions and removals
- API route declaration additions, deletions, and modifications

Strictly differentiates AST-verified structural facts from text-only diffs.
Preserves line mappings and citations for both base (old) and head (new) versions.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from app.change_intelligence.diff_engine import ChangedFile
from app.ingestion.language_detector import detect_language
from app.ingestion.tree_sitter_engine import ExtractedSymbol, ParsedFileResult, tree_sitter_engine


@dataclass
class ParameterDiff:
    name: str
    change: str  # added, removed, type_changed, default_changed, modified
    old_type: str = ""
    new_type: str = ""
    old_default: str = ""
    new_default: str = ""


@dataclass
class SymbolSignatureDiff:
    symbol_name: str
    file_path: str
    symbol_type: str
    old_signature: str
    new_signature: str
    old_start_line: int
    new_start_line: int
    old_end_line: int
    new_end_line: int
    has_signature_changed: bool = False
    parameter_diffs: List[ParameterDiff] = field(default_factory=list)
    return_type_changed: bool = False
    old_return_type: str = ""
    new_return_type: str = ""
    calls_added: List[str] = field(default_factory=list)
    calls_removed: List[str] = field(default_factory=list)
    is_api_route: bool = False
    api_route_details: Optional[Dict[str, Any]] = None

    @property
    def base_citation(self) -> Optional[str]:
        if self.old_start_line > 0:
            return f"{self.file_path}#L{self.old_start_line}-L{self.old_end_line}"
        return None

    @property
    def head_citation(self) -> Optional[str]:
        if self.new_start_line > 0:
            return f"{self.file_path}#L{self.new_start_line}-L{self.new_end_line}"
        return None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "symbol_name": self.symbol_name,
            "file_path": self.file_path,
            "symbol_type": self.symbol_type,
            "old_signature": self.old_signature,
            "new_signature": self.new_signature,
            "old_line_range": [self.old_start_line, self.old_end_line],
            "new_line_range": [self.new_start_line, self.new_end_line],
            "has_signature_changed": self.has_signature_changed,
            "parameter_diffs": [
                {
                    "name": pd.name,
                    "change": pd.change,
                    "old_type": pd.old_type,
                    "new_type": pd.new_type,
                    "old_default": pd.old_default,
                    "new_default": pd.new_default,
                }
                for pd in self.parameter_diffs
            ],
            "return_type_changed": self.return_type_changed,
            "old_return_type": self.old_return_type,
            "new_return_type": self.new_return_type,
            "calls_added": self.calls_added,
            "calls_removed": self.calls_removed,
            "is_api_route": self.is_api_route,
            "api_route_details": self.api_route_details,
            "base_citation": f"{self.file_path}#L{self.old_start_line}-L{self.old_end_line}" if self.old_start_line > 0 else None,
            "head_citation": f"{self.file_path}#L{self.new_start_line}-L{self.new_end_line}" if self.new_start_line > 0 else None,
        }


@dataclass
class FileSymbolDiff:
    file_path: str
    language: str
    added_symbols: List[Dict[str, Any]] = field(default_factory=list)
    removed_symbols: List[Dict[str, Any]] = field(default_factory=list)
    modified_symbols: List[SymbolSignatureDiff] = field(default_factory=list)
    added_imports: List[str] = field(default_factory=list)
    removed_imports: List[str] = field(default_factory=list)
    added_routes: List[Dict[str, Any]] = field(default_factory=list)
    removed_routes: List[Dict[str, Any]] = field(default_factory=list)
    modified_routes: List[Dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "file_path": self.file_path,
            "language": self.language,
            "added_symbols_count": len(self.added_symbols),
            "removed_symbols_count": len(self.removed_symbols),
            "modified_symbols_count": len(self.modified_symbols),
            "added_symbols": self.added_symbols,
            "removed_symbols": self.removed_symbols,
            "modified_symbols": [s.to_dict() for s in self.modified_symbols],
            "added_imports": self.added_imports,
            "removed_imports": self.removed_imports,
            "added_routes": self.added_routes,
            "removed_routes": self.removed_routes,
            "modified_routes": self.modified_routes,
        }


class SymbolDiffEngine:
    """Computes structural AST diffs on modified code files using Tree-sitter."""

    def diff_changed_file(self, changed_file: ChangedFile) -> FileSymbolDiff:
        """
        Extracts AST symbols from old and new content and computes symbol-level differences.
        """
        file_path = changed_file.file_path
        lang = detect_language(file_path)
        
        # Parse old and new file contents
        old_parsed = (
            tree_sitter_engine.parse_file(file_path=file_path, language=lang, content=changed_file.old_content)
            if changed_file.old_content
            else ParsedFileResult(file_path=file_path, language=lang, line_count=0)
        )
        new_parsed = (
            tree_sitter_engine.parse_file(file_path=file_path, language=lang, content=changed_file.new_content)
            if changed_file.new_content
            else ParsedFileResult(file_path=file_path, language=lang, line_count=0)
        )

        old_syms = {s.name: s for s in old_parsed.symbols}
        new_syms = {s.name: s for s in new_parsed.symbols}

        added_sym_names = set(new_syms.keys()) - set(old_syms.keys())
        removed_sym_names = set(old_syms.keys()) - set(new_syms.keys())
        common_sym_names = set(new_syms.keys()).intersection(set(old_syms.keys()))

        added_symbols: List[Dict[str, Any]] = []
        for name in sorted(added_sym_names):
            s = new_syms[name]
            added_symbols.append({
                "name": s.name,
                "symbol_type": s.symbol_type,
                "start_line": s.start_line,
                "end_line": s.end_line,
                "signature": s.signature,
                "parent": s.parent,
                "is_api_route": bool(s.api_route),
                "api_route": s.api_route,
                "head_citation": f"{file_path}#L{s.start_line}-L{s.end_line}",
            })

        removed_symbols: List[Dict[str, Any]] = []
        for name in sorted(removed_sym_names):
            s = old_syms[name]
            removed_symbols.append({
                "name": s.name,
                "symbol_type": s.symbol_type,
                "start_line": s.start_line,
                "end_line": s.end_line,
                "signature": s.signature,
                "parent": s.parent,
                "is_api_route": bool(s.api_route),
                "api_route": s.api_route,
                "base_citation": f"{file_path}#L{s.start_line}-L{s.end_line}",
            })

        modified_symbols: List[SymbolSignatureDiff] = []
        for name in sorted(common_sym_names):
            old_s = old_syms[name]
            new_s = new_syms[name]

            # Check if this symbol was touched by the diff
            old_lines = set(range(old_s.start_line, old_s.end_line + 1))
            new_lines = set(range(new_s.start_line, new_s.end_line + 1))
            
            touched_added = any(ln in new_lines for ln, _ in changed_file.added_lines)
            touched_deleted = any(ln in old_lines for ln, _ in changed_file.deleted_lines)

            # Analyze signature, parameters, and calls
            sig_diff = self._compare_symbol(file_path, old_s, new_s)

            if touched_added or touched_deleted or sig_diff.has_signature_changed or sig_diff.calls_added or sig_diff.calls_removed:
                modified_symbols.append(sig_diff)

        # Import diffs
        old_imports = set(old_parsed.imports)
        new_imports = set(new_parsed.imports)
        added_imports = sorted(list(new_imports - old_imports))
        removed_imports = sorted(list(old_imports - new_imports))

        # API Route Diffs
        old_routes = {r.get("path", ""): r for r in old_parsed.api_routes if r.get("path")}
        new_routes = {r.get("path", ""): r for r in new_parsed.api_routes if r.get("path")}

        added_routes = [new_routes[p] for p in (set(new_routes.keys()) - set(old_routes.keys()))]
        removed_routes = [old_routes[p] for p in (set(old_routes.keys()) - set(new_routes.keys()))]
        modified_routes = []
        for p in set(old_routes.keys()).intersection(set(new_routes.keys())):
            oroute = old_routes[p]
            nroute = new_routes[p]
            if oroute.get("method") != nroute.get("method") or oroute.get("handler") != nroute.get("handler"):
                modified_routes.append({
                    "path": p,
                    "old_method": oroute.get("method"),
                    "new_method": nroute.get("method"),
                    "old_handler": oroute.get("handler"),
                    "new_handler": nroute.get("handler"),
                })

        return FileSymbolDiff(
            file_path=file_path,
            language=lang,
            added_symbols=added_symbols,
            removed_symbols=removed_symbols,
            modified_symbols=modified_symbols,
            added_imports=added_imports,
            removed_imports=removed_imports,
            added_routes=added_routes,
            removed_routes=removed_routes,
            modified_routes=modified_routes,
        )

    def _compare_symbol(
        self,
        file_path: str,
        old_s: ExtractedSymbol,
        new_s: ExtractedSymbol,
    ) -> SymbolSignatureDiff:
        """Compares two ExtractedSymbol instances for signature, parameter, return type, and call mutations."""
        old_sig = (old_s.signature or "").strip()
        new_sig = (new_s.signature or "").strip()
        has_sig_changed = (old_sig != new_sig and bool(old_sig) and bool(new_sig))

        # Parse parameters from signatures
        old_params = self._extract_parameters(old_sig)
        new_params = self._extract_parameters(new_sig)
        param_diffs: List[ParameterDiff] = []

        old_param_map = {p["name"]: p for p in old_params}
        new_param_map = {p["name"]: p for p in new_params}

        # Added parameters
        for p_name, p_info in new_param_map.items():
            if p_name not in old_param_map:
                param_diffs.append(ParameterDiff(
                    name=p_name,
                    change="added",
                    new_type=p_info.get("type", ""),
                    new_default=p_info.get("default", ""),
                ))

        # Removed parameters
        for p_name, p_info in old_param_map.items():
            if p_name not in new_param_map:
                param_diffs.append(ParameterDiff(
                    name=p_name,
                    change="removed",
                    old_type=p_info.get("type", ""),
                    old_default=p_info.get("default", ""),
                ))

        # Modified parameters (type or default changed)
        for p_name in set(old_param_map.keys()).intersection(set(new_param_map.keys())):
            old_p = old_param_map[p_name]
            new_p = new_param_map[p_name]
            type_changed = (old_p.get("type") != new_p.get("type") and bool(old_p.get("type")) and bool(new_p.get("type")))
            default_changed = (old_p.get("default") != new_p.get("default"))

            if type_changed or default_changed:
                param_diffs.append(ParameterDiff(
                    name=p_name,
                    change="type_changed" if type_changed else "default_changed",
                    old_type=old_p.get("type", ""),
                    new_type=new_p.get("type", ""),
                    old_default=old_p.get("default", ""),
                    new_default=new_p.get("default", ""),
                ))

        # Return type comparison
        old_ret = self._extract_return_type(old_sig)
        new_ret = self._extract_return_type(new_sig)
        ret_changed = (old_ret != new_ret and bool(old_ret) and bool(new_ret))

        # Calls comparison
        old_call_names = {c.get("target_name") or c.get("name") for c in old_s.calls if isinstance(c, dict)}
        new_call_names = {c.get("target_name") or c.get("name") for c in new_s.calls if isinstance(c, dict)}
        calls_added = sorted(list(new_call_names - old_call_names))
        calls_removed = sorted(list(old_call_names - new_call_names))

        return SymbolSignatureDiff(
            symbol_name=new_s.name,
            file_path=file_path,
            symbol_type=new_s.symbol_type,
            old_signature=old_sig,
            new_signature=new_sig,
            old_start_line=old_s.start_line,
            new_start_line=new_s.start_line,
            old_end_line=old_s.end_line,
            new_end_line=new_s.end_line,
            has_signature_changed=has_sig_changed or bool(param_diffs) or ret_changed,
            parameter_diffs=param_diffs,
            return_type_changed=ret_changed,
            old_return_type=old_ret,
            new_return_type=new_ret,
            calls_added=calls_added,
            calls_removed=calls_removed,
            is_api_route=bool(new_s.api_route or old_s.api_route),
            api_route_details=new_s.api_route or old_s.api_route,
        )

    def _extract_parameters(self, signature: str) -> List[Dict[str, str]]:
        """Parses parameter list from function signature."""
        if not signature or "(" not in signature:
            return []
        param_str = signature[signature.find("(") + 1 : signature.rfind(")")]
        if not param_str.strip():
            return []

        params: List[Dict[str, str]] = []
        # Split on commas taking nesting into account
        raw_items = [p.strip() for p in re.split(r",(?![^\[(]*[\])])", param_str) if p.strip()]
        for item in raw_items:
            # item could be `x: int = 5`, `self`, `req: Request`, `int a`
            parts = item.split("=")
            default = parts[1].strip() if len(parts) > 1 else ""
            decl = parts[0].strip()

            if ":" in decl:
                name, typ = decl.split(":", 1)
                params.append({"name": name.strip(), "type": typ.strip(), "default": default})
            elif " " in decl:
                tokens = decl.split()
                name = tokens[-1]
                typ = " ".join(tokens[:-1])
                params.append({"name": name.strip(), "type": typ.strip(), "default": default})
            else:
                params.append({"name": decl.strip(), "type": "", "default": default})

        return params

    def _extract_return_type(self, signature: str) -> str:
        """Extracts return type annotation from signature."""
        if "->" in signature:
            return signature.split("->")[-1].strip()
        if ":" in signature and ")" in signature:
            after_paren = signature[signature.rfind(")") + 1 :]
            if ":" in after_paren:
                return after_paren.split(":")[-1].strip()
        return ""


symbol_diff_engine = SymbolDiffEngine()
