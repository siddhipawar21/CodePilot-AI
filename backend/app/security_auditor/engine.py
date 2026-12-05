"""
CodePilot AI — Phase 7: AI Security Auditor
===========================================
Repository-aware deterministic security analysis engine.
Detects 12 core vulnerability categories across source code, configs, and dependencies:
 1. Hardcoded secrets (strictly REDACTED in evidence, logs, and API output)
 2. Insecure authentication
 3. Broken authorization
 4. SQL injection patterns
 5. Cross-site scripting (XSS) patterns
 6. Unsafe deserialization / dynamic code execution
 7. Path traversal
 8. Command injection
 9. Insecure file handling
10. Insecure cryptographic practices
11. Dangerous configuration
12. Vulnerable dependency versions (deterministic advisory table)

Uses deterministic pattern & AST/context rules as the source of truth.
Never exposes actual detected secret values. Never automatically modifies source code.
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.core.security import redact_secrets
from app.models.execution import SecurityAuditRecord
from app.models.file import RepositoryFile
from app.models.repository import Repository


# Curated deterministic advisory catalog for commonly vulnerable package ranges
# Format: (package_lower, affected_below_tuple, cve_id, severity, summary, fix)
KNOWN_DEPENDENCY_ADVISORIES: List[Tuple[str, Tuple[int, ...], str, str, str, str]] = [
    ("pyyaml", (5, 4), "CVE-2020-14343", "critical", "Arbitrary code execution via yaml.FullLoader/unsafe load.", "Upgrade PyYAML >= 6.0.1 and use yaml.safe_load()."),
    ("django", (4, 2, 11), "CVE-2024-27351", "high", "Potential ReDoS / security advisories in older Django releases.", "Upgrade Django to latest 4.2 LTS or 5.x patch release."),
    ("flask", (2, 3, 2), "CVE-2023-30861", "high", "Possible disclosure of permanent session cookie due to missing Vary: Cookie header.", "Upgrade Flask >= 2.3.2 / 3.x."),
    ("fastapi", (0, 109, 1), "CVE-2024-24762", "high", "python-multipart ReDoS exposure in older FastAPI dependency ranges.", "Upgrade FastAPI >= 0.110.0 and python-multipart >= 0.0.7."),
    ("requests", (2, 31, 0), "CVE-2023-32681", "medium", "Unintended leak of Proxy-Authorization header on redirect.", "Upgrade requests >= 2.31.0."),
    ("urllib3", (2, 0, 7), "CVE-2023-45803", "medium", "Request body not stripped on HTTP 303 redirect.", "Upgrade urllib3 >= 2.0.7."),
    ("cryptography", (42, 0, 4), "CVE-2024-26130", "high", "NULL pointer dereference in PKCS#12 parsing.", "Upgrade cryptography >= 42.0.4."),
    ("pillow", (10, 2, 0), "CVE-2023-50447", "critical", "Arbitrary code execution via PIL.ImageMath.eval.", "Upgrade Pillow >= 10.2.0."),
    ("jinja2", (3, 1, 3), "CVE-2024-22195", "medium", "XSS via xmlattr filter when keys contain spaces.", "Upgrade Jinja2 >= 3.1.3."),
    ("lodash", (4, 17, 21), "CVE-2021-23337", "high", "Command injection via template function and prototype pollution.", "Upgrade lodash >= 4.17.21."),
    ("axios", (1, 6, 0), "CVE-2023-45857", "medium", "Exposure of XSRF-TOKEN cookie to third-party hosts.", "Upgrade axios >= 1.6.0."),
    ("next", (14, 1, 1), "CVE-2024-34351", "high", "Server-Side Request Forgery (SSRF) in Server Actions.", "Upgrade Next.js >= 14.2.x."),
    ("express", (4, 19, 2), "CVE-2024-29041", "medium", "Open redirect vulnerability in malformed URLs.", "Upgrade express >= 4.19.2."),
    ("jsonwebtoken", (9, 0, 0), "CVE-2022-23529", "high", "Insecure secretOrPublicKey handling in older jsonwebtoken.", "Upgrade jsonwebtoken >= 9.0.0."),
    ("sqlalchemy", (1, 4, 49), "ADVISORY-OLD-ORM", "low", "Legacy SQLAlchemy 1.x series; consider upgrading to 2.0 with strict typing.", "Upgrade SQLAlchemy >= 2.0.x."),
]


def _parse_version_tuple(version_str: str) -> Optional[Tuple[int, ...]]:
    cleaned = re.sub(r'^[^0-9]*', '', version_str.strip())
    nums = re.findall(r'\d+', cleaned)
    if not nums:
        return None
    return tuple(int(n) for n in nums[:3])


def _redact_evidence_line(line: str, is_secret_rule: bool = False) -> str:
    """Guarantees actual secrets are NEVER exposed in evidence, DB, or frontend."""
    redacted = redact_secrets(line.strip())
    if is_secret_rule:
        # Mask any quoted string literal or assignment value on secret-bearing lines
        redacted = re.sub(r'(["\'])[A-Za-z0-9_\-./+=:@]{8,}\1', r'\1[REDACTED_SECRET]\1', redacted)
        redacted = re.sub(r'(=\s*)([^\s,;)"\']{8,})', r'\1[REDACTED_SECRET]', redacted)
    return redacted[:240]


SECURITY_RULES: List[Dict[str, Any]] = [
    # 1. Hardcoded Secrets
    {
        "rule_id": "SEC-001",
        "category": "Hardcoded Secrets",
        "severity": "critical",
        "cwe": "CWE-798",
        "confidence": "high",
        "is_secret": True,
        "pattern": re.compile(
            r'(?:(?:api_key|apikey|secret_key|aws_secret_access_key|private_key|auth_token|jwt_secret|db_password|password)\s*[:=]\s*["\'][A-Za-z0-9_\-./+=]{12,}["\']|sk-[A-Za-z0-9\-_]{16,}|ghp_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----)',
            re.IGNORECASE,
        ),
        "explanation": "Potential hardcoded secret, token, or private credential found directly in source code.",
        "impact": "Credentials committed to version control can be extracted by anyone with repository access, enabling full account or infrastructure compromise.",
        "recommended_fix": "Immediately revoke/rotate the credential and load it from environment variables (e.g., os.getenv / secret manager).",
    },
    # 2. Insecure Authentication
    {
        "rule_id": "SEC-002",
        "category": "Insecure Authentication",
        "severity": "high",
        "cwe": "CWE-287",
        "confidence": "high",
        "pattern": re.compile(
            r'(?:algorithms\s*=\s*\[\s*["\']none["\']\s*\]|verify_signature["\']?\s*[:=]\s*False|password\s*==\s*["\'][^"\']+["\']|if\s+password\s*==\s*user\.password)',
            re.IGNORECASE,
        ),
        "explanation": "Insecure authentication check detected (disabled JWT signature verification, 'none' algorithm, or plaintext password comparison).",
        "impact": "Attackers can forge authentication tokens or bypass login controls entirely.",
        "recommended_fix": "Verify JWT signatures with an explicit strong algorithm (HS256/RS256) and compare passwords using constant-time bcrypt/argon2 verification.",
    },
    # 3. Broken Authorization
    {
        "rule_id": "SEC-003",
        "category": "Broken Authorization",
        "severity": "high",
        "cwe": "CWE-862",
        "confidence": "medium",
        "pattern": re.compile(
            r'(?:@app\.(?:delete|put)\(["\'][^"\']*(?:admin|users|delete|role|billing)[^"\']*["\']|is_admin\s*=\s*request\.(?:args|json|form|body)|role\s*=\s*(?:payload|request)\.(?:get\(["\']role|role))',
            re.IGNORECASE,
        ),
        "explanation": "Privileged endpoint or role assignment trusts client-supplied parameters or lacks explicit server-side authorization enforcement.",
        "impact": "Privilege escalation or unauthorized deletion/modification of other users' resources (IDOR/BOLA).",
        "recommended_fix": "Derive user identity and role exclusively from verified server-side session/JWT claims and enforce RBAC via dependency guards.",
    },
    # 4. SQL Injection
    {
        "rule_id": "SEC-004",
        "category": "SQL Injection",
        "severity": "critical",
        "cwe": "CWE-89",
        "confidence": "high",
        "pattern": re.compile(
            r'(?:\.execute\(\s*f["\'][^"\']*(?:SELECT|INSERT|UPDATE|DELETE|DROP)[^"\']*\{|\.execute\(\s*["\'][^"\']*(?:SELECT|INSERT|UPDATE|DELETE)[^"\']*["\']\s*(?:%|\+|\.format)|cursor\.execute\(\s*[^,)]+\+)',
            re.IGNORECASE,
        ),
        "explanation": "Dynamic SQL query constructed via string interpolation/concatenation passed to execute().",
        "impact": "Allows attackers to manipulate SQL query logic, exfiltrate entire database tables, or execute destructive statements.",
        "recommended_fix": "Use parameterized queries (e.g., SQLAlchemy bind parameters `:param` or DB-API `%s` / `?` placeholders).",
    },
    # 5. Cross-Site Scripting (XSS)
    {
        "rule_id": "SEC-005",
        "category": "Cross-Site Scripting (XSS)",
        "severity": "high",
        "cwe": "CWE-79",
        "confidence": "high",
        "pattern": re.compile(
            r'(?:dangerouslySetInnerHTML\s*=\s*\{\{|innerHTML\s*=|document\.write\(|v-html\s*=|Markup\([^)]*\+)',
        ),
        "explanation": "Unsanitized HTML injection sink detected in frontend or template rendering code.",
        "impact": "Malicious scripts injected into rendered content can steal session tokens, hijack user accounts, or deface the UI.",
        "recommended_fix": "Use safe framework text binding (JSX `{text}`) or sanitize HTML with DOMPurify before rendering.",
    },
    # 6. Unsafe Deserialization / Dynamic Execution
    {
        "rule_id": "SEC-006",
        "category": "Unsafe Deserialization",
        "severity": "critical",
        "cwe": "CWE-502",
        "confidence": "high",
        "pattern": re.compile(
            r'(?:pickle\.loads?\(|marshal\.loads?\(|yaml\.load\([^)]*(?!SafeLoader)|shelve\.open\(|(?<!\w)eval\([^)]*(?:input|request|data|user|payload|body)|(?<!\w)exec\([^)]*(?:input|request|data|user|payload))',
        ),
        "explanation": "Unsafe deserialization or dynamic code execution (`pickle`, `yaml.load`, `eval`/`exec`) detected.",
        "impact": "Processing untrusted data through unsafe deserializers can lead directly to Remote Code Execution (RCE).",
        "recommended_fix": "Use `json.loads()` or `yaml.safe_load()` instead of pickle/unsafe YAML, and eliminate `eval()`/`exec()` on dynamic inputs.",
    },
    # 7. Path Traversal
    {
        "rule_id": "SEC-007",
        "category": "Path Traversal",
        "severity": "high",
        "cwe": "CWE-22",
        "confidence": "medium",
        "pattern": re.compile(
            r'(?:open\(\s*(?:f["\'][^"\']*\{(?:file|path|filename|name|user)|os\.path\.join\([^)]*(?:request|param|filename|user_path))|send_file\(\s*(?:request|f["\']))',
            re.IGNORECASE,
        ),
        "explanation": "File system access uses dynamically interpolated path segments without verified path canonicalization.",
        "impact": "Attackers can pass `../../etc/passwd` or `../.env` payloads to read or overwrite arbitrary files outside the intended directory.",
        "recommended_fix": "Resolve paths via `Path(base, user_path).resolve()` and enforce `.is_relative_to(base.resolve())` before opening.",
    },
    # 8. Command Injection
    {
        "rule_id": "SEC-008",
        "category": "Command Injection",
        "severity": "critical",
        "cwe": "CWE-78",
        "confidence": "high",
        "pattern": re.compile(
            r'(?:subprocess\.(?:run|Popen|call|check_output)\([^)]*shell\s*=\s*True|os\.system\(|os\.popen\(|child_process\.exec\()',
        ),
        "explanation": "Shell command execution (`shell=True`, `os.system`, `child_process.exec`) detected.",
        "impact": "If any user-influenced string reaches the command line, attackers can inject arbitrary OS commands (`;`, `&&`, `|`).",
        "recommended_fix": "Pass commands as argument arrays with `shell=False` (or `execFile` in Node.js) and strictly allowlist parameters.",
    },
    # 9. Insecure File Handling
    {
        "rule_id": "SEC-009",
        "category": "Insecure File Handling",
        "severity": "medium",
        "cwe": "CWE-732",
        "confidence": "medium",
        "pattern": re.compile(
            r'(?:os\.chmod\([^,]+,\s*0o?777|tempfile\.mktemp\(|open\(\s*["\']/tmp/[^"\']+["\']\s*,\s*["\']w)',
        ),
        "explanation": "Insecure file permission (`0o777`) or predictable temporary file creation (`mktemp` / hardcoded `/tmp/`) detected.",
        "impact": "World-writable permissions or predictable temp paths enable symlink attacks and local privilege escalation.",
        "recommended_fix": "Use `tempfile.NamedTemporaryFile` or `TemporaryDirectory` with restrictive permissions (`0o600`/`0o700`).",
    },
    # 10. Insecure Cryptography
    {
        "rule_id": "SEC-010",
        "category": "Insecure Cryptographic Practices",
        "severity": "medium",
        "cwe": "CWE-327",
        "confidence": "high",
        "pattern": re.compile(
            r'(?:hashlib\.(?:md5|sha1)\([^)]*(?:pass|pwd|secret|token|auth)|Crypto\.Cipher\.(?:DES|ARC4)|random\.(?:choice|randint|random)\([^)]*(?:token|secret|key|pass|otp))',
            re.IGNORECASE,
        ),
        "explanation": "Weak hash function (MD5/SHA1), broken cipher (DES/RC4), or non-cryptographic RNG (`random`) used in security-sensitive context.",
        "impact": "Fast/broken hashes and predictable pseudo-random generators allow brute-forcing passwords or predicting session tokens.",
        "recommended_fix": "Use `argon2`/`bcrypt` for passwords, `SHA-256`/`AES-GCM` for general crypto, and Python's `secrets` module for tokens.",
    },
    # 11. Dangerous Configuration
    {
        "rule_id": "SEC-011",
        "category": "Dangerous Configuration",
        "severity": "medium",
        "cwe": "CWE-16",
        "confidence": "medium",
        "pattern": re.compile(
            r'(?:verify\s*=\s*False|rejectUnauthorized\s*:\s*false|DEBUG\s*=\s*True|allow_origins\s*=\s*\[[^\]]*["\']\*["\'][^\]]*\].*allow_credentials\s*=\s*True|app\.run\([^)]*debug\s*=\s*True)',
            re.IGNORECASE,
        ),
        "explanation": "Permissive or insecure runtime configuration detected (TLS verification disabled, wildcard CORS with credentials, or debug mode enabled).",
        "impact": "Exposes stack traces, enables Man-in-the-Middle attacks, or allows cross-origin credentialed requests from untrusted sites.",
        "recommended_fix": "Enable TLS certificate verification (`verify=True`), explicitly allowlist trusted origins, and disable debug mode in production.",
    },
]

# Files/paths that should not trigger false positives for security rule definitions themselves
IGNORE_TEST_OR_RULE_FILES = ("security_auditor/engine.py", "test_security_auditor.py")


class SecurityAuditorEngine:
    """
    Deterministic multi-category security scanner for indexed repositories.
    Persists results to `security_audit_records` without modifying source code or exposing secrets.
    """

    def _scan_dependencies(self, files: List[RepositoryFile]) -> List[Dict[str, Any]]:
        advisories: List[Dict[str, Any]] = []
        for rf in files:
            fname = Path(rf.file_path).name.lower()
            content = rf.content or ""
            if fname == "requirements.txt" or fname.endswith("requirements.txt"):
                for line_no, raw_line in enumerate(content.splitlines(), start=1):
                    line = raw_line.strip()
                    if not line or line.startswith("#"):
                        continue
                    m = re.match(r'^([A-Za-z0-9_\-\.]+)\s*(?:==|<=|~=)\s*([0-9][A-Za-z0-9\.\-]+)', line)
                    if not m:
                        continue
                    pkg = m.group(1).lower()
                    ver = m.group(2)
                    ver_tuple = _parse_version_tuple(ver)
                    if not ver_tuple:
                        continue
                    for adv_pkg, min_safe, cve, sev, summary, fix in KNOWN_DEPENDENCY_ADVISORIES:
                        if pkg == adv_pkg and ver_tuple < min_safe:
                            advisories.append(
                                {
                                    "id": f"DEP-{len(advisories)+1}",
                                    "rule_id": "SEC-012",
                                    "category": "Vulnerable Dependencies",
                                    "severity": sev,
                                    "cwe": cve,
                                    "confidence": "high",
                                    "file_path": rf.file_path,
                                    "line_number": line_no,
                                    "end_line": line_no,
                                    "package": pkg,
                                    "detected_version": ver,
                                    "explanation": f"Package `{pkg}=={ver}` is below safe advisory threshold ({cve}): {summary}",
                                    "evidence": line[:160],
                                    "impact": "Known publicly disclosed vulnerability in third-party dependency.",
                                    "recommended_fix": fix,
                                }
                            )
            elif fname == "package.json":
                try:
                    pkg_json = json.loads(content)
                except Exception:
                    continue
                lines = content.splitlines()
                all_deps: Dict[str, str] = {}
                for sec in ("dependencies", "devDependencies"):
                    if isinstance(pkg_json.get(sec), dict):
                        all_deps.update(pkg_json[sec])
                for pkg, ver_spec in all_deps.items():
                    ver_tuple = _parse_version_tuple(str(ver_spec))
                    if not ver_tuple:
                        continue
                    for adv_pkg, min_safe, cve, sev, summary, fix in KNOWN_DEPENDENCY_ADVISORIES:
                        if pkg.lower() == adv_pkg and ver_tuple < min_safe:
                            # Locate line number in package.json
                            lno = 1
                            for idx, l in enumerate(lines, start=1):
                                if f'"{pkg}"' in l:
                                    lno = idx
                                    break
                            advisories.append(
                                {
                                    "id": f"DEP-{len(advisories)+1}",
                                    "rule_id": "SEC-012",
                                    "category": "Vulnerable Dependencies",
                                    "severity": sev,
                                    "cwe": cve,
                                    "confidence": "high",
                                    "file_path": rf.file_path,
                                    "line_number": lno,
                                    "end_line": lno,
                                    "package": pkg,
                                    "detected_version": str(ver_spec),
                                    "explanation": f"NPM package `{pkg}@{ver_spec}` matches advisory {cve}: {summary}",
                                    "evidence": f'"{pkg}": "{ver_spec}"',
                                    "impact": "Known publicly disclosed vulnerability in frontend/Node dependency.",
                                    "recommended_fix": fix,
                                }
                            )
        return advisories

    def scan_file_content(self, file_path: str, content: str) -> List[Dict[str, Any]]:
        """Reusable file-level security scan (also callable from Code Review & Agent Mode)."""
        norm_fp = file_path.replace("\\", "/").lower()
        if any(ign in norm_fp for ign in IGNORE_TEST_OR_RULE_FILES):
            return []
        if norm_fp.endswith((".md", ".txt", ".lock", ".svg", ".png", ".css")):
            return []

        findings: List[Dict[str, Any]] = []
        lines = (content or "").splitlines()

        # Check multi-line CORS wildcard + allow_credentials specifically
        if "allow_origins" in content and '"*"' in content and "allow_credentials=True" in content:
            lno = next((i for i, l in enumerate(lines, start=1) if "allow_origins" in l), 1)
            findings.append(
                {
                    "rule_id": "SEC-011",
                    "category": "Dangerous Configuration",
                    "severity": "medium",
                    "cwe": "CWE-942",
                    "confidence": "high",
                    "file_path": file_path,
                    "line_number": lno,
                    "end_line": min(len(lines), lno + 3),
                    "explanation": "CORS configuration permits wildcard origin (`*`) alongside `allow_credentials=True`.",
                    "evidence": _redact_evidence_line(lines[lno - 1]),
                    "impact": "Browsers or permissive proxies may allow untrusted origins to perform credentialed cross-origin requests.",
                    "recommended_fix": "Restrict `allow_origins` to explicit trusted frontend domains when `allow_credentials=True` is set.",
                }
            )

        for idx, line in enumerate(lines, start=1):
            stripped = line.strip()
            if not stripped or stripped.startswith(("#", "//", "/*", "*")):
                continue
            # Ignore obvious placeholder examples in .env.example or test mocks labeled placeholder
            lower_line = stripped.lower()
            for rule in SECURITY_RULES:
                if rule["pattern"].search(line):
                    if rule.get("is_secret") and any(
                        ph in lower_line for ph in ("example", "placeholder", "your_", "changeme", "redacted", "dummy", "<your")
                    ):
                        continue
                    # Avoid duplicate CORS finding on same line
                    if rule["rule_id"] == "SEC-011" and any(
                        f["rule_id"] == "SEC-011" and f["line_number"] == idx for f in findings
                    ):
                        continue
                    findings.append(
                        {
                            "rule_id": rule["rule_id"],
                            "category": rule["category"],
                            "severity": rule["severity"],
                            "cwe": rule["cwe"],
                            "confidence": rule["confidence"],
                            "file_path": file_path,
                            "line_number": idx,
                            "end_line": idx,
                            "explanation": rule["explanation"],
                            "evidence": _redact_evidence_line(line, is_secret_rule=bool(rule.get("is_secret"))),
                            "impact": rule["impact"],
                            "recommended_fix": rule["recommended_fix"],
                        }
                    )
        return findings

    def scan_repository(self, db: Session, repository: Repository) -> SecurityAuditRecord:
        files = (
            db.query(RepositoryFile)
            .filter(RepositoryFile.repository_id == repository.id)
            .order_by(RepositoryFile.file_path.asc())
            .all()
        )

        all_findings: List[Dict[str, Any]] = []
        for rf in files:
            # Skip test files for source-code secret/injection false positives unless it's a real secret
            is_test_file = rf.module_role == "test" or "/tests/" in rf.file_path.replace("\\", "/").lower()
            file_findings = self.scan_file_content(rf.file_path, rf.content or "")
            for ff in file_findings:
                if is_test_file and ff["rule_id"] != "SEC-001":
                    continue
                ff["id"] = f"SEC-F-{len(all_findings) + 1}"
                all_findings.append(ff)

        dep_advisories = self._scan_dependencies(files)
        for adv in dep_advisories:
            all_findings.append(adv)

        # Sort findings by severity descending
        sev_order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
        all_findings.sort(key=lambda f: (sev_order.get(f["severity"], 4), f["file_path"], f["line_number"]))

        critical = sum(1 for f in all_findings if f["severity"] == "critical")
        high = sum(1 for f in all_findings if f["severity"] == "high")
        medium = sum(1 for f in all_findings if f["severity"] == "medium")
        low = sum(1 for f in all_findings if f["severity"] == "low")

        category_breakdown: Dict[str, int] = defaultdict(int)
        for f in all_findings:
            category_breakdown[f["category"]] += 1

        # Deterministic security score (0-100, higher is safer)
        penalty = min(100, critical * 22 + high * 12 + medium * 5 + low * 2)
        security_score = round(max(0.0, 100.0 - penalty), 1)

        if critical > 0 or security_score < 40:
            risk_level = "critical"
        elif high > 0 or security_score < 65:
            risk_level = "high"
        elif medium > 0 or security_score < 85:
            risk_level = "medium"
        else:
            risk_level = "low"

        summary = (
            f"Scanned {len(files)} repository files across 12 deterministic security categories. "
            f"Found {len(all_findings)} finding(s): {critical} critical, {high} high, {medium} medium, {low} low. "
            f"Overall Security Score: {security_score}/100 ({risk_level.upper()} risk). "
            f"All detected credential values are strictly redacted."
        )

        record = SecurityAuditRecord(
            repository_id=repository.id,
            security_score=security_score,
            risk_level=risk_level,
            files_scanned=len(files),
            total_findings=len(all_findings),
            critical_count=critical,
            high_count=high,
            medium_count=medium,
            low_count=low,
            findings=all_findings[:150],
            category_breakdown=dict(category_breakdown),
            dependency_advisories=dep_advisories,
            summary=summary,
        )
        db.add(record)
        db.commit()
        db.refresh(record)
        return record

    def serialize_record(self, rec: SecurityAuditRecord) -> Dict[str, Any]:
        return {
            "id": rec.id,
            "repository_id": rec.repository_id,
            "security_score": rec.security_score,
            "risk_level": rec.risk_level,
            "files_scanned": rec.files_scanned,
            "total_findings": rec.total_findings,
            "critical_count": rec.critical_count,
            "high_count": rec.high_count,
            "medium_count": rec.medium_count,
            "low_count": rec.low_count,
            "findings": rec.findings or [],
            "category_breakdown": rec.category_breakdown or {},
            "dependency_advisories": rec.dependency_advisories or [],
            "summary": rec.summary,
            "created_at": rec.created_at.isoformat() if rec.created_at else None,
        }


security_auditor = SecurityAuditorEngine()
