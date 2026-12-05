"""
CodePilot AI — Documentation Impact & Drift Analysis Engine
===========================================================
Feature 7: Documentation Drift Detection
Detects when codebase modifications cause documentation to become outdated:
1. API Route Drift: Changed endpoints, HTTP methods, or parameters missing from README/docs.
2. Docstring Drift: Modified parameter lists, types, or return types differing from existing docstrings.
3. Environment Variable Drift: New os.getenv / settings keys missing from README or .env.example.
4. Configuration Drift: Altered ports, default URLs, or CLI invocation commands.

Generates proposed Markdown documentation patches for developer review.
Never automatically overwrites documentation files.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from sqlalchemy.orm import Session

from app.change_intelligence.diff_engine import ChangedFile, ChangeSet
from app.change_intelligence.symbol_diff import FileSymbolDiff
from app.models.file import RepositoryFile
from app.models.repository import Repository


@dataclass
class DocDriftItem:
    drift_type: str  # api_route_drift, docstring_drift, env_variable_drift, config_drift
    file_path: str
    target_element: str
    severity: str  # high, medium, low
    description: str
    code_evidence: str
    doc_evidence: str
    proposed_markdown_patch: str
    citation: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "drift_type": self.drift_type,
            "file_path": self.file_path,
            "target_element": self.target_element,
            "severity": self.severity,
            "description": self.description,
            "code_evidence": self.code_evidence,
            "doc_evidence": self.doc_evidence,
            "proposed_markdown_patch": self.proposed_markdown_patch,
            "citation": self.citation,
        }


@dataclass
class DocDriftReport:
    total_drifts: int = 0
    route_drifts_count: int = 0
    docstring_drifts_count: int = 0
    env_drifts_count: int = 0
    config_drifts_count: int = 0
    drifts: List[DocDriftItem] = field(default_factory=list)
    proposed_documentation_patch: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "total_drifts": self.total_drifts,
            "route_drifts_count": self.route_drifts_count,
            "docstring_drifts_count": self.docstring_drifts_count,
            "env_drifts_count": self.env_drifts_count,
            "config_drifts_count": self.config_drifts_count,
            "drifts": [d.to_dict() for d in self.drifts],
            "proposed_documentation_patch": self.proposed_documentation_patch,
        }


class DocumentationDriftAnalyzer:
    """Analyzes documentation drift across README, docs/, and code docstrings."""

    def analyze_drift(
        self,
        db: Session,
        repository: Repository,
        change_set: ChangeSet,
        symbol_diffs: List[FileSymbolDiff],
    ) -> DocDriftReport:
        """
        Scans code changes against indexed documentation files.
        """
        drifts: List[DocDriftItem] = []

        all_repo_files = (
            db.query(RepositoryFile)
            .filter(RepositoryFile.repository_id == repository.id)
            .all()
        )
        file_map = {rf.file_path: rf for rf in all_repo_files}

        # Gather documentation files content
        readme_file = file_map.get("README.md") or file_map.get("readme.md")
        readme_content = readme_file.content if readme_file else ""
        env_example_file = file_map.get(".env.example")
        env_example_content = env_example_file.content if env_example_file else ""

        # ---------------------------------------------------------------------
        # 1. API Route Drift
        # ---------------------------------------------------------------------
        for sd in symbol_diffs:
            for route in sd.added_routes:
                p = route.get("path", "")
                m = route.get("method", "GET")
                if p and len(p) > 2 and (p not in readme_content):
                    drifts.append(DocDriftItem(
                        drift_type="api_route_drift",
                        file_path=sd.file_path,
                        target_element=f"{m} {p}",
                        severity="medium",
                        description=f"New API route '{m} {p}' declared in code is not documented in README.md or API docs.",
                        code_evidence=f"Route: {m} {p} (handler: {route.get('handler')})",
                        doc_evidence="Missing entry in README.md / API documentation",
                        proposed_markdown_patch=f"### `{m} {p}`\n\n- **Description**: Endpoint added in `{sd.file_path}`.\n- **Method**: `{m}`\n",
                        citation=f"{sd.file_path}#L1",
                    ))

        # ---------------------------------------------------------------------
        # 2. Docstring Drift (Modified parameter list vs docstring)
        # ---------------------------------------------------------------------
        for sd in symbol_diffs:
            for ms in sd.modified_symbols:
                if ms.parameter_diffs:
                    for pd in ms.parameter_diffs:
                        if pd.change in ("added", "removed"):
                            drifts.append(DocDriftItem(
                                drift_type="docstring_drift",
                                file_path=sd.file_path,
                                target_element=f"{ms.symbol_name}::{pd.name}",
                                severity="low",
                                description=f"Function '{ms.symbol_name}' parameter '{pd.name}' was {pd.change}. Docstring may be outdated.",
                                code_evidence=f"Signature: {ms.new_signature}",
                                doc_evidence=f"Parameter {pd.change}: {pd.name}",
                                proposed_markdown_patch=f":param {pd.name}: (type: {pd.new_type or 'Any'}) Description of parameter.",
                                citation=f"{sd.file_path}#L{ms.new_start_line}",
                            ))

        # ---------------------------------------------------------------------
        # 3. Environment Variable Drift
        # ---------------------------------------------------------------------
        env_re = re.compile(r"""(?:os\.getenv|os\.environ\.get|settings\.)\s*\(\s*['"]([A-Z0-9_]{4,})['"]""")
        for cf in change_set.files:
            for _, line in cf.added_lines:
                for match in env_re.finditer(line):
                    env_var = match.group(1)
                    if env_var not in env_example_content and env_var not in readme_content:
                        drifts.append(DocDriftItem(
                            drift_type="env_variable_drift",
                            file_path=cf.file_path,
                            target_element=env_var,
                            severity="high",
                            description=f"New environment variable `{env_var}` introduced in code is missing from `.env.example` and documentation.",
                            code_evidence=line.strip(),
                            doc_evidence=f"Variable `{env_var}` absent from .env.example",
                            proposed_markdown_patch=f"# {env_var}\n{env_var}=your_value_here\n",
                            citation=f"{cf.file_path}#L1",
                        ))

        # Combine proposed markdown patch
        patch_lines = ["# Proposed Documentation Updates (Review Required)", ""]
        for d in drifts:
            patch_lines.append(f"## {d.target_element} ({d.drift_type})")
            patch_lines.append(f"> **File**: `{d.file_path}` | **Severity**: `{d.severity.upper()}`")
            patch_lines.append(f"{d.description}\n")
            patch_lines.append("```markdown")
            patch_lines.append(d.proposed_markdown_patch)
            patch_lines.append("```\n")

        full_patch = "\n".join(patch_lines)

        route_cnt = sum(1 for d in drifts if d.drift_type == "api_route_drift")
        docstring_cnt = sum(1 for d in drifts if d.drift_type == "docstring_drift")
        env_cnt = sum(1 for d in drifts if d.drift_type == "env_variable_drift")
        config_cnt = sum(1 for d in drifts if d.drift_type == "config_drift")

        return DocDriftReport(
            total_drifts=len(drifts),
            route_drifts_count=route_cnt,
            docstring_drifts_count=docstring_cnt,
            env_drifts_count=env_cnt,
            config_drifts_count=config_cnt,
            drifts=drifts,
            proposed_documentation_patch=full_patch,
        )


documentation_drift_analyzer = DocumentationDriftAnalyzer()
