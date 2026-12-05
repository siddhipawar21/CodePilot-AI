"""
CodePilot AI - Existing Test Quality Auditor
============================================
Audits existing test suites across the repository to detect test code smells,
weak assertions, tests lacking assertions, empty tests, missing exception checks,
excessive mocking, and duplicate test definitions.
"""

import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Set
from sqlalchemy.orm import Session

from app.core.logging import logger
from app.models.file import RepositoryFile
from app.models.repository import Repository
from app.testing.coverage_analyzer import coverage_analyzer

# Regular expressions for detection
RE_PYTHON_TEST_FUNC = re.compile(r"^\s*def\s+(test_[A-Za-z0-9_]+)\s*\(([^)]*)\):", re.MULTILINE)
RE_JS_TEST_FUNC = re.compile(r"(?:it|test)\s*\(\s*['\"`]([^'\"`]+)['\"`]\s*,\s*(?:async\s*)?\([^)]*\)\s*=>\s*\{", re.MULTILINE)
RE_JAVA_TEST_FUNC = re.compile(r"@Test(?:\s*\([^)]*\))?\s+(?:public\s+|void\s+)*(\w+)\s*\([^)]*\)", re.MULTILINE)
RE_GO_TEST_FUNC = re.compile(r"func\s+(Test[A-Za-z0-9_]+)\s*\(\s*\w+\s+\*testing\.T\s*\)", re.MULTILINE)

# Weak assertion patterns
WEAK_ASSERT_PATTERNS = [
    (re.compile(r"assert\s+True\b"), "assert True", "Asserting constant True validates nothing and always passes."),
    (re.compile(r"assert\s+1\s*==\s*1\b"), "assert 1 == 1", "Tautological assertion that always passes."),
    (re.compile(r"expect\s*\(\s*true\s*\)\s*\.\s*(?:to|toBe)\s*\(\s*true\s*\)"), "expect(true).toBe(true)", "Tautological assertion in Vitest/Jest."),
    (re.compile(r"assertTrue\s*\(\s*true\s*\)"), "assertTrue(true)", "Tautological assertion in JUnit."),
    (re.compile(r"assert\s+[a-zA-Z0-9_.]+\s+is\s+not\s+None\s*$"), "assert x is not None", "Generic non-null check without verifying state, attributes, or return values."),
    (re.compile(r"expect\s*\([^)]+\)\s*\.\s*toBeDefined\s*\(\s*\)"), "expect(x).toBeDefined()", "Weak existence check without verifying payload contents."),
]

# Assertion keywords
ASSERT_KEYWORDS_PYTHON = ["assert ", "assert\t", "self.assert", "pytest.raises", "pytest.warns"]
ASSERT_KEYWORDS_JS = ["expect(", "assert.", "assert("]
ASSERT_KEYWORDS_JAVA = ["assert", "Assertions.", "assertEquals", "assertTrue", "assertFalse", "assertThat"]
ASSERT_KEYWORDS_GO = ["t.Error", "t.Fail", "t.Fatal", "assert.", "require."]


class TestQualityFinding:
    def __init__(
        self,
        file_path: str,
        test_name: str,
        line_number: int,
        issue_type: str,
        severity: str,
        title: str,
        description: str,
        recommendation: str,
        code_snippet: str = "",
    ):
        self.file_path = file_path
        self.test_name = test_name
        self.line_number = line_number
        self.issue_type = issue_type
        self.severity = severity
        self.title = title
        self.description = description
        self.recommendation = recommendation
        self.code_snippet = code_snippet

    def to_dict(self) -> Dict[str, Any]:
        return {
            "file_path": self.file_path,
            "test_name": self.test_name,
            "line_number": self.line_number,
            "issue_type": self.issue_type,
            "severity": self.severity,
            "title": self.title,
            "description": self.description,
            "recommendation": self.recommendation,
            "code_snippet": self.code_snippet,
        }


class TestAuditor:
    """
    Scans existing test files across the repository to detect test smells,
    flaws, and anti-patterns.
    """

    def audit_repository_tests(
        self,
        db: Session,
        repository: Repository,
    ) -> Dict[str, Any]:
        """
        Runs comprehensive test code quality audit across all discovered test files.
        """
        all_files = (
            db.query(RepositoryFile)
            .filter(RepositoryFile.repository_id == repository.id)
            .all()
        )

        test_files = [f for f in all_files if coverage_analyzer.is_test_file(f.file_path)]

        findings: List[TestQualityFinding] = []
        total_tests_audited = 0
        seen_test_names: Dict[str, List[Dict[str, Any]]] = {}

        for rf in test_files:
            content = rf.content or ""
            if not content:
                continue

            lines = content.splitlines()
            file_findings, file_test_count, test_signatures = self._audit_single_file(
                file_path=rf.file_path,
                language=rf.language or "",
                lines=lines,
            )
            findings.extend(file_findings)
            total_tests_audited += file_test_count

            # Track duplicate tests across files
            for t_sig in test_signatures:
                t_name = t_sig["name"]
                if t_name not in seen_test_names:
                    seen_test_names[t_name] = []
                seen_test_names[t_name].append({
                    "file_path": rf.file_path,
                    "line": t_sig["line"],
                })

        # Check duplicate test names
        for t_name, occurrences in seen_test_names.items():
            if len(occurrences) > 1:
                first_occ = occurrences[0]
                for dup in occurrences[1:]:
                    findings.append(
                        TestQualityFinding(
                            file_path=dup["file_path"],
                            test_name=t_name,
                            line_number=dup["line"],
                            issue_type="duplicate_test",
                            severity="medium",
                            title=f"Duplicate Test Definition: `{t_name}`",
                            description=(
                                f"Test function `{t_name}` is defined multiple times across the test suite "
                                f"(also defined at `{first_occ['file_path']}:{first_occ['line']}`). "
                                "This causes silent test overwrites or shadow test execution in test runners."
                            ),
                            recommendation="Rename the test to reflect its unique scenario or consolidate common fixtures into a shared helper.",
                            code_snippet=f"def {t_name}(...):",
                        )
                    )

        # Calculate severity and quality score
        severity_counts = {"critical": 0, "high": 0, "medium": 0, "low": 0}
        issues_by_cat: Dict[str, List[Dict[str, Any]]] = {
            "weak_assertion": [],
            "no_assertions": [],
            "empty_test": [],
            "missing_exception_check": [],
            "excessive_mocking": [],
            "duplicate_test": [],
        }

        severity_penalty = {"critical": 20, "high": 10, "medium": 5, "low": 2}
        total_penalty = 0

        for f in findings:
            severity_counts[f.severity] = severity_counts.get(f.severity, 0) + 1
            cat_list = issues_by_cat.setdefault(f.issue_type, [])
            cat_list.append(f.to_dict())
            total_penalty += severity_penalty.get(f.severity, 5)

        # Baseline score starts at 100, penalized by issues found, normalized by test count
        if total_tests_audited == 0:
            quality_score = 100.0 if not test_files else 70.0
        else:
            effective_penalty = min(95.0, (total_penalty / max(1, total_tests_audited)) * 10.0)
            quality_score = round(max(5.0, 100.0 - effective_penalty), 1)

        # Sort findings by severity
        severity_rank = {"critical": 0, "high": 1, "medium": 2, "low": 3}
        findings.sort(key=lambda x: (severity_rank.get(x.severity, 4), x.file_path, x.line_number))

        return {
            "repository_id": repository.id,
            "total_test_files_audited": len(test_files),
            "total_tests_audited": total_tests_audited,
            "total_issues_found": len(findings),
            "test_quality_score": quality_score,
            "severity_breakdown": severity_counts,
            "issues_by_category": issues_by_cat,
            "findings": [f.to_dict() for f in findings],
        }

    def _audit_single_file(
        self,
        file_path: str,
        language: str,
        lines: List[str],
    ) -> tuple[List[TestQualityFinding], int, List[Dict[str, Any]]]:
        """Audits a single test file's line content."""
        findings: List[TestQualityFinding] = []
        test_signatures: List[Dict[str, Any]] = []

        content = "\n".join(lines)
        lang = language.lower()

        # Parse test blocks depending on language
        blocks = self._extract_test_blocks(lines, lang)
        test_count = len(blocks)

        for block in blocks:
            name = block["name"]
            start_line = block["start_line"]
            end_line = block["end_line"]
            body_lines = block["body_lines"]
            body_str = "\n".join(body_lines)
            test_signatures.append({"name": name, "line": start_line})

            # 1. Empty test body or pass/TODO only
            stripped_lines = [
                l.strip() for l in body_lines
                if l.strip() and not l.strip().startswith("#") and not l.strip().startswith("//")
            ]
            if not stripped_lines or (len(stripped_lines) == 1 and stripped_lines[0] in ("pass", "...", "return", "return;")):
                findings.append(
                    TestQualityFinding(
                        file_path=file_path,
                        test_name=name,
                        line_number=start_line,
                        issue_type="empty_test",
                        severity="high",
                        title=f"Empty Test Function: `{name}`",
                        description=f"Test `{name}` has an empty body (or contains only `{stripped_lines[0] if stripped_lines else 'comments'}`). It creates false test counts without exercising code.",
                        recommendation="Implement actual test assertions or remove the stub if no longer needed.",
                        code_snippet="\n".join(lines[max(0, start_line - 1) : min(len(lines), start_line + 4)]),
                    )
                )
                continue

            # 2. Check for weak assertions
            for pat, pattern_label, reason in WEAK_ASSERT_PATTERNS:
                for idx, line in enumerate(body_lines):
                    if pat.search(line):
                        findings.append(
                            TestQualityFinding(
                                file_path=file_path,
                                test_name=name,
                                line_number=start_line + idx + 1,
                                issue_type="weak_assertion",
                                severity="high" if "True" in pattern_label or "true" in pattern_label else "medium",
                                title=f"Weak Assertion Detected: `{pattern_label}`",
                                description=f"In `{name}`, line contains `{pattern_label}`: {reason}",
                                recommendation="Replace with domain-specific contract assertions checking actual return values, error types, or state mutations.",
                                code_snippet=line.strip(),
                            )
                        )

            # 3. Check for tests with NO assertions
            has_assertion = False
            assert_kws = (
                ASSERT_KEYWORDS_PYTHON if "python" in lang or file_path.endswith(".py")
                else ASSERT_KEYWORDS_JS if "typescript" in lang or "javascript" in lang or file_path.endswith((".ts", ".js", ".tsx", ".jsx"))
                else ASSERT_KEYWORDS_JAVA if "java" in lang or file_path.endswith(".java")
                else ASSERT_KEYWORDS_GO
            )

            for line in body_lines:
                if any(kw in line for kw in assert_kws):
                    has_assertion = True
                    break

            if not has_assertion:
                findings.append(
                    TestQualityFinding(
                        file_path=file_path,
                        test_name=name,
                        line_number=start_line,
                        issue_type="no_assertions",
                        severity="critical",
                        title=f"Missing Assertions in Test `{name}`",
                        description=f"Test `{name}` executes code but never asserts any conditions, status codes, or return values. It will never fail even if the underlying code is completely broken.",
                        recommendation="Add explicit `assert` statements or runner expectations validating expected output and system state.",
                        code_snippet="\n".join(lines[max(0, start_line - 1) : min(len(lines), start_line + 5)]),
                    )
                )

            # 4. Check for missing exception verification in negative test names
            name_lower = name.lower()
            is_negative_test_name = any(kw in name_lower for kw in ["error", "fail", "invalid", "exception", "unauthorized", "negative"])
            if is_negative_test_name:
                has_exception_check = any(
                    kw in body_str
                    for kw in ["pytest.raises", "assertRaises", "toThrow", "assertThrows", "catch", "t.Fatal", "t.Error", "expect("]
                )
                if not has_exception_check:
                    findings.append(
                        TestQualityFinding(
                            file_path=file_path,
                            test_name=name,
                            line_number=start_line,
                            issue_type="missing_exception_check",
                            severity="high",
                            title=f"Unchecked Exception in Negative Test `{name}`",
                            description=(
                                f"Test name `{name}` suggests negative error handling verification, "
                                "but does not use `pytest.raises(...)` or equivalent exception assertion matcher."
                            ),
                            recommendation="Wrap the triggering invocation with `pytest.raises(<ExpectedException>)` to verify error behavior.",
                            code_snippet=body_lines[0].strip() if body_lines else "",
                        )
                    )

            # 5. Check for excessive mocking
            mock_count = sum(
                1 for l in body_lines
                if any(m in l for m in ["@patch", "mock.patch", "mocker.patch", "jest.mock", "vi.mock", "Mockito.when", "monkeypatch.setattr"])
            )
            has_mock_verify = any(
                mv in body_str
                for mv in ["assert_called", "called_once", "toHaveBeenCalled", "verify(", "assert_any_call"]
            )
            if mock_count >= 3 and not has_mock_verify:
                findings.append(
                    TestQualityFinding(
                        file_path=file_path,
                        test_name=name,
                        line_number=start_line,
                        issue_type="excessive_mocking",
                        severity="medium",
                        title=f"Excessive Unverified Mocking ({mock_count} mocks)",
                        description=(
                            f"Test `{name}` defines {mock_count} mocks without asserting that the mocks were actually invoked. "
                            "This creates fragile tests that may test the mocks rather than the real production logic."
                        ),
                        recommendation="Verify mock invocation arguments with `assert_called_once_with(...)` or refactor towards testing real collaborating units.",
                        code_snippet=body_lines[0].strip() if body_lines else "",
                    )
                )

        return findings, test_count, test_signatures

    def _extract_test_blocks(self, lines: List[str], language: str) -> List[Dict[str, Any]]:
        """Extracts individual test function/method blocks with lines."""
        blocks: List[Dict[str, Any]] = []
        n = len(lines)
        lang = (language or "").lower()

        # 1. Python test functions
        if "python" in lang or any(re.match(r"^\s*def\s+test_", l) for l in lines):
            for i, line in enumerate(lines):
                m = re.match(r"^\s*def\s+(test_[A-Za-z0-9_]+)\s*\(", line)
                if m:
                    t_name = m.group(1)
                    start_line = i + 1
                    base_indent = len(line) - len(line.lstrip())
                    body_lines = []
                    end_line = start_line
                    for j in range(i + 1, n):
                        next_l = lines[j]
                        if not next_l.strip():
                            continue
                        next_indent = len(next_l) - len(next_l.lstrip())
                        if next_indent <= base_indent:
                            break
                        body_lines.append(next_l)
                        end_line = j + 1
                    blocks.append({
                        "name": t_name,
                        "start_line": start_line,
                        "end_line": end_line,
                        "body_lines": body_lines,
                    })
            return blocks

        # 2. JS/TS test blocks
        if "typescript" in lang or "javascript" in lang or any(re.search(r"\b(?:it|test)\s*\(", l) for l in lines):
            for i, line in enumerate(lines):
                m = re.search(r"\b(?:it|test)\s*\(\s*['\"`]([^'\"`]+)['\"`]", line)
                if m:
                    t_name = m.group(1)
                    start_line = i + 1
                    body_lines = lines[i + 1 : min(n, i + 30)]
                    blocks.append({
                        "name": t_name,
                        "start_line": start_line,
                        "end_line": min(n, i + 30),
                        "body_lines": body_lines,
                    })
            return blocks

        # 3. Java test methods
        if "java" in lang or any("@Test" in l for l in lines):
            for i, line in enumerate(lines):
                if "@Test" in line:
                    start_line = i + 1
                    t_name = "test_method"
                    for k in range(i + 1, min(n, i + 4)):
                        sig_m = re.search(r"(?:public\s+|void\s+)*(\w+)\s*\([^)]*\)", lines[k])
                        if sig_m and sig_m.group(1) not in ("public", "void", "static"):
                            t_name = sig_m.group(1)
                            break
                    body_lines = lines[i + 1 : min(n, i + 35)]
                    blocks.append({
                        "name": t_name,
                        "start_line": start_line,
                        "end_line": min(n, i + 35),
                        "body_lines": body_lines,
                    })
            return blocks

        # 4. Go test functions
        if "go" in lang or any(re.match(r"^func\s+Test", l) for l in lines):
            for i, line in enumerate(lines):
                m = re.match(r"^func\s+(Test[A-Za-z0-9_]+)\s*\(", line)
                if m:
                    t_name = m.group(1)
                    start_line = i + 1
                    body_lines = lines[i + 1 : min(n, i + 35)]
                    blocks.append({
                        "name": t_name,
                        "start_line": start_line,
                        "end_line": min(n, i + 35),
                        "body_lines": body_lines,
                    })
            return blocks

        return blocks


test_auditor = TestAuditor()
