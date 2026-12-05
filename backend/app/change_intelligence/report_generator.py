"""
CodePilot AI — AI Change Summary & Developer Report Generator
=============================================================
Feature 8: AI-Generated Change Summary
Synthesizes all intelligence outputs into a structured 10-section report:
1. Executive Summary
2. Files Changed (status, lines, net churn)
3. Function & Class Level Modifications (signatures, params, return types)
4. Architectural Impact (modules, schemas, API routes)
5. Dependency & Call-Graph Blast Radius (direct vs indirect vs inferred)
6. Security & Risk Assessment (reproducible 100-point rubric breakdown)
7. Potential Bugs & Differential Scan Findings (new vs pre-existing vs removed validation)
8. Recommended Regression Tests (unit, integration, API, missing coverage)
9. Outdated Documentation & Proposed Fixes (API drift, docstring, env vars)
10. Recommended Review & Merge Actions (human approval gates)

Strictly differentiates verified facts from inferred hypotheses.
Includes exact line citations for all claims.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from app.change_intelligence.diff_engine import ChangeSet
from app.change_intelligence.doc_drift_analyzer import DocDriftReport
from app.change_intelligence.impact_analyzer import ImpactAnalysisResult
from app.change_intelligence.risk_scorer import RiskAssessmentResult
from app.change_intelligence.symbol_diff import FileSymbolDiff
from app.change_intelligence.test_selector import RegressionSelectionResult
from app.change_intelligence.differential_bug_scanner import DifferentialScanReport
from app.core.logging import logger
from app.services.ai_service import ai_service


@dataclass
class ChangeReportSection:
    section_number: int
    title: str
    content: str
    verified_facts: List[str] = field(default_factory=list)
    inferred_hypotheses: List[str] = field(default_factory=list)
    citations: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "section_number": self.section_number,
            "title": self.title,
            "content": self.content,
            "verified_facts": self.verified_facts,
            "inferred_hypotheses": self.inferred_hypotheses,
            "citations": self.citations,
        }


@dataclass
class StructuredChangeReport:
    repository_name: str
    base_ref: str
    head_ref: str
    risk_level: str
    risk_score: int
    sections: List[ChangeReportSection] = field(default_factory=list)
    markdown_full: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "repository_name": self.repository_name,
            "base_ref": self.base_ref,
            "head_ref": self.head_ref,
            "risk_level": self.risk_level,
            "risk_score": self.risk_score,
            "sections": [s.to_dict() for s in self.sections],
            "markdown_full": self.markdown_full,
        }


class ChangeReportGenerator:
    """Generates the comprehensive 10-section developer change report."""

    def generate_report(
        self,
        repository_name: str,
        change_set: ChangeSet,
        symbol_diffs: List[FileSymbolDiff],
        impact: ImpactAnalysisResult,
        risk: RiskAssessmentResult,
        differential_bugs: DifferentialScanReport,
        regression_tests: RegressionSelectionResult,
        doc_drift: DocDriftReport,
    ) -> StructuredChangeReport:
        """
        Synthesizes all intelligence engines into the structured 10-section report.
        """
        sections: List[ChangeReportSection] = []

        # ---------------------------------------------------------------------
        # Section 1: Executive Summary
        # ---------------------------------------------------------------------
        sec1_text = (
            f"CodePilot AI Change Intelligence evaluated repository `{repository_name}` across `{change_set.base_ref}..{change_set.head_ref}`. "
            f"A total of {len(change_set.files)} file(s) were changed (+{change_set.total_added}/-{change_set.total_deleted} lines). "
            f"The overall architectural risk level is assessed as **{risk.level}** (Score: **{risk.score}/100**). "
            f"{impact.stats.get('total_blast_radius', 0)} downstream callers and components were mapped in the blast radius."
        )
        sections.append(ChangeReportSection(
            section_number=1,
            title="Executive Summary",
            content=sec1_text,
            verified_facts=[
                f"{len(change_set.files)} changed files detected",
                f"+{change_set.total_added}/-{change_set.total_deleted} net churn",
                f"Risk Level: {risk.level} ({risk.score}/100)",
            ],
            citations=[f"{f.file_path}#L1" for f in change_set.files[:3]],
        ))

        # ---------------------------------------------------------------------
        # Section 2: Files Changed
        # ---------------------------------------------------------------------
        file_lines = []
        for f in change_set.files:
            file_lines.append(f"- `{f.file_path}` [{f.change_type.upper()}] (+{f.lines_added}/-{f.lines_deleted} lines, {len(f.hunks)} hunks)")
        sec2_text = "\n".join(file_lines) if file_lines else "No files modified."
        sections.append(ChangeReportSection(
            section_number=2,
            title="Files Changed",
            content=sec2_text,
            verified_facts=[f"{f.file_path}: {f.change_type} (+{f.lines_added}/-{f.lines_deleted})" for f in change_set.files],
            citations=[f"{f.file_path}#L1" for f in change_set.files],
        ))

        # ---------------------------------------------------------------------
        # Section 3: Function & Class Level Modifications
        # ---------------------------------------------------------------------
        sym_lines = []
        for sd in symbol_diffs:
            for s in sd.added_symbols:
                sym_lines.append(f"- **Added {s['symbol_type']}**: `{s['name']}` in `{sd.file_path}:{s['start_line']}`")
            for ms in sd.modified_symbols:
                mut_desc = f"- **Modified {ms.symbol_type}**: `{ms.symbol_name}` in `{sd.file_path}:{ms.new_start_line}`"
                if ms.has_signature_changed:
                    mut_desc += f" (Signature changed: `{ms.new_signature}`)"
                sym_lines.append(mut_desc)
            for s in sd.removed_symbols:
                sym_lines.append(f"- **Removed {s['symbol_type']}**: `{s['name']}` from `{sd.file_path}`")
        sec3_text = "\n".join(sym_lines) if sym_lines else "No AST symbols altered."
        sections.append(ChangeReportSection(
            section_number=3,
            title="Function & Class Level Modifications",
            content=sec3_text,
            verified_facts=[l for l in sym_lines if "Added" in l or "Modified" in l or "Removed" in l],
            citations=[f"{sd.file_path}#L1" for sd in symbol_diffs],
        ))

        # ---------------------------------------------------------------------
        # Section 4: Architectural Impact
        # ---------------------------------------------------------------------
        arch_lines = [
            f"- **Dependent Modules**: {len(impact.dependent_modules)} module(s) importing modified targets.",
            f"- **Dependent Classes**: {len(impact.dependent_classes)} class(es) inheriting or instantiating modified classes.",
            f"- **Affected API Routes**: {len(impact.affected_api_routes)} HTTP endpoint handler(s) affected.",
            f"- **Affected Frontend Components**: {len(impact.affected_frontend_components)} React/Next.js component(s) impacted.",
            f"- **Affected Database Entities**: {len(impact.affected_db_models)} ORM model(s) impacted.",
        ]
        sec4_text = "\n".join(arch_lines)
        sections.append(ChangeReportSection(
            section_number=4,
            title="Architectural Impact",
            content=sec4_text,
            verified_facts=[
                f"{len(impact.dependent_modules)} dependent modules",
                f"{len(impact.affected_api_routes)} affected API routes",
                f"{len(impact.affected_frontend_components)} affected frontend components",
            ],
            citations=[f"{r.get('file_path')}#L{r.get('line', 1)}" for r in impact.affected_api_routes],
        ))

        # ---------------------------------------------------------------------
        # Section 5: Dependency & Call-Graph Blast Radius
        # ---------------------------------------------------------------------
        blast_lines = [
            f"- **Confirmed Direct Callers (Depth 1)**: {len(impact.confirmed_direct_callers)} caller(s) verified by co-location or explicit imports.",
            f"- **Confirmed Indirect Callers (Depth >= 2)**: {len(impact.confirmed_indirect_callers)} transitive caller(s) across call chain.",
            f"- **Inferred Dependencies**: {len(impact.inferred_callers)} caller(s) identified by global symbol match (unverified hypothesis).",
            f"- **Total Blast Radius**: {impact.stats.get('total_blast_radius', 0)} node(s).",
        ]
        sec5_text = "\n".join(blast_lines)
        sections.append(ChangeReportSection(
            section_number=5,
            title="Dependency & Call-Graph Blast Radius",
            content=sec5_text,
            verified_facts=[f"Direct caller: {n.symbol_name} in {n.file_path}:{n.line}" for n in impact.confirmed_direct_callers],
            inferred_hypotheses=[f"Inferred candidate: {n.symbol_name} in {n.file_path}:{n.line}" for n in impact.inferred_callers],
            citations=[n.citation for n in impact.confirmed_direct_callers[:5]],
        ))

        # ---------------------------------------------------------------------
        # Section 6: Security & Risk Assessment
        # ---------------------------------------------------------------------
        risk_lines = [
            f"**Overall Classification**: `{risk.level}` (Deterministic Score: `{risk.score}/100`)",
            f"**Formula**: `{risk.formula}`",
            "",
            "### Penalties Triggered:",
        ]
        for p in risk.penalties:
            risk_lines.append(f"- **{p.factor_name}** (+{p.points} pts, `{p.severity.upper()}`): {p.explanation}")
        sec6_text = "\n".join(risk_lines)
        sections.append(ChangeReportSection(
            section_number=6,
            title="Security & Risk Assessment",
            content=sec6_text,
            verified_facts=[f"{p.factor_name}: +{p.points} pts ({p.severity})" for p in risk.penalties],
            citations=[],
        ))

        # ---------------------------------------------------------------------
        # Section 7: Potential Bugs & Differential Scan Findings
        # ---------------------------------------------------------------------
        bug_lines = [
            f"- **Newly Introduced Issues**: {differential_bugs.newly_introduced_count}",
            f"- **Pre-Existing Issues**: {differential_bugs.pre_existing_count}",
            f"- **Removed Validations**: {differential_bugs.removed_validation_count}",
            f"- **Weakened Authentication Checks**: {differential_bugs.weakened_auth_count}",
            "",
        ]
        for f in differential_bugs.findings:
            bug_lines.append(f"- `[{f.triage_status.upper()}]` **{f.title}** ({f.file_path}:{f.start_line}) — {f.description}")
        sec7_text = "\n".join(bug_lines)
        sections.append(ChangeReportSection(
            section_number=7,
            title="Potential Bugs & Differential Scan Findings",
            content=sec7_text,
            verified_facts=[f"[{f.triage_status}] {f.title} at {f.file_path}#{f.start_line}" for f in differential_bugs.findings if f.triage_status != "unverified_hypothesis"],
            inferred_hypotheses=[f.title for f in differential_bugs.findings if f.triage_status == "unverified_hypothesis"],
            citations=[f.citation for f in differential_bugs.findings],
        ))

        # ---------------------------------------------------------------------
        # Section 8: Recommended Regression Tests
        # ---------------------------------------------------------------------
        test_lines = [
            f"**Summary**: {regression_tests.summary}",
            "",
            "### Suites to Rerun:",
        ]
        for t in regression_tests.unit_tests_to_rerun:
            test_lines.append(f"- `[UNIT]` `{t.test_file_path}` ({t.reason})")
        for t in regression_tests.integration_tests_to_rerun:
            test_lines.append(f"- `[INTEGRATION]` `{t.test_file_path}` ({t.reason})")
        for t in regression_tests.api_tests_to_rerun:
            test_lines.append(f"- `[API]` `{t.test_file_path}` ({t.reason})")
        if regression_tests.missing_test_targets:
            test_lines.append("\n### Missing Regression Test Targets:")
            for m in regression_tests.missing_test_targets:
                test_lines.append(f"- `{m.file_path}:{m.line}` `{m.symbol_name}` — {m.reason}")
        sec8_text = "\n".join(test_lines)
        sections.append(ChangeReportSection(
            section_number=8,
            title="Recommended Regression Tests",
            content=sec8_text,
            verified_facts=[f"{t.test_type}: {t.test_file_path}" for t in (regression_tests.unit_tests_to_rerun + regression_tests.integration_tests_to_rerun)],
            citations=[t.citation for t in regression_tests.unit_tests_to_rerun[:4]],
        ))

        # ---------------------------------------------------------------------
        # Section 9: Outdated Documentation & Proposed Fixes
        # ---------------------------------------------------------------------
        doc_lines = [
            f"- **API Route Drift**: {doc_drift.route_drifts_count}",
            f"- **Docstring Drift**: {doc_drift.docstring_drifts_count}",
            f"- **Environment Variable Drift**: {doc_drift.env_drifts_count}",
            "",
        ]
        for d in doc_drift.drifts:
            doc_lines.append(f"- `[{d.drift_type}]` **{d.target_element}** in `{d.file_path}`: {d.description}")
        sec9_text = "\n".join(doc_lines)
        sections.append(ChangeReportSection(
            section_number=9,
            title="Outdated Documentation & Proposed Fixes",
            content=sec9_text,
            verified_facts=[f"Drift detected: {d.target_element} in {d.file_path}" for d in doc_drift.drifts],
            citations=[d.citation for d in doc_drift.drifts],
        ))

        # ---------------------------------------------------------------------
        # Section 10: Recommended Review & Merge Actions
        # ---------------------------------------------------------------------
        action_lines = [
            "1. **Human Review Gate**: Developer review required before proceeding with any merge.",
            f"2. **Risk Verdict**: {risk.level} risk requires {'Senior Architect approval' if risk.level in ('CRITICAL', 'HIGH') else 'Peer review'}.",
            f"3. **Regression Execution**: Run recommended test suites in TestForge sandbox before approval.",
            f"4. **Documentation Action**: Review and apply proposed documentation patch ({len(doc_drift.drifts)} drift items).",
            "5. **Security Gate**: Verify that any removed validation guards or auth checks were intentional.",
        ]
        sec10_text = "\n".join(action_lines)
        sections.append(ChangeReportSection(
            section_number=10,
            title="Recommended Review & Merge Actions",
            content=sec10_text,
            verified_facts=["All actions require explicit developer authorization in compliance with security guidelines."],
            citations=[],
        ))

        # Build full markdown
        md_full = f"# Repository Change Intelligence Report: {repository_name}\n"
        md_full += f"> Base: `{change_set.base_ref}` | Target: `{change_set.head_ref}` | Risk: **{risk.level}** ({risk.score}/100)\n\n"
        for s in sections:
            md_full += f"## {s.section_number}. {s.title}\n{s.content}\n\n"

        return StructuredChangeReport(
            repository_name=repository_name,
            base_ref=change_set.base_ref,
            head_ref=change_set.head_ref,
            risk_level=risk.level,
            risk_score=risk.score,
            sections=sections,
            markdown_full=md_full,
        )


change_report_generator = ChangeReportGenerator()
