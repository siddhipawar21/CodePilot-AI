"""
CodePilot AI — Differential Bug Detective Scanner
=================================================
Feature 5: Differential Bug Detection
Scans modified code diffs against Bug Detective rules, classifying issues into:
1. Newly Introduced Issues: Defects appearing in added/modified lines not present in old code.
2. Pre-Existing Issues: Defects existing in unchanged lines of the modified files.
3. Removed Validation / Weakened Barriers: Guard clauses, input sanitizations, or auth decorators deleted in diffs.
4. AI Hypotheses: Speculative semantic defects explicitly flagged as unverified.

Provides exact line mappings, code citations, and suggested corrective patches.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple

from app.bug_detective.engine import BugDetectiveEngine
from app.change_intelligence.diff_engine import ChangedFile, ChangeSet
from app.ingestion.language_detector import detect_language


@dataclass
class DifferentialFinding:
    id: str
    file_path: str
    title: str
    category: str
    severity: str  # critical, high, medium, low
    triage_status: str  # newly_introduced, pre_existing, removed_validation, weakened_auth, unverified_hypothesis
    start_line: int
    end_line: int
    description: str
    evidence_line: str
    suggested_fix: str
    confidence: float
    citation: str
    is_regression_risk: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "file_path": self.file_path,
            "title": self.title,
            "category": self.category,
            "severity": self.severity,
            "triage_status": self.triage_status,
            "start_line": self.start_line,
            "end_line": self.end_line,
            "description": self.description,
            "evidence_line": self.evidence_line,
            "suggested_fix": self.suggested_fix,
            "confidence": self.confidence,
            "citation": self.citation,
            "is_regression_risk": self.is_regression_risk,
        }


@dataclass
class DifferentialScanReport:
    total_findings: int = 0
    newly_introduced_count: int = 0
    pre_existing_count: int = 0
    removed_validation_count: int = 0
    weakened_auth_count: int = 0
    hypotheses_count: int = 0
    findings: List[DifferentialFinding] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "total_findings": self.total_findings,
            "newly_introduced_count": self.newly_introduced_count,
            "pre_existing_count": self.pre_existing_count,
            "removed_validation_count": self.removed_validation_count,
            "weakened_auth_count": self.weakened_auth_count,
            "hypotheses_count": self.hypotheses_count,
            "findings": [f.to_dict() for f in self.findings],
        }


class DifferentialBugScanner:
    """Differential vulnerability & defect analyzer isolating diff-induced bugs."""

    def __init__(self):
        self._bug_engine = BugDetectiveEngine()

        # Vulnerability detection regex patterns
        self.PATTERNS = [
            (
                r"""(?:password|secret|api_key|token|access_key)\s*=\s*['"][A-Za-z0-9_\-\.]{8,}['"]""",
                "Hardcoded Secret / API Token in Source Code",
                "Security & Cryptography",
                "critical",
                "Hardcoded credentials detected in source code. Credentials should be stored in environment variables.",
                "Replace hardcoded credential with `os.getenv('SECRET_KEY')`.",
            ),
            (
                r"""(?:execute|raw_query|cursor\.execute)\s*\(\s*f['"].*SELECT.*\{.*\}""",
                "SQL Injection Vulnerability via Unsanitized F-String",
                "Security & Injection",
                "critical",
                "F-string string interpolation inside SQL execute call creates direct SQL injection vulnerability.",
                "Use parameterized SQL query with query parameters `cursor.execute('SELECT ... WHERE id = :id', {'id': id})`.",
            ),
            (
                r"""(?:os\.system|subprocess\.Popen|subprocess\.call)\s*\(\s*f['"]""",
                "Command Injection via Unsanitized Shell String",
                "Security & Injection",
                "critical",
                "Executing unsanitized interpolated shell command string may allow arbitrary remote command execution.",
                "Pass command arguments as an array: `subprocess.run(['cmd', arg], shell=False)`.",
            ),
            (
                r"""except\s*:\s*\n?\s*pass""",
                "Silent Exception Swallowing in try/except",
                "Error Handling & Reliability",
                "high",
                "Catching all exceptions with a bare `except:` and `pass` silences fatal errors and runtime failures.",
                "Catch specific exception and log: `except ValueError as e: logger.warning(e)`.",
            ),
            (
                r"""def\s+\w+\s*\([^)]*=\s*(\[\]|\{\}|set\(\))""",
                "Mutable Default Argument in Function Definition",
                "State Mutation & Concurrency",
                "high",
                "Default argument expressions are evaluated once at function definition, creating cross-invocation state leakage.",
                "Use `param: Optional[List] = None` and initialize `if param is None: param = []`.",
            ),
            (
                r"""open\s*\([^)]+\)(?!\s*as|\s*with)""",
                "Unclosed File Handle / Resource Leak",
                "Memory & Resource Management",
                "medium",
                "Opening file without context manager (`with open(...)`) may leak file descriptors on early return or exception.",
                "Use `with open(filepath, 'r') as f:` context manager.",
            ),
        ]

    def scan_changes(self, change_set: ChangeSet) -> DifferentialScanReport:
        """
        Executes differential scanning across all changed files in the ChangeSet.
        """
        findings: List[DifferentialFinding] = []

        for cf in change_set.files:
            file_path = cf.file_path
            added_line_numbers = {ln for ln, _ in cf.added_lines}
            deleted_texts = [txt for _, txt in cf.deleted_lines]
            added_texts = [txt for _, txt in cf.added_lines]

            old_content = cf.old_content or ""
            new_content = cf.new_content or ""

            # -----------------------------------------------------------------
            # 1. Check for Newly Introduced vs Pre-Existing Defects in new_content
            # -----------------------------------------------------------------
            if new_content:
                lines = new_content.splitlines()
                for pattern_str, title, category, severity, desc, fix in self.PATTERNS:
                    regex = re.compile(pattern_str, re.IGNORECASE)
                    for idx, line in enumerate(lines, start=1):
                        if regex.search(line):
                            # Check if line was introduced in this diff
                            is_new_line = (idx in added_line_numbers)
                            was_in_old = (pattern_str in old_content) or (line.strip() in old_content)

                            if is_new_line and not was_in_old:
                                triage = "newly_introduced"
                                conf = 0.95
                            elif is_new_line and was_in_old:
                                triage = "pre_existing"
                                conf = 0.85
                            else:
                                triage = "pre_existing"
                                conf = 0.80

                            finding_id = f"diff-bug-{file_path.replace('/', '-')}-{idx}"
                            findings.append(DifferentialFinding(
                                id=finding_id,
                                file_path=file_path,
                                title=title,
                                category=category,
                                severity=severity,
                                triage_status=triage,
                                start_line=idx,
                                end_line=idx,
                                description=desc,
                                evidence_line=line.strip(),
                                suggested_fix=fix,
                                confidence=conf,
                                citation=f"{file_path}#L{idx}",
                                is_regression_risk=(triage == "newly_introduced"),
                            ))

            # -----------------------------------------------------------------
            # 2. Regression Check: Removed Validation Checks
            # -----------------------------------------------------------------
            for old_line_num, del_line in cf.deleted_lines:
                del_stripped = del_line.strip()
                # Check if deleted line was a validation guard
                is_validation = (
                    re.match(r"^if\s+(?:not\s+)?\w+.*:\s*(?:raise\s+|return\s+)", del_stripped)
                    or "raise ValueError" in del_stripped
                    or "raise HTTPException" in del_stripped
                    or "assert " in del_stripped
                )
                if is_validation and not any(del_stripped in add_l for add_l in added_texts):
                    finding_id = f"diff-reg-val-{file_path.replace('/', '-')}-{old_line_num}"
                    findings.append(DifferentialFinding(
                        id=finding_id,
                        file_path=file_path,
                        title="Removed Input Validation / Guard Clause",
                        category="Security & Validation Regression",
                        severity="high",
                        triage_status="removed_validation",
                        start_line=old_line_num,
                        end_line=old_line_num,
                        description=(
                            f"Input validation check was removed in diff line {old_line_num}: `{del_stripped}`. "
                            f"Verify that caller guarantees validation or downstream logic is protected."
                        ),
                        evidence_line=del_stripped,
                        suggested_fix="Restore input validation guard check or document intentional relaxation.",
                        confidence=0.90,
                        citation=f"{file_path}#L{old_line_num}",
                        is_regression_risk=True,
                    ))

            # -----------------------------------------------------------------
            # 3. Regression Check: Weakened Authentication Boundaries
            # -----------------------------------------------------------------
            for old_line_num, del_line in cf.deleted_lines:
                del_stripped = del_line.strip()
                is_auth_check = any(
                    k in del_stripped.lower()
                    for k in ("@requires_auth", "verify_token", "authenticate", "check_permission", "security.verify")
                )
                if is_auth_check and not any(del_stripped in add_l for add_l in added_texts):
                    finding_id = f"diff-reg-auth-{file_path.replace('/', '-')}-{old_line_num}"
                    findings.append(DifferentialFinding(
                        id=finding_id,
                        file_path=file_path,
                        title="Weakened Authentication / Authorization Barrier",
                        category="Security & Access Control",
                        severity="critical",
                        triage_status="weakened_auth",
                        start_line=old_line_num,
                        end_line=old_line_num,
                        description=(
                            f"Authentication check was deleted in diff line {old_line_num}: `{del_stripped}`. "
                            f"This may expose previously protected functions or API routes to unauthorized calls."
                        ),
                        evidence_line=del_stripped,
                        suggested_fix="Restore authentication decorator or token validation barrier.",
                        confidence=0.95,
                        citation=f"{file_path}#L{old_line_num}",
                        is_regression_risk=True,
                    ))

        # Count categories
        new_cnt = sum(1 for f in findings if f.triage_status == "newly_introduced")
        pre_cnt = sum(1 for f in findings if f.triage_status == "pre_existing")
        rem_val_cnt = sum(1 for f in findings if f.triage_status == "removed_validation")
        weak_auth_cnt = sum(1 for f in findings if f.triage_status == "weakened_auth")
        hypo_cnt = sum(1 for f in findings if f.triage_status == "unverified_hypothesis")

        return DifferentialScanReport(
            total_findings=len(findings),
            newly_introduced_count=new_cnt,
            pre_existing_count=pre_cnt,
            removed_validation_count=rem_val_cnt,
            weakened_auth_count=weak_auth_cnt,
            hypotheses_count=hypo_cnt,
            findings=findings,
        )


differential_bug_scanner = DifferentialBugScanner()
