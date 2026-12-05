"""
CodePilot AI — Cross-File Symbol Resolution & Call Graph Engine

Resolves symbol references and function invocations across multi-language files.
Distinguishes:
- Direct function calls (resolved to concrete definition in same or imported file)
- Indirect calls (callbacks, listeners, interface/dynamic dispatch)
- Inferred relationships (matched by global symbol name across repository)
- Unresolved relationships (external standard libraries or unindexed packages)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from app.ingestion.tree_sitter_engine import ExtractedSymbol, ParsedFileResult


@dataclass
class ResolvedCall:
    caller_file: str
    caller_symbol: str
    target_name: str
    call_line: int
    target_file: Optional[str] = None
    target_line: Optional[int] = None
    target_symbol: Optional[str] = None
    resolution_type: str = "unresolved"  # direct, indirect, inferred, unresolved
    evidence: str = ""


@dataclass
class GlobalSymbolEntry:
    name: str
    file_path: str
    symbol_type: str
    start_line: int
    end_line: int
    signature: str = ""
    parent: Optional[str] = None
    is_exported: bool = False


class CrossFileSymbolResolver:
    """Repository-wide cross-file symbol resolution and call-graph generator."""

    def __init__(self):
        self._symbols_by_name: Dict[str, List[GlobalSymbolEntry]] = {}
        self._symbols_by_file: Dict[str, List[GlobalSymbolEntry]] = {}
        self._imports_by_file: Dict[str, List[str]] = {}
        self._file_results: Dict[str, ParsedFileResult] = {}

    def index_repository_files(self, parsed_files: List[ParsedFileResult]) -> None:
        """Build global symbol registry across all parsed files in a repository."""
        self._symbols_by_name.clear()
        self._symbols_by_file.clear()
        self._imports_by_file.clear()
        self._file_results.clear()

        for pf in parsed_files:
            self._file_results[pf.file_path] = pf
            self._imports_by_file[pf.file_path] = list(pf.imports)
            file_entries: List[GlobalSymbolEntry] = []

            for sym in pf.symbols:
                entry = GlobalSymbolEntry(
                    name=sym.name,
                    file_path=pf.file_path,
                    symbol_type=sym.symbol_type,
                    start_line=sym.start_line,
                    end_line=sym.end_line,
                    signature=sym.signature,
                    parent=sym.parent,
                    is_exported=sym.is_exported,
                )
                file_entries.append(entry)

                # Index by full qualified name (e.g. UserService.getUser)
                self._symbols_by_name.setdefault(sym.name, []).append(entry)
                # Index by base name if qualified (e.g. getUser)
                if "." in sym.name:
                    base_name = sym.name.split(".")[-1]
                    self._symbols_by_name.setdefault(base_name, []).append(entry)
                elif "::" in sym.name:
                    base_name = sym.name.split("::")[-1]
                    self._symbols_by_name.setdefault(base_name, []).append(entry)
                elif "->" in sym.name:
                    base_name = sym.name.split("->")[-1]
                    self._symbols_by_name.setdefault(base_name, []).append(entry)

            self._symbols_by_file[pf.file_path] = file_entries

    def resolve_call(
        self,
        caller_file: str,
        caller_symbol: str,
        call: Dict[str, Any],
    ) -> ResolvedCall:
        target_name = call.get("target_name", "")
        call_line = call.get("line_number", 1)
        raw_call_type = call.get("call_type", "direct")

        # Strip syntax prefixes ($this->, this->, this., self.)
        clean_target = (
            target_name.removeprefix("$this->")
            .removeprefix("this->")
            .removeprefix("this.")
            .removeprefix("self.")
        )
        base_method = clean_target.split(".")[-1].split("->")[-1].split("::")[-1]

        # 1. Check if caller_symbol is an indirect callback / listener invocation
        if raw_call_type == "indirect" or any(kw in target_name.lower() for kw in ("callback", "listener", "handler", "on_event")):
            return ResolvedCall(
                caller_file=caller_file,
                caller_symbol=caller_symbol,
                target_name=target_name,
                call_line=call_line,
                resolution_type="indirect",
                evidence=f"Indirect invocation via callback/handler '{target_name}' at line {call_line}",
            )

        # 2. Check SAME FILE symbols first
        same_file_syms = self._symbols_by_file.get(caller_file, [])
        for entry in same_file_syms:
            if entry.name == clean_target or entry.name == base_method or entry.name.endswith(f".{base_method}"):
                return ResolvedCall(
                    caller_file=caller_file,
                    caller_symbol=caller_symbol,
                    target_name=target_name,
                    call_line=call_line,
                    target_file=entry.file_path,
                    target_line=entry.start_line,
                    target_symbol=entry.name,
                    resolution_type="direct",
                    evidence=f"Direct call to co-located symbol '{entry.name}' in {caller_file}:{entry.start_line}",
                )

        # 3. Check IMPORTED modules/files (Direct Cross-File)
        imports = self._imports_by_file.get(caller_file, [])
        for imp in imports:
            imp_norm = imp.replace("\\", "/").lower()
            imp_stem = Path(imp_norm).stem
            # Check candidate files matching import path or stem
            for f_path, file_entries in self._symbols_by_file.items():
                if f_path == caller_file:
                    continue
                f_norm = f_path.replace("\\", "/").lower()
                f_stem = Path(f_norm).stem
                if (imp_stem and imp_stem == f_stem) or (imp_norm in f_norm):
                    for entry in file_entries:
                        if entry.name == clean_target or entry.name == base_method or entry.name.endswith(f".{base_method}"):
                            return ResolvedCall(
                                caller_file=caller_file,
                                caller_symbol=caller_symbol,
                                target_name=target_name,
                                call_line=call_line,
                                target_file=entry.file_path,
                                target_line=entry.start_line,
                                target_symbol=entry.name,
                                resolution_type="direct",
                                evidence=f"Direct call via import '{imp}' to '{entry.name}' in {entry.file_path}:{entry.start_line}",
                            )

        # 4. Check GLOBAL repository symbol match (Inferred Cross-File)
        global_matches = self._symbols_by_name.get(clean_target) or self._symbols_by_name.get(base_method) or []
        # Filter out caller's own symbol
        candidates = [m for m in global_matches if not (m.file_path == caller_file and m.name == caller_symbol)]
        if candidates:
            best = candidates[0]
            return ResolvedCall(
                caller_file=caller_file,
                caller_symbol=caller_symbol,
                target_name=target_name,
                call_line=call_line,
                target_file=best.file_path,
                target_line=best.start_line,
                target_symbol=best.name,
                resolution_type="inferred",
                evidence=f"Inferred relationship to global symbol '{best.name}' in {best.file_path}:{best.start_line}",
            )

        # 5. External library or unresolved
        return ResolvedCall(
            caller_file=caller_file,
            caller_symbol=caller_symbol,
            target_name=target_name,
            call_line=call_line,
            resolution_type="unresolved",
            evidence=f"Unresolved external or standard library call '{target_name}'",
        )

    def generate_repository_call_graph(self) -> Dict[str, Any]:
        """Generate structured nodes and edges representing the multi-hop call graph."""
        nodes: List[Dict[str, Any]] = []
        edges: List[Dict[str, Any]] = []
        seen_edges = set()

        stats = {
            "total_calls": 0,
            "direct_calls": 0,
            "indirect_calls": 0,
            "inferred_calls": 0,
            "unresolved_calls": 0,
        }

        # Build nodes from all indexed symbols
        for f_path, entries in self._symbols_by_file.items():
            for sym in entries:
                nodes.append({
                    "id": f"{f_path}::{sym.name}",
                    "file_path": f_path,
                    "symbol_name": sym.name,
                    "symbol_type": sym.symbol_type,
                    "line": sym.start_line,
                    "signature": sym.signature,
                })

        # Resolve calls for each file
        for f_path, pf in self._file_results.items():
            for sym in pf.symbols:
                for call in sym.calls:
                    stats["total_calls"] += 1
                    resolved = self.resolve_call(f_path, sym.name, call)

                    if resolved.resolution_type == "direct":
                        stats["direct_calls"] += 1
                    elif resolved.resolution_type == "indirect":
                        stats["indirect_calls"] += 1
                    elif resolved.resolution_type == "inferred":
                        stats["inferred_calls"] += 1
                    else:
                        stats["unresolved_calls"] += 1

                    if resolved.target_file and resolved.target_symbol:
                        src_id = f"{f_path}::{sym.name}"
                        dst_id = f"{resolved.target_file}::{resolved.target_symbol}"
                        edge_key = (src_id, dst_id, resolved.resolution_type)

                        if edge_key not in seen_edges and src_id != dst_id:
                            seen_edges.add(edge_key)
                            edges.append({
                                "source": src_id,
                                "target": dst_id,
                                "caller_file": f_path,
                                "target_file": resolved.target_file,
                                "call_name": resolved.target_name,
                                "call_line": resolved.call_line,
                                "resolution_type": resolved.resolution_type,
                                "evidence": resolved.evidence,
                            })

        return {
            "nodes": nodes,
            "edges": edges,
            "stats": stats,
        }


# Global resolver singleton
symbol_resolver = CrossFileSymbolResolver()
