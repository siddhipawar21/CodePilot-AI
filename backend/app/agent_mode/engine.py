"""
CodePilot AI — Phase 9: CodePilot Agent Mode (Signature Feature)
================================================================
End-to-end human-in-the-loop autonomous software engineering agent:
1. Natural-language task understanding
2. Repository context retrieval via Hybrid RAG
3. Architecture & dependency impact inspection
4. Step-by-step implementation plan & risk analysis
5. Multi-file patch generation & exact unified diffs
6. Pre-flight Bug Detective, Security Auditor & Code Review checks
7. Backend-controlled cryptographic human approval (SHA-256 bound to exact patch content)
8. Isolated workspace patch application (NEVER modifies production files)
9. TestForge AI 2.0 regression test generation with separate explicit test approval
10. Restricted isolated test execution & failure diagnosis
11. MCP Pull Request proposal creation (strictly requires human approval)
"""

from __future__ import annotations

import difflib
import hashlib
import json
import re
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.architecture.analyzer import architecture_analyzer
from app.bug_detective.engine import bug_detective_engine
from app.code_review.agent import code_review_agent
from app.core.config import settings
from app.core.logging import logger
from app.core.security import redact_secrets
from app.mcp.approval import approval_manager
from app.models.execution import AgentPatchApproval, AgentTaskRecord, TestApproval
from app.models.file import RepositoryFile
from app.models.repository import Repository
from app.rag.retriever import retriever
from app.security_auditor.engine import security_auditor
from app.services.ai_service import AIServiceError, ai_service
from app.testing.test_executor import test_executor
from app.testing.test_generator import test_generator


def compute_patch_hash(patches: List[Dict[str, Any]]) -> str:
    """Deterministic SHA-256 content hash binding human approval to exact patch content."""
    canonical = json.dumps(
        [
            {
                "file_path": p.get("file_path", ""),
                "action": p.get("action", "modify"),
                "patched_content": p.get("patched_content", ""),
            }
            for p in patches
        ],
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def build_unified_diff(file_path: str, original: str, patched: str) -> str:
    diff_lines = list(
        difflib.unified_diff(
            (original or "").splitlines(keepends=False),
            (patched or "").splitlines(keepends=False),
            fromfile=f"a/{file_path}",
            tofile=f"b/{file_path}",
            lineterm="",
        )
    )
    return "\n".join(diff_lines)


def _sanitize_rel_path(path_str: str) -> str:
    clean = (path_str or "").replace("\\", "/").strip().lstrip("/")
    if not clean or ".." in clean.split("/") or clean.startswith("/"):
        raise ValueError(f"Unsafe file path rejected: '{path_str}'")
    return clean


class CodePilotAgentEngine:
    """Orchestrates the full human-approved CodePilot Agent Mode lifecycle."""

    def _classify_intent(self, prompt: str) -> str:
        low = prompt.lower()
        if any(k in low for k in ("fix", "bug", "error", "issue", "vulnerability", "security", "sanitize", "guard", "validation")):
            return "bug_or_security_fix"
        if any(k in low for k in ("auth", "oauth", "google", "login", "jwt", "rbac")):
            return "auth_feature"
        if any(k in low for k in ("test", "coverage", "regression")):
            return "testing_enhancement"
        return "feature_implementation"

    def _deterministic_source_patch(
        self,
        prompt: str,
        intent: str,
        target_files: List[RepositoryFile],
        repo: Repository,
    ) -> List[Dict[str, Any]]:
        """
        Generates real, syntactically sound, source-aware code patches from actual repository files
        (used as deterministic fallback or when LLM is offline/unavailable).
        """
        patches: List[Dict[str, Any]] = []
        primary_py = next((rf for rf in target_files if rf.file_path.endswith(".py") and rf.module_role != "test"), None)
        primary_ts = next((rf for rf in target_files if rf.file_path.endswith((".ts", ".tsx")) and rf.module_role != "test"), None)

        if intent == "bug_or_security_fix" and primary_py:
            orig = primary_py.content or ""
            patched = orig
            changes_made: List[str] = []

            # 1. Fix subprocess shell=True -> shell=False
            if "shell=True" in patched:
                patched = patched.replace("shell=True", "shell=False")
                changes_made.append("Replaced unsafe `shell=True` with `shell=False` to prevent command injection")

            # 2. Fix bare except: -> except Exception as exc:
            if re.search(r'^\s*except\s*:\s*$', patched, re.MULTILINE):
                patched = re.sub(r'^(\s*)except\s*:\s*$', r'\1except Exception:', patched, flags=re.MULTILINE)
                changes_made.append("Replaced bare `except:` clause with explicit `except Exception:`")

            # 3. Fix yaml.load without SafeLoader -> yaml.safe_load
            if "yaml.load(" in patched and "SafeLoader" not in patched:
                patched = patched.replace("yaml.load(", "yaml.safe_load(")
                changes_made.append("Replaced unsafe `yaml.load()` with `yaml.safe_load()`")

            # 4. Fix md5 password hashing -> sha256
            if "hashlib.md5(" in patched:
                patched = patched.replace("hashlib.md5(", "hashlib.sha256(")
                changes_made.append("Upgraded weak `hashlib.md5()` call to `hashlib.sha256()`")

            # 5. Fix unguarded division by zero if pattern like `/ b` or `/ total` or `/ count` exists
            div_match = re.search(r'^(\s*)return\s+([A-Za-z_][A-Za-z0-9_]*)\s*/\s*([A-Za-z_][A-Za-z0-9_]*)\s*$', patched, re.MULTILINE)
            if div_match and "ZeroDivisionError" not in patched and "if " not in patched[max(0, div_match.start() - 80):div_match.start()]:
                indent, num, denom = div_match.group(1), div_match.group(2), div_match.group(3)
                guard = f"{indent}if {denom} == 0:\n{indent}    raise ValueError('{denom} must be non-zero')\n{indent}return {num} / {denom}"
                patched = patched[: div_match.start()] + guard + patched[div_match.end() :]
                changes_made.append(f"Added explicit zero-division guard for `{denom}` before division")

            # 6. If no specific inline pattern matched, add a clean input validation helper function to the target module
            if patched == orig:
                helper_block = (
                    "\n\ndef validate_non_empty_input(value: str, field_name: str = 'input') -> str:\n"
                    "    \"\"\"Validated input guard added by CodePilot Agent Mode.\"\"\"\n"
                    "    if not isinstance(value, str) or not value.strip():\n"
                    "        raise ValueError(f'{field_name} must be a non-empty string')\n"
                    "    return value.strip()\n"
                )
                patched = orig.rstrip() + helper_block
                changes_made.append("Added `validate_non_empty_input()` guard helper to harden input validation")

            diff_text = build_unified_diff(primary_py.file_path, orig, patched)
            patches.append(
                {
                    "file_path": primary_py.file_path,
                    "action": "modify",
                    "language": "Python",
                    "original_content": orig,
                    "patched_content": patched,
                    "unified_diff": diff_text,
                    "rationale": "; ".join(changes_made),
                }
            )
            return patches

        if intent == "auth_feature":
            # Propose a clean modular OAuth/Auth service module aligned with the repo's backend structure
            base_dir = "backend/app/services" if any("backend/app/" in rf.file_path for rf in target_files) else "app/services"
            new_fp = f"{base_dir}/google_oauth_service.py"
            new_content = (
                '"""\n'
                "Google OAuth 2.0 Verification Service (Proposed by CodePilot Agent Mode).\n"
                "Loads credentials exclusively from environment variables — zero hardcoded secrets.\n"
                '"""\n\n'
                "import os\n"
                "from typing import Any, Dict, Optional\n\n\n"
                "class GoogleOAuthConfigError(ValueError):\n"
                '    """Raised when required Google OAuth environment variables are missing."""\n\n\n'
                "def get_google_oauth_config() -> Dict[str, str]:\n"
                '    """Reads Google OAuth configuration strictly from environment variables."""\n'
                '    client_id = os.getenv("GOOGLE_CLIENT_ID", "").strip()\n'
                '    redirect_uri = os.getenv("GOOGLE_REDIRECT_URI", "").strip()\n'
                "    if not client_id:\n"
                '        raise GoogleOAuthConfigError("GOOGLE_CLIENT_ID environment variable is required.")\n'
                "    return {\n"
                '        "client_id": client_id,\n'
                '        "redirect_uri": redirect_uri or "http://localhost:3000/api/auth/callback/google",\n'
                '        "scopes": "openid email profile",\n'
                "    }\n\n\n"
                "def validate_google_id_token_claims(claims: Dict[str, Any], expected_client_id: str) -> Dict[str, Any]:\n"
                '    """Validates verified Google ID token claims (audience, issuer, email verification)."""\n'
                '    if not isinstance(claims, dict):\n'
                '        raise ValueError("Token claims must be a dictionary.")\n'
                '    if claims.get("aud") != expected_client_id:\n'
                '        raise ValueError("Invalid token audience (aud mismatch).")\n'
                '    if claims.get("iss") not in ("https://accounts.google.com", "accounts.google.com"):\n'
                '        raise ValueError("Untrusted token issuer.")\n'
                '    if not claims.get("email_verified") or not claims.get("email"):\n'
                '        raise ValueError("Google account email is not verified.")\n'
                "    return {\n"
                '        "sub": str(claims.get("sub", "")),\n'
                '        "email": str(claims["email"]).lower(),\n'
                '        "name": str(claims.get("name", "")),\n'
                '        "provider": "google",\n'
                "    }\n"
            )
            patches.append(
                {
                    "file_path": new_fp,
                    "action": "create",
                    "language": "Python",
                    "original_content": "",
                    "patched_content": new_content,
                    "unified_diff": build_unified_diff(new_fp, "", new_content),
                    "rationale": "Created isolated Google OAuth configuration & ID-token claims verification module using env-only credentials.",
                }
            )
            return patches

        # Default feature / enhancement patch on primary Python or TS file
        target = primary_py or primary_ts
        if target and target.file_path.endswith(".py"):
            orig = target.content or ""
            slug = re.sub(r'[^a-z0-9]+', '_', prompt.lower()).strip('_')[:28] or "agent_enhancement"
            fn_name = f"handle_{slug}"
            addition = (
                f"\n\ndef {fn_name}(payload: dict) -> dict:\n"
                f"    \"\"\"Proposed handler for task: {prompt[:80]}.\"\"\"\n"
                "    if not isinstance(payload, dict):\n"
                "        raise TypeError('payload must be a dictionary')\n"
                "    return {'status': 'ok', 'keys': sorted(payload.keys())}\n"
            )
            patched = orig.rstrip() + addition
            patches.append(
                {
                    "file_path": target.file_path,
                    "action": "modify",
                    "language": "Python",
                    "original_content": orig,
                    "patched_content": patched,
                    "unified_diff": build_unified_diff(target.file_path, orig, patched),
                    "rationale": f"Added structured `{fn_name}` implementation with input type validation in `{target.file_path}`.",
                }
            )
        elif target:
            orig = target.content or ""
            addition = f"\n// CodePilot Agent Mode proposed helper for: {prompt[:80]}\nexport function validatePayload(input: Record<string, unknown>): boolean {{\n  return Boolean(input && typeof input === 'object');\n}}\n"
            patched = orig.rstrip() + addition
            patches.append(
                {
                    "file_path": target.file_path,
                    "action": "modify",
                    "language": target.language or "TypeScript",
                    "original_content": orig,
                    "patched_content": patched,
                    "unified_diff": build_unified_diff(target.file_path, orig, patched),
                    "rationale": f"Added validated helper function in `{target.file_path}`.",
                }
            )
        else:
            new_fp = "agent_patch_module.py"
            new_content = (
                '"""Module proposed by CodePilot Agent Mode."""\n\n'
                "def execute_task(data: dict) -> dict:\n"
                "    if not isinstance(data, dict):\n"
                "        raise ValueError('data must be a dict')\n"
                "    return {'ok': True, 'count': len(data)}\n"
            )
            patches.append(
                {
                    "file_path": new_fp,
                    "action": "create",
                    "language": "Python",
                    "original_content": "",
                    "patched_content": new_content,
                    "unified_diff": build_unified_diff(new_fp, "", new_content),
                    "rationale": "Created new Python module for requested task.",
                }
            )
        return patches

    def _try_llm_plan_and_patch(
        self,
        prompt: str,
        repo: Repository,
        context_files: List[RepositoryFile],
    ) -> Optional[Dict[str, Any]]:
        """Optionally uses OpenAI Responses API for richer planning/patching; falls back safely on any error."""
        if not settings.has_openai_key:
            return None
        try:
            file_snippets = []
            for rf in context_files[:3]:
                content_preview = (rf.content or "")[:2500]
                file_snippets.append(f"### FILE: {rf.file_path} ({rf.language})\n```\n{content_preview}\n```")

            instructions = (
                "You are CodePilot AI Agent Mode. Return ONLY valid JSON with keys: "
                "`implementation_plan` (list of {step, title, detail, target_file}), "
                "`risks` (list of {severity, description, mitigation}), and "
                "`patches` (list of {file_path, action, patched_content, rationale} with max 2 files). "
                "Never include hardcoded secrets. Produce complete valid file contents in patched_content."
            )
            user_input = (
                f"Repository: {repo.full_name}\nTask: {prompt}\n\n"
                "Relevant Repository Context:\n" + "\n\n".join(file_snippets)
            )
            resp = ai_service.generate_response(
                input_data=user_input,
                instructions=instructions,
                temperature=0.1,
                max_output_tokens=1800,
                timeout=12.0,
            )
            raw = resp.output_text.strip()
            # Strip markdown code fences if present
            raw = re.sub(r'^```(?:json)?\s*', '', raw)
            raw = re.sub(r'\s*```$', '', raw)
            parsed = json.loads(raw)
            if isinstance(parsed, dict) and isinstance(parsed.get("patches"), list) and parsed["patches"]:
                return parsed
        except (AIServiceError, Exception) as exc:
            logger.info(f"Agent Mode using deterministic AST patch engine (LLM skipped/fallback: {redact_secrets(str(exc))[:120]})")
        return None

    def create_agent_task(
        self,
        db: Session,
        repository: Repository,
        task_prompt: str,
        target_file_hint: Optional[str] = None,
        use_llm: bool = False,
    ) -> AgentTaskRecord:
        """
        Steps 1–9 of CodePilot Agent Mode:
        Understand -> RAG context -> Architecture -> Affected files -> Plan & Risks ->
        Multi-file patch & Diff -> Bug/Security/CodeReview Pre-Flight -> Cryptographic Approval Record.
        """
        steps_log: List[Dict[str, Any]] = []
        intent = self._classify_intent(task_prompt)
        steps_log.append(
            {
                "step": 1,
                "name": "Understand Developer Request",
                "status": "completed",
                "detail": f"Classified task intent as `{intent}` for `{repository.full_name}`.",
            }
        )

        # Step 2: Retrieve relevant repository context via Hybrid RAG
        retrieval = retriever.retrieve_with_diagnostics(
            db=db,
            repository_id=repository.id,
            query=task_prompt,
            top_k=6,
            file_path_filter=target_file_hint,
        )
        retrieved_chunks = retrieval.get("chunks", [])
        retrieved_context = [
            {
                "file_path": c.get("file_path", ""),
                "symbol_name": c.get("symbol_name", ""),
                "start_line": c.get("start_line", 1),
                "end_line": c.get("end_line", 1),
                "score": round(float(c.get("score", 0.0)), 3),
                "excerpt": (c.get("content", "") or "")[:240],
            }
            for c in retrieved_chunks[:6]
        ]
        steps_log.append(
            {
                "step": 2,
                "name": "Retrieve Repository Context (RAG)",
                "status": "completed",
                "detail": f"Retrieved {len(retrieved_context)} grounded code chunk(s) (status={retrieval.get('status')}).",
            }
        )

        # Step 3: Inspect existing architecture & dependencies
        arch = architecture_analyzer.build_full_architecture(db, repository)
        arch_context = {
            "total_files": arch["stats"].get("total_files", 0),
            "verified_edges": arch["stats"].get("verified_edges", 0),
            "api_endpoints_count": arch["stats"].get("api_endpoint_count", 0),
            "db_tables_count": arch["stats"].get("db_table_count", 0),
            "circular_dependencies": len(arch["circular_dependencies"]),
            "entry_points": [e["file_path"] for e in arch["entry_points"][:4]],
        }
        steps_log.append(
            {
                "step": 3,
                "name": "Inspect Architecture & Dependencies",
                "status": "completed",
                "detail": (
                    f"Mapped {arch_context['total_files']} files, {arch_context['verified_edges']} verified import edges, "
                    f"and {arch_context['api_endpoints_count']} API routes."
                ),
            }
        )

        # Step 4: Identify target & affected files
        all_files = (
            db.query(RepositoryFile)
            .filter(RepositoryFile.repository_id == repository.id)
            .order_by(RepositoryFile.is_important.desc(), RepositoryFile.file_path.asc())
            .all()
        )
        files_by_path = {rf.file_path: rf for rf in all_files}

        candidate_files: List[RepositoryFile] = []
        if target_file_hint and target_file_hint in files_by_path:
            candidate_files.append(files_by_path[target_file_hint])
        for c in retrieved_context:
            fp = c["file_path"]
            if fp in files_by_path and files_by_path[fp] not in candidate_files:
                candidate_files.append(files_by_path[fp])
        for rf in all_files:
            if rf not in candidate_files and rf.module_role != "test":
                candidate_files.append(rf)
            if len(candidate_files) >= 5:
                break

        # Step 5 & 6: Plan & Generate Multi-File Patch
        llm_output = self._try_llm_plan_and_patch(task_prompt, repository, candidate_files) if use_llm else None
        proposed_patches: List[Dict[str, Any]] = []
        implementation_plan: List[Dict[str, Any]] = []
        risks: List[Dict[str, Any]] = []

        if llm_output:
            implementation_plan = llm_output.get("implementation_plan", [])
            risks = llm_output.get("risks", [])
            for p in llm_output["patches"][:3]:
                try:
                    fp = _sanitize_rel_path(p.get("file_path", ""))
                    orig = files_by_path[fp].content if fp in files_by_path else ""
                    patched = str(p.get("patched_content", ""))
                    if not patched.strip():
                        continue
                    proposed_patches.append(
                        {
                            "file_path": fp,
                            "action": "modify" if fp in files_by_path else "create",
                            "language": files_by_path[fp].language if fp in files_by_path else "Python",
                            "original_content": orig,
                            "patched_content": patched,
                            "unified_diff": build_unified_diff(fp, orig, patched),
                            "rationale": p.get("rationale", "Generated via OpenAI Responses API."),
                        }
                    )
                except Exception:
                    continue

        if not proposed_patches:
            proposed_patches = self._deterministic_source_patch(task_prompt, intent, candidate_files, repository)

        affected_files_list: List[Dict[str, Any]] = []
        for p in proposed_patches:
            fp = p["file_path"]
            # Find direct dependents from verified architecture edges
            dependents = [
                e["data"]["source_file"]
                for e in arch["edges"]
                if e.get("data", {}).get("verified") and e.get("data", {}).get("target_file") == fp
            ]
            affected_files_list.append(
                {
                    "file_path": fp,
                    "action": p["action"],
                    "direct_dependents": dependents[:8],
                    "rationale": p["rationale"],
                }
            )

        if not implementation_plan:
            implementation_plan = [
                {
                    "step": 1,
                    "title": "Context & Dependency Verification",
                    "detail": f"Verified repository structure ({arch_context['total_files']} files) and retrieved {len(retrieved_context)} relevant citations.",
                    "target_file": proposed_patches[0]["file_path"] if proposed_patches else "",
                },
                {
                    "step": 2,
                    "title": "Apply Scoped Source Patch (Isolated Workspace)",
                    "detail": "; ".join(f"{p['action'].upper()} `{p['file_path']}` ({p['rationale']})" for p in proposed_patches),
                    "target_file": proposed_patches[0]["file_path"] if proposed_patches else "",
                },
                {
                    "step": 3,
                    "title": "Generate & Execute TestForge Regression Suite",
                    "detail": "Generate unit/edge-case tests targeting the patched module and execute only after explicit human approval.",
                    "target_file": proposed_patches[0]["file_path"] if proposed_patches else "",
                },
                {
                    "step": 4,
                    "title": "Prepare Human-Approved MCP Pull Request",
                    "detail": "Package verified diff and test evidence into a draft GitHub PR proposal gated by MCP ApprovalManager.",
                    "target_file": "",
                },
            ]

        if not risks:
            total_deps = sum(len(af["direct_dependents"]) for af in affected_files_list)
            risks = [
                {
                    "severity": "medium" if total_deps >= 2 else "low",
                    "description": f"Modified files have {total_deps} confirmed downstream importing module(s).",
                    "mitigation": "Execute TestForge regression suite in isolated workspace before approving PR proposal.",
                },
                {
                    "severity": "low",
                    "description": "Proposed changes must never overwrite production source files without explicit developer approval.",
                    "mitigation": "Patch approval is cryptographically bound via SHA-256 and applied exclusively in an isolated temporary workspace.",
                },
            ]

        steps_log.append(
            {
                "step": 4,
                "name": "Create Implementation Plan & Risk Analysis",
                "status": "completed",
                "detail": f"Built {len(implementation_plan)}-step plan covering {len(affected_files_list)} file(s) and {len(risks)} risk factor(s).",
            }
        )

        # Step 7: Pre-flight Security Auditor, Bug Detective & Code Review checks on proposed patch
        sec_findings: List[Dict[str, Any]] = []
        review_comments: List[Dict[str, Any]] = []
        bug_issues: List[Dict[str, Any]] = []
        for p in proposed_patches:
            sec_findings.extend(security_auditor.scan_file_content(p["file_path"], p["patched_content"]))
            try:
                rev_comments = code_review_agent.analyze_source_ast(
                    file_path=p["file_path"],
                    content=p["patched_content"],
                    language=p.get("language", "Python"),
                )
                review_comments.extend(
                    [
                        {
                            "file_path": c.file_path,
                            "start_line": c.start_line,
                            "severity": c.severity,
                            "category": c.category,
                            "title": c.title,
                            "explanation": c.explanation,
                        }
                        for c in rev_comments[:5]
                    ]
                )
            except Exception:
                pass
            try:
                virtual_rf = RepositoryFile(
                    id=0,
                    repository_id=repository.id,
                    file_path=p["file_path"],
                    language=p.get("language", "Python"),
                    module_role="service",
                    content=p["patched_content"],
                )
                bugs = bug_detective_engine._scan_file_for_bugs(
                    rf=virtual_rf,
                    lines=(p["patched_content"] or "").splitlines(),
                    symbols=[],
                    db=db,
                    repository=repository,
                )
                bug_issues.extend(bugs[:5])
            except Exception:
                pass

        pre_flight = {
            "security_findings_count": len(sec_findings),
            "security_findings": sec_findings[:10],
            "code_review_comments_count": len(review_comments),
            "code_review_comments": review_comments[:10],
            "bug_detective_findings_count": len(bug_issues),
            "bug_detective_findings": bug_issues[:10],
            "passed_security_gate": not any(f.get("severity") == "critical" for f in sec_findings),
        }

        combined_diff = "\n\n".join(p["unified_diff"] for p in proposed_patches if p.get("unified_diff"))
        patch_hash = compute_patch_hash(proposed_patches)

        steps_log.append(
            {
                "step": 5,
                "name": "Generate Multi-File Patch Diff & Pre-Flight Checks",
                "status": "completed",
                "detail": (
                    f"Generated diff across {len(proposed_patches)} file(s) (SHA-256: {patch_hash[:12]}…). "
                    f"Pre-flight: {len(sec_findings)} security finding(s), {len(bug_issues)} bug alert(s)."
                ),
            }
        )
        steps_log.append(
            {
                "step": 6,
                "name": "Awaiting Human Patch Approval",
                "status": "pending_approval",
                "detail": "Developer must inspect the diff and explicitly Approve or Reject before isolated patch application.",
            }
        )

        task = AgentTaskRecord(
            repository_id=repository.id,
            task_prompt=task_prompt,
            status="patch_proposed",
            current_step=6,
            steps_log=steps_log,
            retrieved_context=retrieved_context,
            architecture_context=arch_context,
            implementation_plan=implementation_plan,
            risks=risks,
            affected_files=affected_files_list,
            proposed_patches=proposed_patches,
            combined_diff=combined_diff,
            patch_hash=patch_hash,
            pre_flight_checks=pre_flight,
        )
        db.add(task)
        db.flush()

        approval = AgentPatchApproval(
            agent_task_id=task.id,
            repository_id=repository.id,
            approval_token=uuid.uuid4().hex,
            patch_hash=patch_hash,
            status="pending",
        )
        db.add(approval)
        db.commit()
        db.refresh(task)
        db.refresh(approval)
        return task

    def review_patch(
        self,
        db: Session,
        task_id: int,
        decision: str,  # "approve" or "reject"
        reviewer_note: str = "",
        reviewed_by: str = "developer",
    ) -> AgentTaskRecord:
        task = db.query(AgentTaskRecord).filter(AgentTaskRecord.id == task_id).first()
        if not task or not task.patch_approval:
            raise ValueError(f"Agent task #{task_id} not found.")

        approval = task.patch_approval
        current_hash = compute_patch_hash(task.proposed_patches or [])
        if current_hash != approval.patch_hash:
            approval.status = "invalidated"
            task.status = "patch_rejected"
            db.commit()
            raise PermissionError("Patch content hash mismatch detected! Approval invalidated for safety.")

        now = datetime.now(timezone.utc)
        approval.reviewed_by = reviewed_by
        approval.reviewer_note = reviewer_note
        approval.reviewed_at = now

        steps = list(task.steps_log or [])
        if decision.lower() in ("reject", "rejected"):
            approval.status = "rejected"
            task.status = "patch_rejected"
            steps.append(
                {
                    "step": 6,
                    "name": "Human Patch Review",
                    "status": "rejected",
                    "detail": f"Patch rejected by {reviewed_by}. Note: {reviewer_note or 'None'}. No files were modified.",
                }
            )
        else:
            approval.status = "approved"
            task.status = "patch_approved"
            task.current_step = 7
            steps.append(
                {
                    "step": 6,
                    "name": "Human Patch Review",
                    "status": "completed",
                    "detail": f"Patch cryptographically approved by {reviewed_by} (SHA-256: {current_hash[:12]}…).",
                }
            )
        task.steps_log = steps
        db.commit()
        db.refresh(task)
        return task

    def apply_patch_and_generate_tests(
        self,
        db: Session,
        task_id: int,
        approval_token: str,
    ) -> AgentTaskRecord:
        """
        Steps 11–13:
        - Strictly validates cryptographic approval_token + approved status + SHA-256 hash match.
        - Applies approved patch ONLY in an isolated temporary workspace (NEVER production files).
        - Generates TestForge regression tests and creates a separate pending TestApproval record.
        """
        task = db.query(AgentTaskRecord).filter(AgentTaskRecord.id == task_id).first()
        if not task or not task.patch_approval:
            raise ValueError(f"Agent task #{task_id} not found.")

        approval = task.patch_approval
        if approval.approval_token != approval_token:
            raise PermissionError("Invalid or forged patch approval token. Execution blocked.")
        if approval.status != "approved":
            raise PermissionError(f"Patch cannot be applied because approval status is '{approval.status}' (must be 'approved').")

        current_hash = compute_patch_hash(task.proposed_patches or [])
        if current_hash != approval.patch_hash:
            approval.status = "invalidated"
            db.commit()
            raise PermissionError("Proposed patch was modified after approval! Approval invalidated.")

        # Apply patch strictly in an isolated temporary workspace
        base_ws = Path(settings.ISOLATED_WORKSPACE_DIR)
        iso_dir = base_ws / f"agent_task_{task.id}_{uuid.uuid4().hex[:8]}"
        iso_dir.mkdir(parents=True, exist_ok=True)
        iso_root = iso_dir.resolve()

        # Copy repository files snapshot into isolated workspace so imports work during test execution
        repo_files = db.query(RepositoryFile).filter(RepositoryFile.repository_id == task.repository_id).all()
        for rf in repo_files:
            try:
                rel = _sanitize_rel_path(rf.file_path)
                dest = (iso_root / rel).resolve()
                if not dest.is_relative_to(iso_root):
                    continue
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text(rf.content or "", encoding="utf-8")
            except Exception:
                continue

        # Write approved patches inside the isolated workspace ONLY
        patched_primary_file: Optional[Dict[str, Any]] = None
        for p in task.proposed_patches or []:
            rel = _sanitize_rel_path(p["file_path"])
            dest = (iso_root / rel).resolve()
            if not dest.is_relative_to(iso_root):
                raise PermissionError(f"Path traversal blocked for '{rel}'.")
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(p["patched_content"], encoding="utf-8")
            if patched_primary_file is None:
                patched_primary_file = p

        approval.status = "applied"
        approval.applied_at = datetime.now(timezone.utc)
        task.isolated_workspace_path = str(iso_root)

        # Generate TestForge regression suite targeting the patched file
        primary_fp = patched_primary_file["file_path"] if patched_primary_file else "module.py"
        primary_content = patched_primary_file["patched_content"] if patched_primary_file else ""
        primary_lang = patched_primary_file.get("language", "Python") if patched_primary_file else "Python"

        # Create transient RepositoryFile object representing the patched content for TestForge generator
        virtual_rf = RepositoryFile(
            repository_id=task.repository_id,
            file_path=primary_fp,
            language=primary_lang,
            module_role="service",
            line_count=len(primary_content.splitlines()),
            size_bytes=len(primary_content.encode("utf-8")),
            content_hash=hashlib.sha256(primary_content.encode("utf-8")).hexdigest(),
            content=primary_content,
            symbols=[],
        )
        suite = test_generator.generate_test_suite(
            repo_file=virtual_rf,
            target_symbol="",
            test_type="regression",
        )
        generated_code = suite["generated_test_code"]
        test_hash = hashlib.sha256(generated_code.encode("utf-8")).hexdigest()
        test_token = uuid.uuid4().hex

        test_approval = TestApproval(
            approval_token=test_token,
            repository_id=task.repository_id,
            target_file_path=primary_fp,
            target_symbol=suite.get("target_symbol", ""),
            test_type="regression",
            framework=suite.get("framework", "pytest"),
            content_hash=test_hash,
            generated_test_code=generated_code,
            status="pending",
        )
        db.add(test_approval)

        task.generated_test_info = {
            "test_approval_token": test_token,
            "target_file_path": primary_fp,
            "target_symbol": suite.get("target_symbol", ""),
            "framework": suite.get("framework", "pytest"),
            "test_type": "regression",
            "generated_test_code": generated_code,
            "edge_cases_covered": suite.get("edge_cases_covered", []),
            "content_hash": test_hash,
            "approval_status": "pending",
        }
        task.status = "tests_generated"
        task.current_step = 8
        steps = list(task.steps_log or [])
        steps.append(
            {
                "step": 7,
                "name": "Apply Patch in Isolated Workspace",
                "status": "completed",
                "detail": f"Applied {len(task.proposed_patches or [])} patch(es) exclusively inside isolated workspace (production files untouched).",
            }
        )
        steps.append(
            {
                "step": 8,
                "name": "Generate TestForge Regression Tests",
                "status": "pending_approval",
                "detail": f"Generated `{suite.get('framework', 'pytest')}` regression suite for `{primary_fp}`. Explicit approval required before execution.",
            }
        )
        task.steps_log = steps
        db.commit()
        db.refresh(task)
        return task

    def approve_generated_tests(
        self,
        db: Session,
        task_id: int,
        decision: str,  # "approve" or "reject"
        reviewer_note: str = "",
    ) -> AgentTaskRecord:
        task = db.query(AgentTaskRecord).filter(AgentTaskRecord.id == task_id).first()
        if not task or not task.generated_test_info:
            raise ValueError(f"No generated tests found for agent task #{task_id}.")

        test_token = task.generated_test_info.get("test_approval_token")
        rec = db.query(TestApproval).filter(TestApproval.approval_token == test_token).first()
        if not rec:
            raise ValueError("Associated TestApproval record not found.")

        now = datetime.now(timezone.utc)
        rec.reviewed_at = now
        rec.reviewed_by = "developer"
        rec.reviewer_note = reviewer_note
        rec.status = "rejected" if decision.lower() in ("reject", "rejected") else "approved"

        t_info = dict(task.generated_test_info)
        t_info["approval_status"] = rec.status
        task.generated_test_info = t_info
        db.commit()
        db.refresh(task)
        return task

    def execute_agent_tests(
        self,
        db: Session,
        task_id: int,
        test_approval_token: str,
    ) -> AgentTaskRecord:
        """
        Steps 14–16:
        Strictly verifies TestApproval token + approved status + content hash, then runs
        tests in the isolated workspace via TestForge executor and diagnoses any failures.
        """
        task = db.query(AgentTaskRecord).filter(AgentTaskRecord.id == task_id).first()
        if not task or not task.generated_test_info:
            raise ValueError(f"Agent task #{task_id} has no generated test suite.")

        rec = db.query(TestApproval).filter(TestApproval.approval_token == test_approval_token).first()
        if not rec:
            raise PermissionError("Invalid or forged test approval token. Execution blocked.")
        if rec.status != "approved":
            raise PermissionError(f"Test execution blocked: test approval status is '{rec.status}' (must be 'approved').")

        code = task.generated_test_info.get("generated_test_code", "")
        if hashlib.sha256(code.encode("utf-8")).hexdigest() != rec.content_hash:
            rec.status = "invalidated"
            db.commit()
            raise PermissionError("Generated test code modified after approval! Execution blocked.")

        primary_patch = (task.proposed_patches or [{}])[0]
        patched_fp = primary_patch.get("file_path", rec.target_file_path)
        patched_content = primary_patch.get("patched_content", "")

        virtual_rf = RepositoryFile(
            repository_id=task.repository_id,
            file_path=patched_fp,
            language=primary_patch.get("language", "Python"),
            module_role="service",
            line_count=len(patched_content.splitlines()),
            size_bytes=len(patched_content.encode("utf-8")),
            content_hash=hashlib.sha256(patched_content.encode("utf-8")).hexdigest(),
            content=patched_content,
            symbols=[],
        )

        execution = test_executor.execute_approved_suite(
            db=db,
            repository_id=task.repository_id,
            repo_file=virtual_rf,
            target_symbol=rec.target_symbol or "",
            test_type="regression",
            generated_test_code=code,
            edge_cases_covered=task.generated_test_info.get("edge_cases_covered", []),
            cleanup_workspace=True,
        )

        rec.status = "executed"
        rec.executed_at = datetime.now(timezone.utc)

        # Clean up agent task isolated workspace now that verification finished
        if task.isolated_workspace_path:
            try:
                ws = Path(task.isolated_workspace_path)
                if ws.exists() and ws.is_dir():
                    shutil.rmtree(ws, ignore_errors=True)
            except Exception:
                pass

        t_info = dict(task.generated_test_info)
        t_info["approval_status"] = "executed"
        task.generated_test_info = t_info

        task.test_execution_result = {
            "execution_id": execution.id,
            "execution_status": execution.execution_status,
            "total_tests": execution.total_tests,
            "passed_tests": execution.passed_tests,
            "failed_tests": execution.failed_tests,
            "duration_ms": execution.duration_ms,
            "coverage_percent": execution.coverage_percent,
            "stdout": execution.stdout,
            "stderr": execution.stderr,
            "failure_analysis": execution.failure_analysis,
            "suggested_fix": execution.suggested_fix,
        }
        task.status = "tests_executed"
        task.current_step = 9

        steps = list(task.steps_log or [])
        steps.append(
            {
                "step": 9,
                "name": "Isolated Regression Test Execution",
                "status": "completed" if execution.execution_status == "passed" else "warning",
                "detail": (
                    f"Executed {execution.total_tests} test(s): {execution.passed_tests} passed, "
                    f"{execution.failed_tests} failed in {execution.duration_ms}ms."
                ),
            }
        )
        task.steps_log = steps
        task.final_summary = (
            f"CodePilot Agent Mode completed task '{task.task_prompt}' across {len(task.proposed_patches or [])} file(s). "
            f"Patch hash `{task.patch_hash[:12]}` was approved by a human reviewer, applied exclusively in an isolated workspace, "
            f"and verified via TestForge AI ({execution.passed_tests}/{execution.total_tests} tests passed, status: {execution.execution_status}). "
            f"Ready for human-approved MCP Pull Request proposal."
        )
        db.commit()
        db.refresh(task)
        return task

    def prepare_mcp_pr_proposal(
        self,
        db: Session,
        task_id: int,
        head_branch: str = "feat/codepilot-agent-patch",
        base_branch: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Steps 17–18:
        Prepares a GitHub Pull Request proposal through MCP ApprovalManager.
        Strictly requires human approval before any external GitHub write action.
        """
        task = db.query(AgentTaskRecord).filter(AgentTaskRecord.id == task_id).first()
        if not task or not task.patch_approval:
            raise ValueError(f"Agent task #{task_id} not found.")
        if task.patch_approval.status not in ("approved", "applied"):
            raise PermissionError("Cannot prepare PR proposal before the proposed patch is approved by a human reviewer.")

        repo = db.query(Repository).filter(Repository.id == task.repository_id).first()
        if not repo:
            raise ValueError("Associated repository not found.")

        target_base = base_branch or repo.default_branch or "main"
        test_res = task.test_execution_result or {}
        pr_title = f"[CodePilot Agent] {task.task_prompt[:72]}"
        affected_md = ", ".join(f"`{a['file_path']}`" for a in (task.affected_files or []))
        pr_body = (
            f"## CodePilot Agent Mode — Proposed Change\n\n"
            f"**Task:** {task.task_prompt}\n"
            f"**Patch SHA-256:** `{task.patch_hash}`\n"
            f"**Affected Files:** {affected_md}\n\n"
            f"### Regression Verification\n"
            f"- Status: **{test_res.get('execution_status', 'pending')}**\n"
            f"- Tests Passed: **{test_res.get('passed_tests', 0)} / {test_res.get('total_tests', 0)}**\n\n"
            f"### Unified Diff Preview\n```diff\n{(task.combined_diff or '')[:3000]}\n```\n"
        )

        proposal = approval_manager.create_write_action_proposal(
            db=db,
            repository=repo,
            tool_name="prepare_pull_request",
            summary=f"Agent Mode Draft PR: {task.task_prompt[:100]}",
            payload={
                "title": pr_title,
                "body": pr_body,
                "head": head_branch,
                "base": target_base,
                "draft": True,
                "agent_task_id": task.id,
                "patch_hash": task.patch_hash,
            },
            diff_preview=task.combined_diff or "",
            requested_by="codepilot-agent-mode",
        )

        task.mcp_pr_proposal = proposal
        task.status = "pr_proposed"
        task.current_step = 10
        steps = list(task.steps_log or [])
        steps.append(
            {
                "step": 10,
                "name": "MCP Pull Request Proposal",
                "status": "pending_approval",
                "detail": f"Created MCP Approval Request #{proposal['approval_id']} (`prepare_pull_request`). Awaiting human approval in MCP Actions.",
            }
        )
        task.steps_log = steps
        db.commit()
        db.refresh(task)
        return self.serialize_task(task)

    def serialize_task(self, task: AgentTaskRecord) -> Dict[str, Any]:
        approval = task.patch_approval
        return {
            "id": task.id,
            "repository_id": task.repository_id,
            "task_prompt": task.task_prompt,
            "status": task.status,
            "current_step": task.current_step,
            "steps_log": task.steps_log or [],
            "retrieved_context": task.retrieved_context or [],
            "architecture_context": task.architecture_context or {},
            "implementation_plan": task.implementation_plan or [],
            "risks": task.risks or [],
            "affected_files": task.affected_files or [],
            "proposed_patches": task.proposed_patches or [],
            "combined_diff": task.combined_diff or "",
            "patch_hash": task.patch_hash or "",
            "pre_flight_checks": task.pre_flight_checks or {},
            "patch_approval": {
                "approval_token": approval.approval_token if approval else None,
                "patch_hash": approval.patch_hash if approval else None,
                "status": approval.status if approval else "none",
                "reviewed_by": approval.reviewed_by if approval else None,
                "reviewer_note": approval.reviewer_note if approval else "",
                "reviewed_at": approval.reviewed_at.isoformat() if approval and approval.reviewed_at else None,
            },
            "generated_test_info": task.generated_test_info or {},
            "test_execution_result": task.test_execution_result or {},
            "mcp_pr_proposal": task.mcp_pr_proposal or {},
            "final_summary": task.final_summary or "",
            "created_at": task.created_at.isoformat() if task.created_at else None,
            "updated_at": task.updated_at.isoformat() if task.updated_at else None,
        }


codepilot_agent = CodePilotAgentEngine()
