"""
CodePilot AI — Phase 8: Developer Onboarding Intelligence
=========================================================
Generates source-grounded, personalized repository onboarding guides strictly from
indexed repository files and AST/architecture extraction.

Covers all 13 onboarding pillars without hallucinating commands or exposing secrets:
 1. Project Overview
 2. Technology Stack
 3. Repository Folder Structure
 4. Application Entry Points
 5. Important Modules
 6. Installation Instructions (extracted strictly from real manifests/configs)
 7. Environment Configuration Guide (variable NAMES only — zero secret values)
 8. Database Architecture (extracted from ORM models/migrations)
 9. API Documentation (extracted from FastAPI/Flask/Express routes)
10. Authentication Flow (extracted from auth/security files or honestly noted if absent)
11. Testing Instructions (extracted from actual test files/configs)
12. Deployment Instructions (extracted from Dockerfile/docker-compose/CI configs)
13. Recommended First Tasks (grounded in actual files and line ranges)

Supports 5 Guided Learning Paths:
- Beginner Developer
- Frontend Developer
- Backend Developer
- AI/ML Developer
- Full-Stack Developer
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Set

from sqlalchemy.orm import Session

from app.agents.orchestrator import orchestrator
from app.architecture.analyzer import architecture_analyzer
from app.models.file import RepositoryFile
from app.models.repository import OnboardingGuide, Repository

ENV_KEY_RE = re.compile(r'^\s*([A-Z][A-Z0-9_]{2,})\s*=', re.MULTILINE)
OS_GETENV_RE = re.compile(r'(?:os\.getenv|os\.environ\.get|os\.environ\[)\s*\(?["\']([A-Z][A-Z0-9_]{2,})["\']')
PROCESS_ENV_RE = re.compile(r'process\.env\.([A-Z][A-Z0-9_]{2,})')

LEARNING_PATHS = {
    "Beginner Developer": {
        "focus_roles": ["docs", "config", "api", "frontend", "module"],
        "tone": "Start with repository layout, local setup, and reading main entrypoints before making a small well-tested change.",
    },
    "Frontend Developer": {
        "focus_roles": ["frontend", "api", "config"],
        "tone": "Focus on UI components, API client contracts, state flow, and frontend-to-backend route mappings.",
    },
    "Backend Developer": {
        "focus_roles": ["api", "service", "model", "config", "test"],
        "tone": "Focus on route handlers, dependency injection, database models, migrations, and backend test suites.",
    },
    "AI/ML Developer": {
        "focus_roles": ["intelligence", "service", "api", "test"],
        "tone": "Focus on RAG pipelines, embeddings, vector retrieval, Tree-sitter AST parsing, agent orchestration, and evaluation.",
    },
    "Full-Stack Developer": {
        "focus_roles": ["frontend", "api", "service", "intelligence", "model", "test"],
        "tone": "Trace end-to-end request lifecycles from UI components through API contracts, business services, and database tables.",
    },
}


class OnboardingAgent:
    """
    Generates personalized, source-grounded developer onboarding guides strictly from
    actual indexed repository files. Never invents commands or exposes secrets.
    """

    def _extract_env_variables(self, files: List[RepositoryFile]) -> List[Dict[str, Any]]:
        """Extracts environment variable NAMES and source locations only (NEVER values)."""
        found: Dict[str, Dict[str, Any]] = {}
        for rf in files:
            content = rf.content or ""
            fname = Path(rf.file_path).name.lower()
            if fname in (".env.example", ".env.template", ".env.sample"):
                for idx, line in enumerate(content.splitlines(), start=1):
                    m = ENV_KEY_RE.match(line)
                    if m:
                        var_name = m.group(1)
                        found.setdefault(
                            var_name,
                            {
                                "name": var_name,
                                "source_file": rf.file_path,
                                "line_number": idx,
                                "origin": "env_template",
                                "note": "Defined in environment template (set value locally; never commit secrets).",
                            },
                        )
            else:
                for regex in (OS_GETENV_RE, PROCESS_ENV_RE):
                    for m in regex.finditer(content):
                        var_name = m.group(1)
                        line_no = content[: m.start()].count("\n") + 1
                        found.setdefault(
                            var_name,
                            {
                                "name": var_name,
                                "source_file": rf.file_path,
                                "line_number": line_no,
                                "origin": "source_code",
                                "note": f"Referenced in `{rf.file_path}:{line_no}`.",
                            },
                        )
        return sorted(found.values(), key=lambda x: x["name"])[:40]

    def _extract_installation_steps(self, repository: Repository, files: List[RepositoryFile]) -> List[Dict[str, Any]]:
        """Derives installation commands strictly from actual manifests present in the repository."""
        steps: List[Dict[str, Any]] = [
            {
                "step": 1,
                "title": "Clone Repository",
                "command": f"git clone {repository.url}.git",
                "source_file": "repository_metadata",
                "verified": True,
            }
        ]
        paths = {rf.file_path.replace("\\", "/").lower(): rf for rf in files}

        # Check .env.example
        for norm, rf in paths.items():
            if norm.endswith(".env.example"):
                steps.append(
                    {
                        "step": len(steps) + 1,
                        "title": "Configure Environment Variables",
                        "command": f"cp {rf.file_path} {rf.file_path.replace('.env.example', '.env')}",
                        "source_file": rf.file_path,
                        "verified": True,
                    }
                )
                break

        # Python requirements.txt or pyproject.toml
        for norm, rf in paths.items():
            if norm.endswith("requirements.txt"):
                steps.append(
                    {
                        "step": len(steps) + 1,
                        "title": f"Install Python Dependencies ({rf.file_path})",
                        "command": f"pip install -r {rf.file_path}",
                        "source_file": rf.file_path,
                        "verified": True,
                    }
                )
            elif norm.endswith("pyproject.toml"):
                parent = str(Path(rf.file_path).parent).replace("\\", "/")
                cmd = "pip install -e ." if parent in (".", "") else f"cd {parent} && pip install -e ."
                steps.append(
                    {
                        "step": len(steps) + 1,
                        "title": f"Install Python Package ({rf.file_path})",
                        "command": cmd,
                        "source_file": rf.file_path,
                        "verified": True,
                    }
                )

        # Node package.json
        for norm, rf in paths.items():
            if norm.endswith("package.json"):
                parent = str(Path(rf.file_path).parent).replace("\\", "/")
                cmd = "npm install" if parent in (".", "") else f"cd {parent} && npm install"
                steps.append(
                    {
                        "step": len(steps) + 1,
                        "title": f"Install Node.js Dependencies ({rf.file_path})",
                        "command": cmd,
                        "source_file": rf.file_path,
                        "verified": True,
                    }
                )

        # Go / Rust
        for norm, rf in paths.items():
            if norm.endswith("go.mod"):
                steps.append(
                    {
                        "step": len(steps) + 1,
                        "title": "Download Go Modules",
                        "command": "go mod download",
                        "source_file": rf.file_path,
                        "verified": True,
                    }
                )
            elif norm.endswith("cargo.toml"):
                steps.append(
                    {
                        "step": len(steps) + 1,
                        "title": "Build Rust Crate",
                        "command": "cargo build",
                        "source_file": rf.file_path,
                        "verified": True,
                    }
                )

        if len(steps) == 1:
            steps.append(
                {
                    "step": 2,
                    "title": "Review Repository Documentation",
                    "command": "No standard package manifest (requirements.txt, package.json, pyproject.toml, go.mod) was indexed.",
                    "source_file": "N/A",
                    "verified": False,
                }
            )

        return steps

    def _extract_testing_instructions(self, files: List[RepositoryFile]) -> List[Dict[str, Any]]:
        instructions: List[Dict[str, Any]] = []
        has_pytest = any(
            "pytest" in (rf.content or "").lower() or Path(rf.file_path).name.startswith("test_")
            for rf in files
            if rf.file_path.endswith(".py")
        )
        if has_pytest:
            test_files = [rf.file_path for rf in files if Path(rf.file_path).name.startswith("test_") and rf.file_path.endswith(".py")]
            instructions.append(
                {
                    "framework": "pytest",
                    "command": "pytest -v",
                    "evidence": f"Found {len(test_files)} Python test file(s), e.g. `{test_files[0]}`" if test_files else "pytest references found in repository.",
                    "source_files": test_files[:6],
                }
            )

        for rf in files:
            if Path(rf.file_path).name.lower() == "package.json":
                try:
                    data = json.loads(rf.content or "{}")
                    scripts = data.get("scripts", {}) or {}
                    parent = str(Path(rf.file_path).parent).replace("\\", "/")
                    prefix = "" if parent in (".", "") else f"cd {parent} && "
                    for script_name in ("test", "typecheck", "lint"):
                        if script_name in scripts:
                            instructions.append(
                                {
                                    "framework": f"npm ({script_name})",
                                    "command": f"{prefix}npm run {script_name}" if script_name != "test" else f"{prefix}npm test",
                                    "evidence": f"`{rf.file_path}` script `{script_name}`: `{scripts[script_name]}`",
                                    "source_files": [rf.file_path],
                                }
                            )
                except Exception:
                    pass

        if not instructions:
            instructions.append(
                {
                    "framework": "None Detected",
                    "command": "No automated test configuration detected in indexed files. Use TestForge AI to generate tests.",
                    "evidence": "Scanned indexed manifests and test directories.",
                    "source_files": [],
                }
            )
        return instructions

    def _extract_deployment_instructions(self, files: List[RepositoryFile]) -> List[Dict[str, Any]]:
        deploys: List[Dict[str, Any]] = []
        for rf in files:
            fname = Path(rf.file_path).name.lower()
            norm = rf.file_path.replace("\\", "/").lower()
            if fname in ("docker-compose.yml", "docker-compose.yaml", "compose.yml"):
                deploys.append(
                    {
                        "method": "Docker Compose",
                        "command": "docker compose up --build",
                        "source_file": rf.file_path,
                        "detail": f"Multi-service orchestration defined in `{rf.file_path}`.",
                    }
                )
            elif fname == "dockerfile" or fname.endswith(".dockerfile"):
                deploys.append(
                    {
                        "method": "Docker Container",
                        "command": f"docker build -f {rf.file_path} .",
                        "source_file": rf.file_path,
                        "detail": f"Container image specification defined in `{rf.file_path}`.",
                    }
                )
            elif ".github/workflows/" in norm and norm.endswith((".yml", ".yaml")):
                deploys.append(
                    {
                        "method": "GitHub Actions CI/CD",
                        "command": f"Workflow: {rf.file_path}",
                        "source_file": rf.file_path,
                        "detail": f"Automated CI/CD pipeline configured in `{rf.file_path}`.",
                    }
                )

        if not deploys:
            deploys.append(
                {
                    "method": "Local / Manual",
                    "command": "No Dockerfile, docker-compose.yml, or CI workflow files were found in the indexed repository.",
                    "source_file": "N/A",
                    "detail": "Deployment files are not currently present in the indexed snapshot.",
                }
            )
        return deploys

    def _extract_auth_flow(self, files: List[RepositoryFile]) -> Dict[str, Any]:
        auth_files: List[Dict[str, Any]] = []
        keywords = ("auth", "security", "jwt", "oauth", "token", "login", "permission", "approval")
        for rf in files:
            norm = rf.file_path.lower()
            content_low = (rf.content or "").lower()
            if any(k in norm for k in keywords) or any(
                marker in content_low for marker in ("oauth2passwordbearer", "jwt.decode", "approvalmanager", "ratelimitmiddleware", "mask_secret")
            ):
                auth_files.append(
                    {
                        "file_path": rf.file_path,
                        "role": rf.module_role,
                        "line_count": rf.line_count,
                        "symbols": [s.get("name") for s in (rf.symbols or [])[:6] if s.get("name")],
                    }
                )

        if auth_files:
            summary = (
                f"Authentication, security, or approval controls were identified across {len(auth_files)} indexed file(s), "
                f"including `{auth_files[0]['file_path']}`"
                + (f" and `{auth_files[1]['file_path']}`." if len(auth_files) > 1 else ".")
            )
        else:
            summary = "No dedicated authentication/OAuth/JWT implementation files were detected in the indexed repository snapshot."

        return {
            "detected": len(auth_files) > 0,
            "summary": summary,
            "files": auth_files[:8],
        }

    def build_rich_onboarding_payload(
        self,
        db: Session,
        repository: Repository,
        learning_path: str = "Full-Stack Developer",
        experience_level: str = "Intermediate",
        preferred_language: str = "Python",
        area_of_interest: str = "Full-Stack Architecture",
        contribution_type: str = "Feature Development",
    ) -> Dict[str, Any]:
        files = (
            db.query(RepositoryFile)
            .filter(RepositoryFile.repository_id == repository.id)
            .order_by(RepositoryFile.is_important.desc(), RepositoryFile.file_path.asc())
            .all()
        )
        arch = architecture_analyzer.build_full_architecture(db, repository)

        path_cfg = LEARNING_PATHS.get(learning_path, LEARNING_PATHS["Full-Stack Developer"])
        focus_roles = path_cfg["focus_roles"]

        # Prioritize files matching the chosen guided learning path
        prioritized = sorted(
            files,
            key=lambda rf: (
                0 if (rf.module_role or "module") in focus_roles else 1,
                0 if rf.is_important else 1,
                rf.file_path,
            ),
        )

        important_items: List[Dict[str, Any]] = []
        citations: List[Dict[str, Any]] = []
        for rf in prioritized[:12]:
            first_sym = (rf.symbols or [{}])[0] if rf.symbols else {}
            s_line = int(first_sym.get("start_line", 1))
            e_line = int(first_sym.get("end_line", min(30, max(1, rf.line_count or 1))))
            important_items.append(
                {
                    "file_path": rf.file_path,
                    "language": rf.language,
                    "module_role": rf.module_role,
                    "line_count": rf.line_count,
                    "reason": f"Core {rf.module_role} module ({len(rf.symbols or [])} extracted symbols).",
                    "start_line": s_line,
                    "end_line": e_line,
                }
            )
            citations.append(
                {
                    "file_path": rf.file_path,
                    "symbol_name": first_sym.get("name", Path(rf.file_path).name),
                    "start_line": s_line,
                    "end_line": e_line,
                    "formatted": f"{rf.file_path} (Lines {s_line}-{e_line})",
                }
            )

        frameworks_str = ", ".join(repository.frameworks or ["Standard Library"])
        langs_str = ", ".join(f"{k} ({v}%)" for k, v in (repository.languages or {}).items())

        overview = (
            f"**{repository.full_name}** contains {len(files)} indexed source files "
            f"({repository.chunk_count} semantic RAG chunks) built primarily with **{frameworks_str}**. "
            f"Language breakdown: {langs_str or repository.primary_language}. "
            f"Tailored for the **{learning_path}** track ({experience_level}): {path_cfg['tone']}"
        )

        role_groups: Dict[str, List[str]] = {}
        for rf in files:
            role_groups.setdefault(rf.module_role or "module", []).append(rf.file_path)

        key_modules = [
            {
                "module": role.upper(),
                "file_count": len(paths),
                "sample_files": paths[:5],
                "description": f"Contains {len(paths)} indexed source file(s) handling `{role}` responsibilities.",
            }
            for role, paths in sorted(role_groups.items(), key=lambda kv: len(kv[1]), reverse=True)
        ]

        architecture_explanation = (
            f"`{repository.full_name}` is organized across {len(key_modules)} layers ("
            + ", ".join(f"{m['module']} [{m['file_count']}]" for m in key_modules[:6])
            + f"), with {arch['stats'].get('verified_edges', 0)} verified AST import edges, "
            f"{len(arch['api_endpoints'])} discovered API endpoints, and "
            f"{len(arch['database_map']['tables'])} database models."
        )

        install_steps = self._extract_installation_steps(repository, files)
        env_vars = self._extract_env_variables(files)
        testing_instructions = self._extract_testing_instructions(files)
        deployment_instructions = self._extract_deployment_instructions(files)
        auth_flow = self._extract_auth_flow(files)

        learning_sequence = [
            {
                "phase": f"Step 1 — {learning_path}: Orientation & Setup",
                "duration": "30–60 mins",
                "focus": f"Inspect entry points ({', '.join(e['file_path'] for e in arch['entry_points'][:2]) or 'top-level files'}) and verify local setup.",
                "level_note": path_cfg["tone"],
            },
            {
                "phase": "Step 2 — Core Module Walkthrough",
                "duration": "1–2 hours",
                "focus": f"Trace key modules: {', '.join(i['file_path'] for i in important_items[:3]) or 'repository files'}.",
                "level_note": "Use Architecture Explorer to inspect verified imports, API routes, and DB relationships.",
            },
            {
                "phase": "Step 3 — First Grounded Contribution",
                "duration": "Half Day",
                "focus": "Pick a starter task below, run existing tests, or use CodePilot Agent Mode & TestForge AI to propose and validate a patch.",
                "level_note": "Always verify passing tests before opening a draft PR via MCP.",
            },
        ]

        starter_tasks = []
        for idx, item in enumerate(important_items[:5], start=1):
            starter_tasks.append(
                {
                    "id": f"starter-{idx}",
                    "title": f"Inspect & enhance `{Path(item['file_path']).name}` ({item['module_role']})",
                    "difficulty": "Beginner" if idx <= 2 else "Intermediate",
                    "target_file": item["file_path"],
                    "lines": f"{item['start_line']}–{item['end_line']}",
                    "description": (
                        f"Review `{item['file_path']}` (Lines {item['start_line']}–{item['end_line']}), "
                        f"verify edge-case test coverage in TestForge AI, and check for code review suggestions."
                    ),
                }
            )

        return {
            "repository_id": repository.id,
            "repository_name": repository.full_name,
            "learning_path": learning_path,
            "available_learning_paths": list(LEARNING_PATHS.keys()),
            "experience_level": experience_level,
            "preferred_language": preferred_language,
            "area_of_interest": area_of_interest,
            "contribution_type": contribution_type,
            "overview": overview,
            "technology_stack": {
                "primary_language": repository.primary_language,
                "languages": repository.languages or {},
                "frameworks": repository.frameworks or [],
                "external_packages": arch["import_analysis"]["external_packages"][:12],
            },
            "folder_tree": repository.folder_tree or [],
            "entry_points": arch["entry_points"],
            "important_files": important_items[:10],
            "key_modules": key_modules,
            "architecture_explanation": architecture_explanation,
            "installation_instructions": install_steps,
            "setup_steps": [f"{s['step']}. {s['title']}: `{s['command']}`" for s in install_steps],
            "environment_variables": env_vars,
            "database_architecture": arch["database_map"],
            "api_documentation": arch["api_endpoints"][:40],
            "authentication_flow": auth_flow,
            "testing_instructions": testing_instructions,
            "deployment_instructions": deployment_instructions,
            "learning_sequence": learning_sequence,
            "starter_tasks": starter_tasks,
            "citations": citations[:10],
        }

    def generate_guide(
        self,
        db: Session,
        repository: Repository,
        experience_level: str,
        preferred_language: str,
        area_of_interest: str,
        contribution_type: str,
        learning_path: str = "Full-Stack Developer",
    ) -> OnboardingGuide:
        rich = self.build_rich_onboarding_payload(
            db=db,
            repository=repository,
            learning_path=learning_path,
            experience_level=experience_level,
            preferred_language=preferred_language,
            area_of_interest=area_of_interest,
            contribution_type=contribution_type,
        )

        # Store full rich sections cleanly inside execution_flow JSON wrapper while keeping backward compatibility
        guide = OnboardingGuide(
            repository_id=repository.id,
            experience_level=experience_level,
            preferred_language=preferred_language,
            area_of_interest=learning_path or area_of_interest,
            contribution_type=contribution_type,
            overview=rich["overview"],
            architecture_explanation=rich["architecture_explanation"],
            setup_steps=rich["setup_steps"],
            execution_flow=[
                {
                    "step": 1,
                    "title": "Entry Points & Configuration",
                    "detail": ", ".join(e["file_path"] for e in rich["entry_points"][:3]) or "Inspect repository root",
                    "rich_payload": {
                        "learning_path": rich["learning_path"],
                        "technology_stack": rich["technology_stack"],
                        "entry_points": rich["entry_points"],
                        "installation_instructions": rich["installation_instructions"],
                        "environment_variables": rich["environment_variables"],
                        "database_architecture": rich["database_architecture"],
                        "api_documentation": rich["api_documentation"],
                        "authentication_flow": rich["authentication_flow"],
                        "testing_instructions": rich["testing_instructions"],
                        "deployment_instructions": rich["deployment_instructions"],
                    },
                }
            ],
            important_files=rich["important_files"],
            key_modules=rich["key_modules"],
            learning_sequence=rich["learning_sequence"],
            starter_tasks=rich["starter_tasks"],
            citations=rich["citations"],
        )
        db.add(guide)
        db.commit()
        db.refresh(guide)
        return guide

    def ask_onboarding_question(
        self,
        db: Session,
        repository: Repository,
        question: str,
    ) -> Dict[str, Any]:
        rag_res = orchestrator.answer_repository_question(
            db=db,
            repository=repository,
            question=question,
            top_k=6,
        )
        return {
            "question": question,
            "repository_id": repository.id,
            "answer": rag_res["answer"],
            "citations": rag_res["citations"],
            "verification_status": rag_res["verification_status"],
            "confidence_score": rag_res["confidence_score"],
            "latency_ms": rag_res["latency_ms"],
        }


onboarding_agent = OnboardingAgent()
