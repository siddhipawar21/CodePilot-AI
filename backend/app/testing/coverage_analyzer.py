"""
CodePilot AI - Intelligent Test Coverage Analysis Engine
========================================================
Analyzes the repository to discover existing test suites, maps tested vs
untested production symbols across 10 languages, identifies missing test
scenarios for critical paths, and generates a risk-prioritized Coverage Intelligence Report.
"""

import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Set
from sqlalchemy.orm import Session

from app.core.logging import logger
from app.models.execution import TestCoverageReport
from app.models.file import RepositoryFile
from app.models.repository import Repository

TEST_FILE_PATTERNS = [
    r"(?:^|/|\\)tests?(?:/|\\)",
    r"(?:^|/|\\)test_[^/\\]+\.py$",
    r"[^/\\]+_test\.py$",
    r"[^/\\]+\.(?:test|spec)\.[jt]sx?$",
    r"[^/\\]+Test\.java$",
    r"[^/\\]+_test\.go$",
    r"[^/\\]+_test\.rb$",
    r"tests?[^/\\]*\.php$",
]

CRITICAL_KEYWORDS = {
    "auth", "login", "password", "token", "jwt", "secret", "crypto", "cipher",
    "payment", "billing", "charge", "refund", "transaction", "permission", "role",
    "sanitize", "security", "transfer", "execute", "wallet", "invoice"
}


class CoverageFinding:
    def __init__(
        self,
        file_path: str,
        symbol_name: str,
        symbol_type: str,
        start_line: int,
        end_line: int,
        risk_level: str,
        reason: str,
        recommended_scenarios: List[str],
        is_api_route: bool = False,
        is_critical_logic: bool = False,
    ):
        self.file_path = file_path
        self.symbol_name = symbol_name
        self.symbol_type = symbol_type
        self.start_line = start_line
        self.end_line = end_line
        self.risk_level = risk_level
        self.reason = reason
        self.recommended_scenarios = recommended_scenarios
        self.is_api_route = is_api_route
        self.is_critical_logic = is_critical_logic

    def to_dict(self) -> Dict[str, Any]:
        return {
            "file_path": self.file_path,
            "symbol_name": self.symbol_name,
            "symbol_type": self.symbol_type,
            "start_line": self.start_line,
            "end_line": self.end_line,
            "risk_level": self.risk_level,
            "reason": self.reason,
            "recommended_scenarios": self.recommended_scenarios,
            "is_api_route": self.is_api_route,
            "is_critical_logic": self.is_critical_logic,
        }


class TestCoverageAnalyzer:
    """
    Evaluates repository test coverage by cross-referencing all production symbols
    against test files, detecting gaps in unit/integration/API testing.
    """

    def is_test_file(self, file_path: str) -> bool:
        normalized = file_path.replace("\\", "/")
        return any(re.search(pat, normalized, re.IGNORECASE) for pat in TEST_FILE_PATTERNS)

    def analyze_repository_coverage(
        self, db: Session, repository: Repository
    ) -> Dict[str, Any]:
        """
        Runs comprehensive test coverage analysis on the indexed repository.
        """
        all_files = (
            db.query(RepositoryFile)
            .filter(RepositoryFile.repository_id == repository.id)
            .all()
        )

        test_files: List[Dict[str, Any]] = []
        production_files: List[RepositoryFile] = []

        for rf in all_files:
            if self.is_test_file(rf.file_path):
                test_files.append({
                    "file_path": rf.file_path,
                    "language": rf.language,
                    "line_count": rf.line_count,
                })
            else:
                production_files.append(rf)

        # Collect all tested symbol names mentioned in test files
        tested_names: Set[str] = set()
        for tf in all_files:
            if self.is_test_file(tf.file_path) and tf.content:
                # Find all word tokens in test file
                tokens = set(re.findall(r"\b[A-Za-z_][A-Za-z0-9_]+\b", tf.content))
                tested_names.update(tokens)

        # Inspect all production symbols
        total_discovered_symbols = 0
        covered_symbols_count = 0
        untested_findings: List[CoverageFinding] = []

        risk_counts = {"critical": 0, "high": 0, "medium": 0, "low": 0}

        for pf in production_files:
            symbols = pf.symbols or []
            file_lines = (pf.content or "").splitlines()

            for sym in symbols:
                sym_name = sym.get("name")
                if not sym_name:
                    continue

                total_discovered_symbols += 1
                s_type = sym.get("symbol_type", "function")
                s_line = int(sym.get("start_line", 1))
                e_line = int(sym.get("end_line", s_line))
                api_route = sym.get("api_route")

                # Check if test file references symbol or test_<name>
                is_tested = (
                    sym_name in tested_names
                    or f"test_{sym_name.lower()}" in {t.lower() for t in tested_names}
                    or (sym.get("parent") and sym["parent"] in tested_names)
                )

                if is_tested:
                    covered_symbols_count += 1
                    continue

                # Untested symbol - classify risk & generate test scenarios
                name_lower = sym_name.lower()
                is_critical = any(kw in name_lower for kw in CRITICAL_KEYWORDS)
                is_route = bool(api_route) or "route" in pf.file_path.lower() or "api" in pf.file_path.lower()

                # Determine risk level
                if is_critical:
                    risk = "critical"
                    reason = (
                        f"Handles critical security or financial domain logic ({sym_name}). "
                        "A regression or unhandled exception here could lead to authorization bypass, data corruption, or financial loss."
                    )
                    scenarios = [
                        f"Boundary test: Call `{sym_name}` with empty or malformed authorization payloads.",
                        f"Negative test: Verify `{sym_name}` raises explicit access exceptions for unauthorized callers.",
                        f"Idempotency test: Multiple concurrent invocations with identical parameters maintain consistent state.",
                    ]
                elif is_route:
                    risk = "high"
                    reason = (
                        f"Public API endpoint handler ({sym_name}). Untested endpoints risk breaking frontend contracts, "
                        "mishandling invalid HTTP request bodies, or returning 500 internal errors."
                    )
                    scenarios = [
                        f"API integration test: Verify 200 OK response on valid payload.",
                        f"Schema validation test: Pass missing required fields and assert 422 Unprocessable Entity.",
                        f"Error boundary: Verify gracefully structured JSON error output on internal exceptions.",
                    ]
                elif s_type in ("class", "interface") or (e_line - s_line > 35):
                    risk = "medium"
                    reason = (
                        f"High-complexity core symbol ({sym_name}, {e_line - s_line + 1} lines). "
                        "Untested multi-branch logic introduces high regression maintenance overhead."
                    )
                    scenarios = [
                        f"Unit test: Instantiate `{sym_name}` and verify baseline public method contracts.",
                        f"Edge-case test: Exercise boundary values across internal decision branches.",
                    ]
                else:
                    risk = "low"
                    reason = f"Utility or helper routine `{sym_name}` lacks dedicated unit assertions."
                    scenarios = [
                        f"Unit test: Verify deterministic output given standard input.",
                        f"Null safety test: Assert graceful handling when optional arguments are omitted.",
                    ]

                risk_counts[risk] += 1
                untested_findings.append(
                    CoverageFinding(
                        file_path=pf.file_path,
                        symbol_name=sym_name,
                        symbol_type=s_type,
                        start_line=s_line,
                        end_line=e_line,
                        risk_level=risk,
                        reason=reason,
                        recommended_scenarios=scenarios,
                        is_api_route=is_route,
                        is_critical_logic=is_critical,
                    )
                )

        # Sort findings: critical > high > medium > low
        risk_order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
        untested_findings.sort(key=lambda x: (risk_order[x.risk_level], x.file_path, x.start_line))

        # Do not claim exact coverage percentages unless they come from an actual coverage tool!
        estimated_symbol_coverage = (
            round((covered_symbols_count / total_discovered_symbols) * 100.0, 1)
            if total_discovered_symbols > 0
            else 0.0
        )

        report_data = {
            "repository_id": repository.id,
            "repository_name": repository.full_name,
            "total_discovered_symbols": total_discovered_symbols,
            "covered_symbols_count": covered_symbols_count,
            "untested_symbols_count": len(untested_findings),
            "estimated_symbol_coverage": estimated_symbol_coverage,
            "measured_coverage": None,  # Explicitly null to distinguish from actual coverage tools
            "risk_summary": risk_counts,
            "test_files_detected": len(test_files),
            "test_files": test_files,
            "findings": [f.to_dict() for f in untested_findings[:50]],  # top 50 prioritized findings
        }

        # Persist report to database
        try:
            db_report = TestCoverageReport(
                repository_id=repository.id,
                total_functions=total_discovered_symbols,
                covered_functions=covered_symbols_count,
                untested_functions=len(untested_findings),
                estimated_symbol_coverage=estimated_symbol_coverage,
                measured_coverage=None,
                risk_summary=risk_counts,
                findings=[f.to_dict() for f in untested_findings[:50]],
                test_files=test_files,
            )
            db.add(db_report)
            db.commit()
            report_data["report_id"] = db_report.id
        except Exception as e:
            logger.error(f"Failed to persist coverage report: {e}")
            db.rollback()

        return report_data


coverage_analyzer = TestCoverageAnalyzer()
