"""
CodePilot AI — Deterministic 100-Point Risk Scoring Engine
=========================================================
Feature 4: Intelligent Risk Assessment
Calculates reproducible, explainable risk scores without unjustified double-counting.

Formula:
    Risk Score = min(100, sum(deduplicated_penalties))

Thresholds:
- CRITICAL: >= 70
- HIGH:     45 - 69
- MEDIUM:   20 - 44
- LOW:      < 20

Guarantees:
- Deduplication: Overlapping triggers (e.g., auth touching multiple files) capped per factor.
- Missing Data Safety: Absence of coverage or documentation data does NOT inflate risk.
- Full Audit Trail: Every penalty contains exact mathematical explanation and source file.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from app.change_intelligence.diff_engine import ChangedFile, ChangeSet
from app.change_intelligence.impact_analyzer import ImpactAnalysisResult
from app.change_intelligence.symbol_diff import FileSymbolDiff


@dataclass
class RiskPenalty:
    factor_name: str
    points: int
    severity: str  # critical, high, medium, low
    explanation: str
    triggered_by: List[str] = field(default_factory=list)


@dataclass
class RiskAssessmentResult:
    score: int  # 0 to 100
    level: str  # CRITICAL, HIGH, MEDIUM, LOW
    penalties: List[RiskPenalty] = field(default_factory=list)
    reasons: List[str] = field(default_factory=list)
    formula: str = "Risk Score = min(100, sum(penalties))"
    audit_breakdown: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "score": self.score,
            "level": self.level,
            "penalties": [
                {
                    "factor": p.factor_name,
                    "points": p.points,
                    "severity": p.severity,
                    "explanation": p.explanation,
                    "triggered_by": p.triggered_by,
                }
                for p in self.penalties
            ],
            "reasons": self.reasons,
            "formula": self.formula,
            "audit_breakdown": self.audit_breakdown,
        }


class DeterministicRiskScorer:
    """Evaluates change risk against the 100-point transparent rubric."""

    AUTH_KEYWORDS = ("auth", "token", "password", "secret", "permission", "crypto", "jwt", "oauth", "credential")
    BILLING_KEYWORDS = ("billing", "payment", "checkout", "stripe", "invoice", "price", "currency")
    SCHEMA_KEYWORDS = ("models", "migration", "alembic", "schema", "entity")

    def evaluate_risk(
        self,
        change_set: ChangeSet,
        symbol_diffs: List[FileSymbolDiff],
        impact: ImpactAnalysisResult,
        measured_coverage: Optional[float] = None,
    ) -> RiskAssessmentResult:
        """
        Evaluates risk factors deterministically.
        Ensures factor-level deduplication so multiple files touching auth don't exceed factor cap.
        """
        penalties: List[RiskPenalty] = []
        reasons: List[str] = []

        # ---------------------------------------------------------------------
        # Factor 1: Blast Radius (max 25 pts)
        # ---------------------------------------------------------------------
        blast_radius = impact.stats.get("total_blast_radius", 0)
        direct_callers = len(impact.confirmed_direct_callers)
        indirect_callers = len(impact.confirmed_indirect_callers)
        
        if blast_radius > 10:
            penalties.append(RiskPenalty(
                factor_name="Blast Radius",
                points=25,
                severity="critical",
                explanation=f"High blast radius: {blast_radius} downstream callers and components affected ({direct_callers} direct, {indirect_callers} indirect).",
                triggered_by=[n.id for n in (impact.confirmed_direct_callers + impact.confirmed_indirect_callers)[:5]],
            ))
            reasons.append(f"High blast radius (+25 pts): {blast_radius} downstream dependencies affected.")
        elif blast_radius >= 3:
            penalties.append(RiskPenalty(
                factor_name="Blast Radius",
                points=15,
                severity="medium",
                explanation=f"Moderate blast radius: {blast_radius} downstream callers affected.",
                triggered_by=[n.id for n in impact.confirmed_direct_callers],
            ))
            reasons.append(f"Moderate blast radius (+15 pts): {blast_radius} downstream callers affected.")
        elif blast_radius >= 1:
            penalties.append(RiskPenalty(
                factor_name="Blast Radius",
                points=5,
                severity="low",
                explanation=f"Low blast radius: {blast_radius} downstream caller affected.",
                triggered_by=[n.id for n in impact.confirmed_direct_callers],
            ))
            reasons.append(f"Low blast radius (+5 pts): {blast_radius} downstream caller affected.")

        # ---------------------------------------------------------------------
        # Factor 2: Auth & Security Sensitivity (max 25 pts, deduplicated)
        # ---------------------------------------------------------------------
        auth_triggers: List[str] = []
        for f in change_set.files:
            f_lower = f.file_path.lower()
            if any(k in f_lower for k in self.AUTH_KEYWORDS):
                auth_triggers.append(f.file_path)
            else:
                # Check symbols
                for sym_diff in symbol_diffs:
                    if sym_diff.file_path == f.file_path:
                        for s in sym_diff.added_symbols:
                            if any(k in s["name"].lower() for k in self.AUTH_KEYWORDS):
                                auth_triggers.append(f"{f.file_path}::{s['name']}")
                        for ms in sym_diff.modified_symbols:
                            if any(k in ms.symbol_name.lower() for k in self.AUTH_KEYWORDS):
                                auth_triggers.append(f"{f.file_path}::{ms.symbol_name}")

        if auth_triggers:
            penalties.append(RiskPenalty(
                factor_name="Auth & Security",
                points=25,
                severity="critical",
                explanation=f"Authentication or security-critical code modified across {len(auth_triggers)} location(s).",
                triggered_by=auth_triggers[:4],
            ))
            reasons.append("Auth & Security (+25 pts): Changes modify authentication, security tokens, or cryptographic boundaries.")

        # ---------------------------------------------------------------------
        # Factor 3: Database Schema & Models (max 20 pts, deduplicated)
        # ---------------------------------------------------------------------
        schema_triggers: List[str] = []
        for f in change_set.files:
            if any(k in f.file_path.lower() for k in self.SCHEMA_KEYWORDS):
                schema_triggers.append(f.file_path)

        if schema_triggers:
            penalties.append(RiskPenalty(
                factor_name="Database Schema",
                points=20,
                severity="high",
                explanation=f"Database ORM models or migrations modified ({len(schema_triggers)} files).",
                triggered_by=schema_triggers,
            ))
            reasons.append("Database Schema (+20 pts): Changes modify database entity models or migration definitions.")

        # ---------------------------------------------------------------------
        # Factor 4: API Contract Breaking (max 20 pts, deduplicated)
        # ---------------------------------------------------------------------
        api_breaks: List[str] = []
        for sd in symbol_diffs:
            for rem in sd.removed_routes:
                api_breaks.append(f"Removed route {rem.get('method')} {rem.get('path')}")
            for mod in sd.modified_routes:
                api_breaks.append(f"Changed route method/handler {mod.get('path')}")
            for ms in sd.modified_symbols:
                if ms.is_api_route and (ms.has_signature_changed or any(pd.change == "removed" for pd in ms.parameter_diffs)):
                    api_breaks.append(f"Breaking signature in API handler {ms.symbol_name}")

        if api_breaks:
            penalties.append(RiskPenalty(
                factor_name="API Contract Breaking",
                points=20,
                severity="high",
                explanation=f"Potential breaking changes in HTTP API contract ({len(api_breaks)} occurrences).",
                triggered_by=api_breaks[:3],
            ))
            reasons.append("API Contract Breaking (+20 pts): Modifications alter public API endpoints, route handlers, or parameter expectations.")

        # ---------------------------------------------------------------------
        # Factor 5: Sensitive Business Logic & Billing (max 20 pts, deduplicated)
        # ---------------------------------------------------------------------
        billing_triggers: List[str] = []
        for f in change_set.files:
            if any(k in f.file_path.lower() for k in self.BILLING_KEYWORDS):
                billing_triggers.append(f.file_path)

        if billing_triggers:
            penalties.append(RiskPenalty(
                factor_name="Business Logic & Billing",
                points=20,
                severity="high",
                explanation=f"Monetary, pricing, or billing workflows modified in {len(billing_triggers)} file(s).",
                triggered_by=billing_triggers,
            ))
            reasons.append("Business Logic & Billing (+20 pts): Changes affect financial transactions, checkout, or billing logic.")

        # ---------------------------------------------------------------------
        # Factor 6: Error Handling Degradation (max 15 pts)
        # ---------------------------------------------------------------------
        error_degradation_triggers: List[str] = []
        for f in change_set.files:
            deleted_texts = " ".join([txt for _, txt in f.deleted_lines])
            added_texts = " ".join([txt for _, txt in f.added_lines])
            # Check for removed try/except or catch
            if ("except " in deleted_texts or "catch " in deleted_texts) and not ("except " in added_texts or "catch " in added_texts):
                error_degradation_triggers.append(f"{f.file_path} (removed exception handler)")
            if ("raise " in deleted_texts or "throw " in deleted_texts) and not ("raise " in added_texts or "throw " in added_texts):
                error_degradation_triggers.append(f"{f.file_path} (removed error propagation)")

        if error_degradation_triggers:
            penalties.append(RiskPenalty(
                factor_name="Error Handling Degradation",
                points=15,
                severity="medium",
                explanation=f"Exception handlers or validation checks were removed in {len(error_degradation_triggers)} file(s).",
                triggered_by=error_degradation_triggers[:3],
            ))
            reasons.append("Error Handling Degradation (+15 pts): Removed try/except or throw blocks detected in modified hunks.")

        # ---------------------------------------------------------------------
        # Factor 7: Critical Dependencies (max 10 pts)
        # ---------------------------------------------------------------------
        dep_files = [f.file_path for f in change_set.files if f.file_path in ("requirements.txt", "package.json", "pyproject.toml", "Cargo.toml", "go.mod")]
        if dep_files:
            penalties.append(RiskPenalty(
                factor_name="Critical Dependencies",
                points=10,
                severity="low",
                explanation=f"Project package dependencies modified in {', '.join(dep_files)}.",
                triggered_by=dep_files,
            ))
            reasons.append("Critical Dependencies (+10 pts): Package manifest or build dependencies modified.")

        # ---------------------------------------------------------------------
        # Factor 8: Code Churn (max 15 pts)
        # ---------------------------------------------------------------------
        total_churn = change_set.total_added + change_set.total_deleted
        if total_churn > 500:
            penalties.append(RiskPenalty(
                factor_name="Code Churn",
                points=15,
                severity="medium",
                explanation=f"Extensive code churn (+{change_set.total_added}/-{change_set.total_deleted} = {total_churn} lines).",
                triggered_by=[f"{total_churn} lines changed"],
            ))
            reasons.append(f"High Code Churn (+15 pts): {total_churn} total lines added/deleted (>500 lines).")
        elif total_churn >= 100:
            penalties.append(RiskPenalty(
                factor_name="Code Churn",
                points=10,
                severity="low",
                explanation=f"Moderate code churn (+{change_set.total_added}/-{change_set.total_deleted} = {total_churn} lines).",
                triggered_by=[f"{total_churn} lines changed"],
            ))
            reasons.append(f"Moderate Code Churn (+10 pts): {total_churn} lines modified (100-500 lines).")

        # ---------------------------------------------------------------------
        # Factor 9: Test Coverage Deficit (max 15 pts)
        # Missing info does NOT inflate score! Only penalized if measured < 30%.
        # ---------------------------------------------------------------------
        if measured_coverage is not None and measured_coverage < 30.0:
            penalties.append(RiskPenalty(
                factor_name="Test Coverage Deficit",
                points=15,
                severity="medium",
                explanation=f"Measured repository test coverage is low ({measured_coverage:.1f}% < 30.0%).",
                triggered_by=[f"Measured coverage: {measured_coverage:.1f}%"],
            ))
            reasons.append(f"Test Coverage Deficit (+15 pts): Repository coverage ({measured_coverage:.1f}%) is below 30%.")

        # ---------------------------------------------------------------------
        # Calculate Final Capped Score and Threshold
        # ---------------------------------------------------------------------
        raw_sum = sum(p.points for p in penalties)
        final_score = min(100, raw_sum)

        if final_score >= 70:
            level = "CRITICAL"
        elif final_score >= 45:
            level = "HIGH"
        elif final_score >= 20:
            level = "MEDIUM"
        else:
            level = "LOW"

        if not reasons:
            reasons.append("Low risk modification: standard isolated changes with minimal downstream blast radius.")

        return RiskAssessmentResult(
            score=final_score,
            level=level,
            penalties=penalties,
            reasons=reasons,
            audit_breakdown={
                "raw_penalty_sum": raw_sum,
                "capped_score": final_score,
                "total_factors_evaluated": 9,
                "triggered_factors_count": len(penalties),
                "thresholds": {"CRITICAL": ">= 70", "HIGH": "45-69", "MEDIUM": "20-44", "LOW": "< 20"},
            },
        )


deterministic_risk_scorer = DeterministicRiskScorer()
