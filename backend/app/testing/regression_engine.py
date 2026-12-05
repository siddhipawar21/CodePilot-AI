"""
CodePilot AI - Regression Testing & Impact Analysis Engine
==========================================================
Analyzes code changes, maps affected downstream functions via Tree-sitter
call graphs, recommends existing tests to rerun, and generates targeted
regression suites to protect modified execution paths.
"""

from pathlib import Path
from typing import Any, Dict, List, Optional, Set
from sqlalchemy.orm import Session

from app.ingestion.symbol_resolver import symbol_resolver
from app.models.file import RepositoryFile
from app.models.repository import Repository
from app.testing.coverage_analyzer import coverage_analyzer
from app.testing.test_generator import test_generator


class RegressionEngine:
    """
    Identifies impact radius of modified files and generates regression suites.
    """

    def analyze_regression_impact(
        self,
        db: Session,
        repository: Repository,
        modified_files: List[str],
    ) -> Dict[str, Any]:
        """
        Determines which functions, classes, and tests are affected by changes to `modified_files`.
        """
        all_repo_files = (
            db.query(RepositoryFile)
            .filter(RepositoryFile.repository_id == repository.id)
            .all()
        )

        file_map = {f.file_path: f for f in all_repo_files}

        # 1. Identify directly modified symbols
        directly_modified_symbols: List[Dict[str, Any]] = []
        modified_symbol_names: Set[str] = set()

        for fp in modified_files:
            rf = file_map.get(fp)
            if not rf:
                continue
            for s in rf.symbols or []:
                s_name = s.get("name")
                if s_name:
                    modified_symbol_names.add(s_name)
                    directly_modified_symbols.append({
                        "file_path": fp,
                        "symbol_name": s_name,
                        "symbol_type": s.get("symbol_type", "function"),
                        "start_line": s.get("start_line", 1),
                        "end_line": s.get("end_line", 1),
                        "signature": s.get("signature", ""),
                    })

        # 2. Trace downstream affected functions using call graph
        downstream_affected: List[Dict[str, Any]] = []
        affected_names: Set[str] = set(modified_symbol_names)

        for rf in all_repo_files:
            if rf.file_path in modified_files:
                continue
            for s in rf.symbols or []:
                raw_calls = s.get("calls") or []
                s_calls = set()
                for c in raw_calls:
                    if isinstance(c, str):
                        s_calls.add(c)
                    elif isinstance(c, dict) and "name" in c:
                        s_calls.add(c["name"])
                # If this function calls any modified symbol, it is affected
                overlap = s_calls.intersection(modified_symbol_names)
                if overlap:
                    affected_names.add(s.get("name"))
                    downstream_affected.append({
                        "file_path": rf.file_path,
                        "symbol_name": s.get("name"),
                        "symbol_type": s.get("symbol_type", "function"),
                        "depends_on": list(overlap),
                        "start_line": s.get("start_line", 1),
                        "end_line": s.get("end_line", 1),
                    })

        # 3. Identify existing test files to rerun
        tests_to_rerun: List[Dict[str, Any]] = []
        for rf in all_repo_files:
            if coverage_analyzer.is_test_file(rf.file_path):
                content = rf.content or ""
                # Check if test file tests any modified or affected symbol
                tested_targets = [name for name in affected_names if name in content]
                if tested_targets:
                    tests_to_rerun.append({
                        "test_file_path": rf.file_path,
                        "language": rf.language,
                        "targeted_symbols": tested_targets[:5],
                        "priority": "high" if any(t in modified_symbol_names for t in tested_targets) else "medium",
                    })

        # 4. Synthesize recommended regression suites for untested modified symbols
        recommended_regression_suites: List[Dict[str, Any]] = []
        tested_sym_set = {t for item in tests_to_rerun for t in item["targeted_symbols"]}

        for sym in directly_modified_symbols:
            if sym["symbol_name"] not in tested_sym_set:
                recommended_regression_suites.append({
                    "file_path": sym["file_path"],
                    "symbol_name": sym["symbol_name"],
                    "reason": "Directly modified function has no existing test in the test suite.",
                    "test_type": "regression",
                })

        return {
            "repository_id": repository.id,
            "modified_files": modified_files,
            "directly_modified_symbols_count": len(directly_modified_symbols),
            "directly_modified_symbols": directly_modified_symbols,
            "downstream_affected_symbols_count": len(downstream_affected),
            "downstream_affected_symbols": downstream_affected,
            "recommended_tests_to_rerun_count": len(tests_to_rerun),
            "recommended_tests_to_rerun": tests_to_rerun,
            "missing_regression_suites": recommended_regression_suites,
            "impact_verdict": (
                "High Impact"
                if len(downstream_affected) > 5 or len(directly_modified_symbols) > 5
                else "Moderate Impact"
                if downstream_affected or directly_modified_symbols
                else "Low Impact"
            ),
        }


regression_engine = RegressionEngine()
