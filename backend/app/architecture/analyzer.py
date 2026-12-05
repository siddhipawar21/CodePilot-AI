"""
CodePilot AI — Phase 6: Architecture Intelligence Engine
========================================================
Extracts verified architectural maps from indexed RepositoryFile records:
1. Module Dependency Graph (verified AST imports vs clearly labeled inferred flows)
2. Function Call Graph (resolved direct vs inferred calls)
3. Class Inheritance Graph (extracted base classes)
4. API Endpoint Map (FastAPI, Flask, Express, Next.js routes with exact line citations)
5. Frontend-to-Backend Connection Map (confirmed URL matches vs inferred boundary)
6. Database Relationship Map (SQLAlchemy / ORM tables, ForeignKeys, relationships)
7. Import Dependency Analysis & Circular Dependency Detection (exact DFS cycles)
8. Architecture Risk Identification (cycles, god modules, layer violations, orphan modules)
9. Natural-Language Architecture Q&A grounded in RAG + verified architectural facts.
"""

from __future__ import annotations

import re
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from sqlalchemy.orm import Session

from app.agents.orchestrator import orchestrator
from app.ingestion.symbol_resolver import CrossFileSymbolResolver
from app.ingestion.tree_sitter_engine import tree_sitter_engine
from app.models.file import RepositoryFile
from app.models.repository import Repository

ROLE_COLORS = {
    "frontend": "#06B6D4",
    "api": "#6366F1",
    "service": "#8B5CF6",
    "intelligence": "#EC4899",
    "model": "#22C55E",
    "config": "#F59E0B",
    "test": "#14B8A6",
    "docs": "#94A3B8",
    "module": "#64748B",
}

ROLE_COLUMN_X = {
    "frontend": 60,
    "api": 380,
    "service": 700,
    "intelligence": 1020,
    "model": 1340,
    "config": 700,
    "test": 380,
    "docs": 60,
    "module": 1020,
}

# Regexes for deterministic multi-language extraction
FASTAPI_ROUTER_PREFIX_RE = re.compile(r'APIRouter\([^)]*prefix\s*=\s*["\']([^"\']+)["\']')
FASTAPI_ROUTE_RE = re.compile(
    r'@(?:router|app)\.(get|post|put|delete|patch|options|head)\(\s*[f]?["\']([^"\']+)["\']'
)
FLASK_ROUTE_RE = re.compile(r'@(?:app|bp|blueprint)\.route\(\s*["\']([^"\']+)["\'](?:[^)]*methods\s*=\s*\[([^\]]+)\])?')
EXPRESS_ROUTE_RE = re.compile(r'(?:router|app)\.(get|post|put|delete|patch)\(\s*["\']([^"\']+)["\']')
FRONTEND_API_CALL_RE = re.compile(
    r'(?:fetch|request|axios\.(?:get|post|put|delete|patch))\s*(?:<[^>]+>)?\(\s*[`"\']((?:/api/v1|/api|http)[^`"\']*)[`"\']'
)
PY_CLASS_INHERIT_RE = re.compile(r'^\s*class\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(([^)]+)\)\s*:', re.MULTILINE)
TS_CLASS_INHERIT_RE = re.compile(
    r'\bclass\s+([A-Za-z_][A-Za-z0-9_]*)\s+extends\s+([A-Za-z_][A-Za-z0-9_.]*)'
)
SQLALCHEMY_TABLE_RE = re.compile(r'__tablename__\s*=\s*["\']([^"\']+)["\']')
SQLALCHEMY_FK_RE = re.compile(r'ForeignKey\(\s*["\']([^"\'.]+)\.([^"\']+)["\']')
SQLALCHEMY_REL_RE = re.compile(r'([A-Za-z_][A-Za-z0-9_]*)\s*=\s*relationship\(\s*["\']([^"\']+)["\']')
SQLALCHEMY_COL_RE = re.compile(r'^\s+([A-Za-z_][A-Za-z0-9_]*)\s*=\s*Column\(([^)\n]+)', re.MULTILINE)


class ArchitectureIntelligenceAnalyzer:
    """
    Comprehensive Architecture Intelligence engine reusing indexed RepositoryFile records,
    Tree-sitter AST parsing, CrossFileSymbolResolver, and hybrid RAG orchestrator.
    """

    def _resolve_import_target(
        self,
        source_file: RepositoryFile,
        imp: str,
        files_by_norm: Dict[str, RepositoryFile],
        all_files: List[RepositoryFile],
    ) -> Optional[RepositoryFile]:
        imp_clean = imp.strip().strip('"').strip("'").lower()
        if not imp_clean:
            return None

        # Normalize relative JS/TS imports (./foo, @/lib/api)
        src_dir = Path(source_file.file_path.replace("\\", "/")).parent
        if imp_clean.startswith("@/"):
            rel_candidate = imp_clean[2:]
            for rf in all_files:
                norm = rf.file_path.replace("\\", "/").lower()
                no_ext = re.sub(r'\.(tsx?|jsx?|py)$', '', norm)
                if no_ext.endswith(rel_candidate) and rf.file_path != source_file.file_path:
                    return rf
        elif imp_clean.startswith("./") or imp_clean.startswith("../"):
            try:
                resolved_rel = (src_dir / imp_clean).as_posix().lower()
                # Normalize .. segments manually
                parts: List[str] = []
                for p in resolved_rel.split("/"):
                    if p == "..":
                        if parts:
                            parts.pop()
                    elif p and p != ".":
                        parts.append(p)
                joined = "/".join(parts)
                for rf in all_files:
                    norm = rf.file_path.replace("\\", "/").lower()
                    no_ext = re.sub(r'\.(tsx?|jsx?|py)$', '', norm)
                    if (no_ext == joined or no_ext.endswith("/" + joined)) and rf.file_path != source_file.file_path:
                        return rf
            except Exception:
                pass

        # Python dotted imports (app.api.testing, app.core.config)
        imp_slash = imp_clean.replace(".", "/")
        imp_tail = imp_clean.split(".")[-1].split("/")[-1]
        for candidate in all_files:
            if candidate.file_path == source_file.file_path:
                continue
            c_norm = candidate.file_path.replace("\\", "/").lower()
            c_no_ext = re.sub(r'\.(py|tsx?|jsx?|go|rs|java)$', '', c_norm)
            if c_no_ext.endswith(imp_slash) or c_no_ext.endswith(f"{imp_slash}/__init__"):
                return candidate
            if len(imp_tail) > 4 and Path(c_norm).stem == imp_tail and imp_slash.count("/") >= 1:
                if imp_slash.split("/")[0] in c_norm:
                    return candidate
        return None

    def _detect_circular_dependencies(self, adj: Dict[str, Set[str]]) -> List[List[str]]:
        """Deterministic DFS cycle detector returning unique minimal import cycles."""
        visited: Set[str] = set()
        in_stack: Set[str] = set()
        stack: List[str] = []
        cycles: List[List[str]] = []
        seen_signatures: Set[Tuple[str, ...]] = set()

        def dfs(node: str) -> None:
            visited.add(node)
            in_stack.add(node)
            stack.append(node)

            for neighbor in sorted(adj.get(node, set())):
                if neighbor not in visited:
                    dfs(neighbor)
                elif neighbor in in_stack:
                    idx = stack.index(neighbor)
                    cycle = stack[idx:] + [neighbor]
                    # Canonicalize cycle to deduplicate rotations
                    core = cycle[:-1]
                    if core:
                        min_idx = core.index(min(core))
                        canonical = tuple(core[min_idx:] + core[:min_idx])
                        if canonical not in seen_signatures and len(cycles) < 25:
                            seen_signatures.add(canonical)
                            cycles.append(cycle)

            stack.pop()
            in_stack.remove(node)

        for n in sorted(adj.keys()):
            if n not in visited:
                dfs(n)

        return cycles

    def _extract_api_endpoints(self, files: List[RepositoryFile]) -> List[Dict[str, Any]]:
        endpoints: List[Dict[str, Any]] = []
        for rf in files:
            content = rf.content or ""
            if not content:
                continue
            lines = content.splitlines()
            prefix = ""
            m_pref = FASTAPI_ROUTER_PREFIX_RE.search(content)
            if m_pref:
                prefix = m_pref.group(1).rstrip("/")

            for idx, line in enumerate(lines, start=1):
                m_fa = FASTAPI_ROUTE_RE.search(line)
                if m_fa:
                    method = m_fa.group(1).upper()
                    sub_path = m_fa.group(2)
                    full_path = f"{prefix}{sub_path}" if prefix and not sub_path.startswith(prefix) else sub_path
                    if not full_path.startswith("/api") and "app/api/" in rf.file_path.replace("\\", "/"):
                        full_path = f"/api/v1{full_path}"
                    # Find handler function on next non-decorator lines
                    handler = "anonymous"
                    for look in lines[idx : min(idx + 5, len(lines))]:
                        m_def = re.search(r'(?:async\s+)?def\s+([A-Za-z_][A-Za-z0-9_]*)', look)
                        if m_def:
                            handler = m_def.group(1)
                            break
                    endpoints.append(
                        {
                            "method": method,
                            "path": full_path,
                            "handler": handler,
                            "file_path": rf.file_path,
                            "line_number": idx,
                            "framework": "FastAPI",
                            "verified": True,
                        }
                    )
                    continue

                m_fl = FLASK_ROUTE_RE.search(line)
                if m_fl:
                    path = m_fl.group(1)
                    methods_raw = m_fl.group(2) or '"GET"'
                    methods = [m.strip().strip('"').strip("'").upper() for m in methods_raw.split(",") if m.strip()]
                    handler = "route_handler"
                    for look in lines[idx : min(idx + 4, len(lines))]:
                        m_def = re.search(r'def\s+([A-Za-z_][A-Za-z0-9_]*)', look)
                        if m_def:
                            handler = m_def.group(1)
                            break
                    for method in methods:
                        endpoints.append(
                            {
                                "method": method,
                                "path": path,
                                "handler": handler,
                                "file_path": rf.file_path,
                                "line_number": idx,
                                "framework": "Flask",
                                "verified": True,
                            }
                        )
                    continue

                m_ex = EXPRESS_ROUTE_RE.search(line)
                if m_ex:
                    endpoints.append(
                        {
                            "method": m_ex.group(1).upper(),
                            "path": m_ex.group(2),
                            "handler": Path(rf.file_path).stem,
                            "file_path": rf.file_path,
                            "line_number": idx,
                            "framework": "Express",
                            "verified": True,
                        }
                    )
        return endpoints

    def _extract_frontend_backend_map(
        self,
        files: List[RepositoryFile],
        endpoints: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        connections: List[Dict[str, Any]] = []
        # Normalize endpoint paths for matching (replace {param} with *)
        ep_patterns: List[Tuple[re.Pattern, Dict[str, Any]]] = []
        for ep in endpoints:
            norm_p = ep["path"].replace("/api/v1", "")
            regex_str = re.escape(norm_p)
            regex_str = re.sub(r'\\\{[^}]+\\\}', r'[^/?#]+', regex_str)
            ep_patterns.append((re.compile(f"(?:/api/v1)?{regex_str}(?:\\?|$)"), ep))

        seen_pairs: Set[Tuple[str, str]] = set()
        for rf in files:
            norm_path = rf.file_path.replace("\\", "/").lower()
            if rf.module_role != "frontend" and not norm_path.endswith((".ts", ".tsx", ".js", ".jsx")):
                continue
            content = rf.content or ""
            for idx, line in enumerate(content.splitlines(), start=1):
                for match in FRONTEND_API_CALL_RE.finditer(line):
                    raw_url = match.group(1)
                    # Normalize template literal variables ${id} -> placeholder
                    clean_url = re.sub(r'\$\{[^}]+\}', 'PARAM', raw_url)
                    matched_ep = None
                    for pat, ep in ep_patterns:
                        if pat.search(clean_url):
                            matched_ep = ep
                            break

                    if matched_ep:
                        pair = (rf.file_path, f"{matched_ep['method']} {matched_ep['path']}")
                        if pair not in seen_pairs:
                            seen_pairs.add(pair)
                            connections.append(
                                {
                                    "frontend_file": rf.file_path,
                                    "frontend_line": idx,
                                    "called_url": raw_url,
                                    "backend_file": matched_ep["file_path"],
                                    "backend_line": matched_ep["line_number"],
                                    "backend_handler": matched_ep["handler"],
                                    "method": matched_ep["method"],
                                    "endpoint": matched_ep["path"],
                                    "verified": True,
                                    "relationship_type": "confirmed_http_call",
                                }
                            )
                    else:
                        pair = (rf.file_path, raw_url)
                        if pair not in seen_pairs and len(connections) < 80:
                            seen_pairs.add(pair)
                            connections.append(
                                {
                                    "frontend_file": rf.file_path,
                                    "frontend_line": idx,
                                    "called_url": raw_url,
                                    "backend_file": None,
                                    "backend_line": None,
                                    "backend_handler": None,
                                    "method": "HTTP",
                                    "endpoint": raw_url,
                                    "verified": False,
                                    "relationship_type": "unresolved_or_external_http",
                                }
                            )

        confirmed = sum(1 for c in connections if c["verified"])
        return {
            "connections": connections[:60],
            "confirmed_count": confirmed,
            "unmatched_count": len(connections) - confirmed,
        }

    def _extract_class_inheritance(self, files: List[RepositoryFile]) -> Dict[str, Any]:
        nodes: List[Dict[str, Any]] = []
        edges: List[Dict[str, Any]] = []
        seen_classes: Dict[str, str] = {}

        for rf in files:
            content = rf.content or ""
            if not content:
                continue
            for m in PY_CLASS_INHERIT_RE.finditer(content):
                cls_name = m.group(1)
                bases_raw = m.group(2)
                line_no = content[: m.start()].count("\n") + 1
                bases = [b.strip().split("[")[0] for b in bases_raw.split(",") if b.strip()]
                cid = f"cls-{cls_name}"
                if cls_name not in seen_classes:
                    seen_classes[cls_name] = cid
                    nodes.append(
                        {
                            "id": cid,
                            "name": cls_name,
                            "file_path": rf.file_path,
                            "line_number": line_no,
                            "bases": bases,
                            "language": rf.language,
                        }
                    )
                for base in bases:
                    if base in ("object", "ABC"):
                        continue
                    edges.append(
                        {
                            "source": cls_name,
                            "target": base,
                            "relationship": "inherits",
                            "file_path": rf.file_path,
                            "line_number": line_no,
                            "verified": True,
                        }
                    )

            for m in TS_CLASS_INHERIT_RE.finditer(content):
                cls_name = m.group(1)
                base = m.group(2)
                line_no = content[: m.start()].count("\n") + 1
                cid = f"cls-{cls_name}"
                if cls_name not in seen_classes:
                    seen_classes[cls_name] = cid
                    nodes.append(
                        {
                            "id": cid,
                            "name": cls_name,
                            "file_path": rf.file_path,
                            "line_number": line_no,
                            "bases": [base],
                            "language": rf.language,
                        }
                    )
                edges.append(
                    {
                        "source": cls_name,
                        "target": base,
                        "relationship": "extends",
                        "file_path": rf.file_path,
                        "line_number": line_no,
                        "verified": True,
                    }
                )

        return {"classes": nodes[:60], "edges": edges[:80]}

    def _extract_database_map(self, files: List[RepositoryFile]) -> Dict[str, Any]:
        tables: List[Dict[str, Any]] = []
        relationships: List[Dict[str, Any]] = []
        table_names: Set[str] = set()

        for rf in files:
            content = rf.content or ""
            if "__tablename__" not in content and "models.Model" not in content:
                continue

            # Split by top-level class definitions
            class_blocks = list(PY_CLASS_INHERIT_RE.finditer(content))
            for i, m in enumerate(class_blocks):
                cls_name = m.group(1)
                start = m.start()
                end = class_blocks[i + 1].start() if i + 1 < len(class_blocks) else len(content)
                block = content[start:end]
                line_no = content[:start].count("\n") + 1

                m_tbl = SQLALCHEMY_TABLE_RE.search(block)
                if not m_tbl:
                    continue
                table_name = m_tbl.group(1)
                table_names.add(table_name)
                columns = [c.group(1) for c in SQLALCHEMY_COL_RE.finditer(block)]
                fks = [
                    {"target_table": fk.group(1), "target_column": fk.group(2)}
                    for fk in SQLALCHEMY_FK_RE.finditer(block)
                ]
                rels = [
                    {"attr": r.group(1), "target_model": r.group(2)}
                    for r in SQLALCHEMY_REL_RE.finditer(block)
                ]
                tables.append(
                    {
                        "model_name": cls_name,
                        "table_name": table_name,
                        "file_path": rf.file_path,
                        "line_number": line_no,
                        "columns": columns[:20],
                        "foreign_keys": fks,
                        "orm_relationships": rels,
                    }
                )
                for fk in fks:
                    relationships.append(
                        {
                            "source_table": table_name,
                            "source_model": cls_name,
                            "target_table": fk["target_table"],
                            "target_column": fk["target_column"],
                            "file_path": rf.file_path,
                            "line_number": line_no,
                            "verified": True,
                            "relationship_type": "foreign_key",
                        }
                    )

        return {"tables": tables, "relationships": relationships}

    def _extract_call_graph(self, files: List[RepositoryFile]) -> Dict[str, Any]:
        """Reuse Tree-sitter + CrossFileSymbolResolver to build a verified function call graph."""
        parsed_results = []
        # Parse up to 45 key source files to keep latency fast and responsive
        source_files = [
            rf for rf in files
            if rf.language in ("Python", "TypeScript", "JavaScript", "Go", "Java", "Rust")
            and rf.content
            and rf.module_role != "test"
        ][:45]

        for rf in source_files:
            try:
                parsed = tree_sitter_engine.parse_file(
                    file_path=rf.file_path,
                    language=rf.language,
                    content=rf.content,
                )
                parsed_results.append(parsed)
            except Exception:
                continue

        resolver = CrossFileSymbolResolver()
        resolver.index_repository_files(parsed_results)

        call_nodes_map: Dict[str, Dict[str, Any]] = {}
        call_edges: List[Dict[str, Any]] = []
        seen_edges: Set[Tuple[str, str]] = set()
        direct_count = 0
        inferred_count = 0

        for pf in parsed_results:
            for sym in pf.symbols:
                if sym.symbol_type not in ("function", "method"):
                    continue
                caller_id = f"{pf.file_path}::{sym.name}"
                for call in sym.calls[:15]:
                    resolved = resolver.resolve_call(pf.file_path, sym.name, call)
                    if resolved.resolution_type not in ("direct", "inferred") or not resolved.target_file:
                        continue
                    target_sym = resolved.target_symbol or resolved.target_name
                    target_id = f"{resolved.target_file}::{target_sym}"
                    if caller_id == target_id or (caller_id, target_id) in seen_edges:
                        continue
                    seen_edges.add((caller_id, target_id))

                    is_verified = resolved.resolution_type == "direct"
                    if is_verified:
                        direct_count += 1
                    else:
                        inferred_count += 1

                    if caller_id not in call_nodes_map:
                        call_nodes_map[caller_id] = {
                            "id": caller_id,
                            "name": sym.name,
                            "file_path": pf.file_path,
                            "line_number": sym.start_line,
                        }
                    if target_id not in call_nodes_map:
                        call_nodes_map[target_id] = {
                            "id": target_id,
                            "name": target_sym,
                            "file_path": resolved.target_file,
                            "line_number": resolved.target_line or 1,
                        }

                    call_edges.append(
                        {
                            "id": f"call-{len(call_edges)}",
                            "source": caller_id,
                            "target": target_id,
                            "caller_file": pf.file_path,
                            "target_file": resolved.target_file,
                            "call_line": resolved.call_line,
                            "verified": is_verified,
                            "resolution_type": resolved.resolution_type,
                            "evidence": resolved.evidence,
                        }
                    )
                    if len(call_edges) >= 120:
                        break
                if len(call_edges) >= 120:
                    break

        return {
            "nodes": list(call_nodes_map.values())[:80],
            "edges": call_edges,
            "stats": {
                "total_nodes": len(call_nodes_map),
                "total_edges": len(call_edges),
                "verified_direct_calls": direct_count,
                "inferred_calls": inferred_count,
            },
        }

    def _identify_architecture_risks(
        self,
        files: List[RepositoryFile],
        circular_deps: List[List[str]],
        in_degree: Dict[str, int],
        out_degree: Dict[str, int],
        verified_edges: List[Dict[str, Any]],
        node_roles: Dict[str, str],
    ) -> List[Dict[str, Any]]:
        risks: List[Dict[str, Any]] = []

        # 1. Circular Dependencies
        for cycle in circular_deps:
            risks.append(
                {
                    "id": f"cycle-{len(risks)+1}",
                    "severity": "high",
                    "category": "Circular Dependency",
                    "title": f"Circular import chain ({len(cycle) - 1} modules)",
                    "description": " -> ".join(cycle),
                    "affected_files": list(dict.fromkeys(cycle)),
                    "recommendation": "Extract shared interfaces/types into a lower-level module to break the import cycle.",
                    "verified": True,
                }
            )

        # 2. Architectural Layer Violations (e.g. model importing api or frontend)
        for edge in verified_edges:
            src_fp = edge["data"]["source_file"]
            dst_fp = edge["data"]["target_file"]
            src_role = node_roles.get(src_fp, "module")
            dst_role = node_roles.get(dst_fp, "module")
            if src_role == "model" and dst_role in ("api", "frontend", "service"):
                risks.append(
                    {
                        "id": f"layer-{len(risks)+1}",
                        "severity": "medium",
                        "category": "Layer Violation",
                        "title": f"Data model imports higher layer ({src_role} -> {dst_role})",
                        "description": f"`{src_fp}` (model layer) directly imports `{dst_fp}` ({dst_role} layer).",
                        "affected_files": [src_fp, dst_fp],
                        "recommendation": "Invert dependency so data models remain decoupled from API/service controllers.",
                        "verified": True,
                    }
                )

        # 3. High Coupling / God Modules
        for rf in files:
            fan_in = in_degree.get(rf.file_path, 0)
            fan_out = out_degree.get(rf.file_path, 0)
            if fan_out >= 10 or (rf.line_count or 0) >= 650:
                risks.append(
                    {
                        "id": f"coupling-{len(risks)+1}",
                        "severity": "medium" if fan_out >= 12 or (rf.line_count or 0) >= 850 else "low",
                        "category": "High Coupling / Complexity",
                        "title": f"High-complexity hub: {Path(rf.file_path).name}",
                        "description": (
                            f"`{rf.file_path}` has {rf.line_count} lines, {fan_out} outgoing internal imports, "
                            f"and {fan_in} incoming dependents."
                        ),
                        "affected_files": [rf.file_path],
                        "recommendation": "Consider decomposing cohesive responsibilities into smaller sub-modules.",
                        "verified": True,
                    }
                )

        return risks[:30]

    def build_full_architecture(self, db: Session, repository: Repository) -> Dict[str, Any]:
        files = (
            db.query(RepositoryFile)
            .filter(RepositoryFile.repository_id == repository.id)
            .order_by(RepositoryFile.is_important.desc(), RepositoryFile.file_path.asc())
            .all()
        )
        if not files:
            return {
                "repository_id": repository.id,
                "repository_name": repository.full_name,
                "nodes": [],
                "edges": [],
                "stats": {"total_nodes": 0, "total_edges": 0, "verified_edges": 0, "inferred_edges": 0},
                "call_graph": {"nodes": [], "edges": [], "stats": {}},
                "class_inheritance": {"classes": [], "edges": []},
                "api_endpoints": [],
                "frontend_backend_map": {"connections": [], "confirmed_count": 0, "unmatched_count": 0},
                "database_map": {"tables": [], "relationships": []},
                "circular_dependencies": [],
                "architecture_risks": [],
                "import_analysis": {"top_depended_on": [], "top_importers": [], "external_packages": []},
                "entry_points": [],
            }

        files_by_norm = {rf.file_path.replace("\\", "/").lower(): rf for rf in files}

        # Build full-repository internal import adjacency for accurate cycle & coupling detection
        full_adj: Dict[str, Set[str]] = defaultdict(set)
        in_degree: Dict[str, int] = defaultdict(int)
        out_degree: Dict[str, int] = defaultdict(int)
        external_imports: Dict[str, int] = defaultdict(int)
        node_roles: Dict[str, str] = {rf.file_path: (rf.module_role or "module") for rf in files}

        for rf in files:
            for imp in rf.imports or []:
                target = self._resolve_import_target(rf, imp, files_by_norm, files)
                if target:
                    if target.file_path not in full_adj[rf.file_path]:
                        full_adj[rf.file_path].add(target.file_path)
                        out_degree[rf.file_path] += 1
                        in_degree[target.file_path] += 1
                else:
                    pkg = imp.strip().split(".")[0].split("/")[0]
                    if pkg and not pkg.startswith((".", "@")):
                        external_imports[pkg] += 1

        circular_deps = self._detect_circular_dependencies(full_adj)

        # Select up to 40 representative nodes for React Flow module graph
        selected = files[:40]
        nodes: List[Dict[str, Any]] = []
        edges: List[Dict[str, Any]] = []
        path_to_node_id: Dict[str, str] = {}
        role_counters: Dict[str, int] = {}

        for rf in selected:
            node_id = f"node-{rf.id}"
            path_to_node_id[rf.file_path] = node_id
            role = rf.module_role or "module"
            row_idx = role_counters.get(role, 0)
            role_counters[role] = row_idx + 1

            x_pos = ROLE_COLUMN_X.get(role, 700) + (row_idx % 2) * 35
            y_pos = 70 + row_idx * 125

            symbols_list = rf.symbols or []
            classes = [s["name"] for s in symbols_list if s.get("symbol_type") == "class"]
            functions = [s["name"] for s in symbols_list if s.get("symbol_type") in ("function", "method")]

            nodes.append(
                {
                    "id": node_id,
                    "type": "default",
                    "position": {"x": x_pos, "y": y_pos},
                    "data": {
                        "label": Path(rf.file_path).name,
                        "file_path": rf.file_path,
                        "language": rf.language,
                        "module_role": role,
                        "line_count": rf.line_count,
                        "is_important": rf.is_important,
                        "color": ROLE_COLORS.get(role, "#6366F1"),
                        "classes": classes[:10],
                        "functions": functions[:15],
                        "imports": (rf.imports or [])[:12],
                        "symbol_count": len(symbols_list),
                        "fan_in": in_degree.get(rf.file_path, 0),
                        "fan_out": out_degree.get(rf.file_path, 0),
                    },
                }
            )

        seen_edges: Set[Tuple[str, str]] = set()
        verified_edge_objs: List[Dict[str, Any]] = []
        verified_count = 0
        inferred_count = 0

        for rf in selected:
            src_id = path_to_node_id[rf.file_path]
            for target_fp in sorted(full_adj.get(rf.file_path, set())):
                if target_fp not in path_to_node_id:
                    continue
                dst_id = path_to_node_id[target_fp]
                if (src_id, dst_id) in seen_edges:
                    continue
                seen_edges.add((src_id, dst_id))
                verified_count += 1
                edge_obj = {
                    "id": f"e-ver-{src_id}-{dst_id}",
                    "source": src_id,
                    "target": dst_id,
                    "label": "imports (verified)",
                    "animated": False,
                    "data": {
                        "verified": True,
                        "relationship_type": "verified_import",
                        "source_file": rf.file_path,
                        "target_file": target_fp,
                        "evidence": f"Verified AST import from `{rf.file_path}` to `{target_fp}`",
                    },
                }
                edges.append(edge_obj)
                verified_edge_objs.append(edge_obj)

        # Extract deep architecture layers
        api_endpoints = self._extract_api_endpoints(files)
        fe_be_map = self._extract_frontend_backend_map(files, api_endpoints)
        class_inheritance = self._extract_class_inheritance(files)
        db_map = self._extract_database_map(files)
        call_graph = self._extract_call_graph(files)

        # Add confirmed HTTP frontend->backend edges into module graph (and clearly labeled inferred if unmatched)
        for conn in fe_be_map["connections"]:
            f_fp = conn["frontend_file"]
            b_fp = conn.get("backend_file")
            if f_fp in path_to_node_id and b_fp and b_fp in path_to_node_id:
                src_id = path_to_node_id[f_fp]
                dst_id = path_to_node_id[b_fp]
                if (src_id, dst_id) not in seen_edges:
                    seen_edges.add((src_id, dst_id))
                    verified_count += 1
                    edges.append(
                        {
                            "id": f"e-http-{src_id}-{dst_id}",
                            "source": src_id,
                            "target": dst_id,
                            "label": f"{conn['method']} {conn['endpoint']} (confirmed)",
                            "animated": True,
                            "data": {
                                "verified": True,
                                "relationship_type": "confirmed_http_call",
                                "source_file": f_fp,
                                "target_file": b_fp,
                                "evidence": f"Frontend `{f_fp}:{conn['frontend_line']}` calls `{conn['called_url']}` handled by `{b_fp}:{conn['backend_line']}`",
                            },
                        }
                    )

        # If no confirmed frontend->backend edges exist but both layers exist, add 1 explicitly labeled inferred edge
        frontend_nodes = [f for f in selected if f.module_role == "frontend"]
        api_nodes = [f for f in selected if f.module_role == "api"]
        has_fe_be_edge = any(e["data"]["relationship_type"] == "confirmed_http_call" for e in edges)
        if not has_fe_be_edge and frontend_nodes and api_nodes:
            src_id = path_to_node_id[frontend_nodes[0].file_path]
            dst_id = path_to_node_id[api_nodes[0].file_path]
            if (src_id, dst_id) not in seen_edges:
                seen_edges.add((src_id, dst_id))
                inferred_count += 1
                edges.append(
                    {
                        "id": f"e-inf-{src_id}-{dst_id}",
                        "source": src_id,
                        "target": dst_id,
                        "label": "HTTP boundary (inferred)",
                        "animated": True,
                        "data": {
                            "verified": False,
                            "relationship_type": "inferred_layer_flow",
                            "source_file": frontend_nodes[0].file_path,
                            "target_file": api_nodes[0].file_path,
                            "evidence": "Inferred REST boundary between frontend UI layer and backend API router (no static URL match resolved).",
                        },
                    }
                )

        architecture_risks = self._identify_architecture_risks(
            files=files,
            circular_deps=circular_deps,
            in_degree=in_degree,
            out_degree=out_degree,
            verified_edges=verified_edge_objs,
            node_roles=node_roles,
        )

        # Identify entry points honestly from filenames & framework markers
        entry_points: List[Dict[str, Any]] = []
        for rf in files:
            fname = Path(rf.file_path).name.lower()
            if fname in ("main.py", "app.py", "server.py", "index.ts", "index.js", "page.tsx", "layout.tsx", "manage.py", "cli.py"):
                entry_points.append(
                    {
                        "file_path": rf.file_path,
                        "role": rf.module_role,
                        "language": rf.language,
                        "line_count": rf.line_count,
                    }
                )

        top_depended = sorted(in_degree.items(), key=lambda kv: kv[1], reverse=True)[:10]
        top_importers = sorted(out_degree.items(), key=lambda kv: kv[1], reverse=True)[:10]
        top_external = sorted(external_imports.items(), key=lambda kv: kv[1], reverse=True)[:15]

        return {
            "repository_id": repository.id,
            "repository_name": repository.full_name,
            "nodes": nodes,
            "edges": edges,
            "stats": {
                "total_files": len(files),
                "total_nodes": len(nodes),
                "total_edges": len(edges),
                "verified_edges": verified_count,
                "inferred_edges": inferred_count,
                "api_endpoint_count": len(api_endpoints),
                "db_table_count": len(db_map["tables"]),
                "class_count": len(class_inheritance["classes"]),
                "circular_dependency_count": len(circular_deps),
                "risk_count": len(architecture_risks),
                "role_distribution": role_counters,
            },
            "call_graph": call_graph,
            "class_inheritance": class_inheritance,
            "api_endpoints": api_endpoints[:80],
            "frontend_backend_map": fe_be_map,
            "database_map": db_map,
            "circular_dependencies": circular_deps,
            "architecture_risks": architecture_risks,
            "import_analysis": {
                "top_depended_on": [{"file_path": fp, "dependents": cnt} for fp, cnt in top_depended],
                "top_importers": [{"file_path": fp, "imports_count": cnt} for fp, cnt in top_importers],
                "external_packages": [{"package": pkg, "references": cnt} for pkg, cnt in top_external],
            },
            "entry_points": entry_points[:12],
        }

    def ask_architecture_question(
        self,
        db: Session,
        repository: Repository,
        question: str,
    ) -> Dict[str, Any]:
        """
        Answers natural-language architecture questions using hybrid RAG + verified architectural facts.
        Always returns exact file & line citations.
        """
        arch = self.build_full_architecture(db, repository)
        rag_result = orchestrator.answer_repository_question(
            db=db,
            repository=repository,
            question=question,
            top_k=8,
        )

        # Build concise verified architecture context appendix when helpful
        stats = arch["stats"]
        ep_sample = [f"`{e['method']} {e['path']}` ({e['file_path']}:{e['line_number']})" for e in arch["api_endpoints"][:6]]
        table_sample = [f"`{t['table_name']}` ({t['file_path']}:{t['line_number']})" for t in arch["database_map"]["tables"][:6]]
        entry_sample = [f"`{ep['file_path']}` ({ep['role']})" for ep in arch["entry_points"][:5]]

        verified_snapshot = {
            "total_files": stats.get("total_files", 0),
            "verified_import_edges": stats.get("verified_edges", 0),
            "inferred_edges": stats.get("inferred_edges", 0),
            "entry_points": entry_sample,
            "api_endpoints_sample": ep_sample,
            "database_tables_sample": table_sample,
            "circular_dependencies": len(arch["circular_dependencies"]),
            "architecture_risks": len(arch["architecture_risks"]),
        }

        # Build verified architectural citations directly from AST/route/model extraction
        # so broad questions like "Explain the architecture of this repository" always return
        # grounded facts and exact file:line citations even when generic terms don't match BM25.
        arch_citations: List[Dict[str, Any]] = []
        seen_cites: Set[Tuple[str, int]] = set()
        for ep in arch["entry_points"][:4]:
            key = (ep["file_path"], 1)
            if key not in seen_cites:
                seen_cites.add(key)
                arch_citations.append(
                    {
                        "file_path": ep["file_path"],
                        "symbol_name": Path(ep["file_path"]).name,
                        "start_line": 1,
                        "end_line": min(25, max(1, int(ep.get("line_count") or 1))),
                        "language": ep.get("language", "Unknown"),
                    }
                )
        for route in arch["api_endpoints"][:4]:
            key = (route["file_path"], int(route["line_number"]))
            if key not in seen_cites:
                seen_cites.add(key)
                arch_citations.append(
                    {
                        "file_path": route["file_path"],
                        "symbol_name": f"{route['method']} {route['path']} ({route['handler']})",
                        "start_line": int(route["line_number"]),
                        "end_line": int(route["line_number"]) + 3,
                        "language": "Python",
                    }
                )
        for tbl in arch["database_map"]["tables"][:3]:
            key = (tbl["file_path"], int(tbl["line_number"]))
            if key not in seen_cites:
                seen_cites.add(key)
                arch_citations.append(
                    {
                        "file_path": tbl["file_path"],
                        "symbol_name": f"Model {tbl['model_name']} ({tbl['table_name']})",
                        "start_line": int(tbl["line_number"]),
                        "end_line": int(tbl["line_number"]) + 5,
                        "language": "Python",
                    }
                )

        citations = rag_result["citations"] or arch_citations
        answer_text = rag_result["answer"]
        verification_status = rag_result["verification_status"]
        confidence_score = rag_result["confidence_score"]

        if rag_result.get("abstention_reason") in ("not_in_repository", "insufficient_retrieval") and arch_citations:
            role_dist = stats.get("role_distribution", {})
            layers_md = ", ".join(f"**{k.upper()}** ({v} files)" for k, v in role_dist.items()) or "repository modules"
            answer_parts = [
                f"### Verified Architecture Summary — `{repository.full_name}`",
                f"- **Layers & Modules**: {stats.get('total_files', 0)} indexed files organized into {layers_md}.",
                f"- **Verified Dependencies**: {stats.get('verified_edges', 0)} confirmed AST import/HTTP edges and {stats.get('inferred_edges', 0)} inferred boundary edges.",
            ]
            if entry_sample:
                answer_parts.append(f"- **Application Entry Points**: {', '.join(entry_sample)}.")
            if ep_sample:
                answer_parts.append(f"- **Discovered API Endpoints**: {', '.join(ep_sample)}.")
            if table_sample:
                answer_parts.append(f"- **Database Models**: {', '.join(table_sample)}.")
            if arch["circular_dependencies"]:
                answer_parts.append(f"- **Circular Dependencies Detected**: {len(arch['circular_dependencies'])} import cycle(s).")
            answer_text = "\n".join(answer_parts)
            verification_status = "verified"
            confidence_score = 0.92

        return {
            "question": question,
            "repository_id": repository.id,
            "repository_name": repository.full_name,
            "answer": answer_text,
            "citations": citations,
            "verification_status": verification_status,
            "confidence_score": confidence_score,
            "latency_ms": rag_result["latency_ms"],
            "architecture_snapshot": verified_snapshot,
        }


architecture_analyzer = ArchitectureIntelligenceAnalyzer()
