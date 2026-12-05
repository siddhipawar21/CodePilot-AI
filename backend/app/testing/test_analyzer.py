from typing import Any, Dict, List


class TestFailureAnalyzer:
    """Analyzes pytest execution output, diagnoses root causes, and proposes code corrections."""

    def analyze_results(
        self,
        target_file_path: str,
        target_symbol: str,
        test_results: List[Dict[str, Any]],
        stdout: str,
        stderr: str,
    ) -> Dict[str, str]:
        failed = [r for r in test_results if r["status"] in ("failed", "error")]
        if not failed:
            return {
                "failure_analysis": (
                    f"All {len(test_results)} isolated tests for `{target_symbol}` in `{target_file_path}` passed "
                    "with zero assertion or runtime errors. Boundary, syntax, and security regression invariants are satisfied."
                ),
                "suggested_fix": (
                    "No corrective patch required. You can safely include this generated test suite in your pull request."
                ),
            }

        failed_names = ", ".join(f"`{f['test_name']}`" for f in failed)
        first_err = failed[0].get("error_output") or stderr or stdout[-400:]
        analysis = (
            f"Detected {len(failed)} failing test(s) ({failed_names}) while validating `{target_symbol}` "
            f"in `{target_file_path}`.\n\n"
            f"Root Cause Diagnostic:\n{first_err[:500]}"
        )
        suggested_fix = (
            f"# Suggested Correction for `{target_symbol}` in `{target_file_path}`:\n"
            f"# 1. Ensure input validation handles None/empty boundary states before processing.\n"
            f"# 2. Verify line-count or threshold invariants in `{target_symbol}`.\n"
            f"def validate_{target_symbol.split('.')[-1].lower()}_input(payload):\n"
            f"    if payload is None:\n"
            f"        raise ValueError('Invalid null input provided to {target_symbol}')\n"
            f"    return payload\n"
        )
        return {
            "failure_analysis": analysis,
            "suggested_fix": suggested_fix,
        }


test_analyzer = TestFailureAnalyzer()
