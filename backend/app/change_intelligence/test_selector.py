"""
CodePilot AI — Regression Test Intelligence Engine
==================================================
Feature 6: Regression Test Selection & TestForge AI 2.0 Integration
Analyzes code changes and impact graphs to recommend:
1. Existing Unit Tests to Rerun (direct assertions on modified functions)
2. Existing Integration Tests to Rerun (covering multi-hop callers)
3. Existing API Regression Tests to Rerun (covering affected endpoints)
4. Missing Regression Tests (untested modified functions / execution paths)

Integrates with Phase 4.5's cryptographic human approval gate (TestApproval).
Never automatically mutates files or executes tests without human authorization.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from sqlalchemy.orm import Session

from app.change_intelligence.impact_analyzer import ImpactAnalysisResult
from app.change_intelligence.symbol_diff import FileSymbolDiff
from app.models.file import RepositoryFile
from app.models.repository import Repository
from app.testing.coverage_analyzer import coverage_analyzer


@dataclass
class RecommendedTest:
    test_file_path: str
    test_type: str  # unit, integration, api_regression
    target_symbol: str
    target_file: str
    reason: str
    confidence: float
    citation: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "test_file_path": self.test_file_path,
            "test_type": self.test_type,
            "target_symbol": self.target_symbol,
            "target_file": self.target_file,
            "reason": self.reason,
            "confidence": self.confidence,
            "citation": self.citation,
        }


@dataclass
class MissingTestTarget:
    file_path: str
    symbol_name: str
    symbol_type: str
    signature: str
    line: int
    reason: str
    suggested_framework: str  # pytest, vitest, jest
    suggested_test_name: str
    citation: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "file_path": self.file_path,
            "symbol_name": self.symbol_name,
            "symbol_type": self.symbol_type,
            "signature": self.signature,
            "line": self.line,
            "reason": self.reason,
            "suggested_framework": self.suggested_framework,
            "suggested_test_name": self.suggested_test_name,
            "citation": self.citation,
        }


@dataclass
class RegressionSelectionResult:
    total_recommended_tests: int = 0
    unit_tests_to_rerun: List[RecommendedTest] = field(default_factory=list)
    integration_tests_to_rerun: List[RecommendedTest] = field(default_factory=list)
    api_tests_to_rerun: List[RecommendedTest] = field(default_factory=list)
    missing_test_targets: List[MissingTestTarget] = field(default_factory=list)
    summary: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "total_recommended_tests": self.total_recommended_tests,
            "unit_tests_to_rerun": [t.to_dict() for t in self.unit_tests_to_rerun],
            "integration_tests_to_rerun": [t.to_dict() for t in self.integration_tests_to_rerun],
            "api_tests_to_rerun": [t.to_dict() for t in self.api_tests_to_rerun],
            "missing_test_targets": [m.to_dict() for m in self.missing_test_targets],
            "summary": self.summary,
        }


class RegressionTestSelector:
    """Selects existing regression test suites and detects missing test coverage."""

    def select_regression_tests(
        self,
        db: Session,
        repository: Repository,
        symbol_diffs: List[FileSymbolDiff],
        impact: ImpactAnalysisResult,
    ) -> RegressionSelectionResult:
        """
        Determines test suites to rerun and untested targets across the repository.
        """
        all_repo_files = (
            db.query(RepositoryFile)
            .filter(RepositoryFile.repository_id == repository.id)
            .all()
        )

        test_files = [rf for rf in all_repo_files if coverage_analyzer.is_test_file(rf.file_path)]

        # Collect modified symbols and downstream affected symbols
        modified_sym_names: Set[str] = set()
        for sd in symbol_diffs:
            for s in sd.added_symbols:
                modified_sym_names.add(s["name"])
            for ms in sd.modified_symbols:
                modified_sym_names.add(ms.symbol_name)

        direct_caller_names = {n.symbol_name for n in impact.confirmed_direct_callers}
        indirect_caller_names = {n.symbol_name for n in impact.confirmed_indirect_callers}
        affected_route_paths = {r.get("path") for r in impact.affected_api_routes if r.get("path")}

        unit_tests: List[RecommendedTest] = []
        integration_tests: List[RecommendedTest] = []
        api_tests: List[RecommendedTest] = []
        covered_symbols: Set[str] = set()

        for tf in test_files:
            content = tf.content or ""
            # 1. Check unit test matching (directly asserts modified symbol)
            for sym_name in modified_sym_names:
                if sym_name in content:
                    covered_symbols.add(sym_name)
                    unit_tests.append(RecommendedTest(
                        test_file_path=tf.file_path,
                        test_type="unit",
                        target_symbol=sym_name,
                        target_file=tf.file_path,
                        reason=f"Directly asserts modified symbol '{sym_name}'",
                        confidence=0.95,
                        citation=f"{tf.file_path}#L1",
                    ))

            # 2. Check integration test matching (asserts downstream direct or indirect callers)
            for caller_name in (direct_caller_names | indirect_caller_names):
                if caller_name in content:
                    covered_symbols.add(caller_name)
                    integration_tests.append(RecommendedTest(
                        test_file_path=tf.file_path,
                        test_type="integration",
                        target_symbol=caller_name,
                        target_file=tf.file_path,
                        reason=f"Asserts affected downstream caller '{caller_name}'",
                        confidence=0.85,
                        citation=f"{tf.file_path}#L1",
                    ))

            # 3. Check API test matching (tests affected route path)
            for route_p in affected_route_paths:
                if route_p and len(route_p) > 2 and route_p in content:
                    api_tests.append(RecommendedTest(
                        test_file_path=tf.file_path,
                        test_type="api_regression",
                        target_symbol=route_p,
                        target_file=tf.file_path,
                        reason=f"Tests affected API route endpoint '{route_p}'",
                        confidence=0.90,
                        citation=f"{tf.file_path}#L1",
                    ))

        # 4. Identify Missing Test Targets
        missing_targets: List[MissingTestTarget] = []
        for sd in symbol_diffs:
            framework = "vitest" if sd.language in ("TypeScript", "JavaScript") else "pytest"
            for s in sd.added_symbols:
                if s["name"] not in covered_symbols:
                    missing_targets.append(MissingTestTarget(
                        file_path=sd.file_path,
                        symbol_name=s["name"],
                        symbol_type=s["symbol_type"],
                        signature=s.get("signature", ""),
                        line=s["start_line"],
                        reason=f"Newly added symbol '{s['name']}' lacks automated test coverage.",
                        suggested_framework=framework,
                        suggested_test_name=f"test_{s['name']}_behavior",
                        citation=f"{sd.file_path}#L{s['start_line']}",
                    ))
            for ms in sd.modified_symbols:
                if ms.symbol_name not in covered_symbols and ms.has_signature_changed:
                    missing_targets.append(MissingTestTarget(
                        file_path=sd.file_path,
                        symbol_name=ms.symbol_name,
                        symbol_type=ms.symbol_type,
                        signature=ms.new_signature,
                        line=ms.new_start_line,
                        reason=f"Modified symbol signature in '{ms.symbol_name}' is not covered in test suite.",
                        suggested_framework=framework,
                        suggested_test_name=f"test_{ms.symbol_name}_regression",
                        citation=f"{sd.file_path}#L{ms.new_start_line}",
                    ))

        total_rec = len(unit_tests) + len(integration_tests) + len(api_tests)
        summary = (
            f"Identified {len(unit_tests)} unit, {len(integration_tests)} integration, "
            f"and {len(api_tests)} API test suite(s) to rerun. {len(missing_targets)} modified targets lack coverage."
        )

        return RegressionSelectionResult(
            total_recommended_tests=total_rec,
            unit_tests_to_rerun=unit_tests,
            integration_tests_to_rerun=integration_tests,
            api_tests_to_rerun=api_tests,
            missing_test_targets=missing_targets,
            summary=summary,
        )


regression_test_selector = RegressionTestSelector()
