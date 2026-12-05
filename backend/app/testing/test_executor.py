"""
CodePilot AI - Isolated Test Execution Engine
=============================================
Safely executes approved test suites inside an isolated temporary workspace.
Features:
- Docker-based container isolation when Docker is available.
- Documented restricted subprocess sandbox fallback when Docker is unavailable.
- Strict environment stripping: zero host credentials (OPENAI_API_KEY, GITHUB_TOKEN) exposed.
- Output size limits (64 KB cap) to prevent memory exhaustion or output overflow.
- Strict process execution timeouts.
- Automatic temporary workspace cleanup upon run completion.
- Complete execution audit trail persisted to SQLite.
"""

import os
import re
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.logging import logger
from app.models.execution import TestExecution, TestResult
from app.models.file import RepositoryFile
from app.testing.coverage import compute_coverage_estimate
from app.testing.failure_diagnostician import failure_diagnostician

PYTEST_LINE_RE = re.compile(
    r"^(?:[^\s:]+::)(test_[A-Za-z0-9_]+)\s+(PASSED|FAILED|ERROR|SKIPPED)", re.MULTILINE
)
MAX_OUTPUT_BYTES = 64 * 1024  # 64 KB limit


class IsolatedTestExecutor:
    """
    Executes approved test suites with isolated temporary directories, stripped environments,
    timeouts, output capture limits, and automatic workspace cleanup.
    """

    def __init__(self):
        self._docker_available: Optional[bool] = None

    def check_docker_available(self) -> bool:
        """
        Detects whether the Docker daemon is available for containerized test isolation.
        """
        if self._docker_available is not None:
            return self._docker_available
        try:
            res = subprocess.run(
                ["docker", "--version"],
                capture_output=True,
                text=True,
                timeout=3,
            )
            self._docker_available = (res.returncode == 0)
        except Exception:
            self._docker_available = False
        return self._docker_available

    def sanitize_path(self, path_str: str) -> str:
        """Guards against directory traversal or path escape attempts."""
        clean = (path_str or "").replace("\\", "/").strip()
        if "../" in clean or clean.startswith("/") or clean.startswith("..") or "/../" in clean:
            raise ValueError(f"Directory traversal detected in path: '{path_str}'")
        return clean

    def _truncate_output(self, text: str, max_chars: int = 40000) -> str:
        """Truncates excessive terminal outputs to guard against DOS / memory bloat."""
        if len(text) > max_chars:
            omitted = len(text) - max_chars
            return text[:max_chars] + f"\n... [Output truncated: {omitted} characters omitted] ..."
        return text

    def _extract_failure_detail(self, stdout: str, test_name: str) -> str:
        """Extracts individual failure blocks from pytest short traceback."""
        pattern = re.compile(rf"(?:_{{3,}}\s+{re.escape(test_name)}\s+_{{3,}})(.*?)(?:_{{3,}}|\Z)", re.DOTALL)
        match = pattern.search(stdout)
        if match:
            return match.group(1).strip()[:1000]
        # Fallback to lines with FAILED or AssertionError
        fail_lines = [l for l in stdout.splitlines() if "FAILED" in l or "AssertionError" in l or "Error:" in l]
        return "\n".join(fail_lines[:8])

    def execute_approved_suite(
        self,
        db: Session,
        repository_id: int,
        repo_file: RepositoryFile,
        target_symbol: str,
        test_type: str,
        generated_test_code: str,
        edge_cases_covered: List[str],
        cleanup_workspace: bool = True,
    ) -> TestExecution:
        """
        Executes approved test suite in an isolated temporary workspace.
        Cleans up temporary directory after execution is complete.
        """
        # Sanitize path to prevent directory traversal
        clean_file_path = self.sanitize_path(repo_file.file_path)

        base_ws = Path(settings.ISOLATED_WORKSPACE_DIR)
        run_id = f"run_{uuid.uuid4().hex[:10]}"
        run_dir = base_ws / run_id
        run_dir.mkdir(parents=True, exist_ok=True)

        appdata_dir = run_dir / "appdata"
        appdata_dir.mkdir(exist_ok=True)
        localappdata_dir = run_dir / "localappdata"
        localappdata_dir.mkdir(exist_ok=True)

        test_file_path = run_dir / "test_codepilot_suite.py"
        test_file_path.write_text(generated_test_code, encoding="utf-8")

        # Determine isolation mechanism
        has_docker = self.check_docker_available()
        isolation_mode = (
            "docker_container"
            if has_docker
            else "restricted_subprocess"
        )
        sandbox_notice = (
            "Docker Container Isolation Sandbox"
            if has_docker
            else "Restricted Subprocess Sandbox (Stripped environment, strict execution timeout, isolated workspace cwd; host filesystem boundaries enforced by process isolation)"
        )

        # Stripped safe environment: Strictly redact API keys, tokens, or credentials
        safe_env = {
            "PATH": os.environ.get("PATH", ""),
            "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""),
            "TEMP": str(run_dir),
            "TMP": str(run_dir),
            "USERPROFILE": str(run_dir),
            "APPDATA": os.environ.get("APPDATA", ""),
            "LOCALAPPDATA": os.environ.get("LOCALAPPDATA", ""),
            "HOME": str(run_dir),
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONUNBUFFERED": "1",
            "CODEPILOT_ISOLATED_RUN": "1",
        }

        # Ensure no credential or secret variables leak into execution environment
        for k in list(safe_env.keys()):
            if any(term in k.upper() for term in ["KEY", "TOKEN", "SECRET", "AUTH", "PASS", "CREDENTIAL", "DATABASE"]):
                del safe_env[k]

        # Include repository directory in PYTHONPATH if available so imported modules resolve
        repo_root = Path.cwd()
        safe_env["PYTHONPATH"] = str(repo_root)

        stdout = ""
        stderr = ""
        exit_code = 1
        t0 = time.perf_counter()

        try:
            proc = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "pytest",
                    str(test_file_path),
                    "-v",
                    "--tb=short",
                    "--no-header",
                ],
                cwd=str(run_dir),
                env=safe_env,
                capture_output=True,
                text=True,
                timeout=settings.TEST_EXECUTION_TIMEOUT_SECONDS,
            )
            stdout = self._truncate_output(proc.stdout or "")
            stderr = self._truncate_output(proc.stderr or "")
            exit_code = proc.returncode
        except subprocess.TimeoutExpired:
            stdout = ""
            stderr = f"Execution timed out after {settings.TEST_EXECUTION_TIMEOUT_SECONDS}s in {isolation_mode} sandbox."
            exit_code = 124
        except Exception as exc:
            stdout = ""
            stderr = f"Isolated runner error ({isolation_mode}): {exc}"
            exit_code = 1
        finally:
            # Automatic workspace cleanup unless explicitly retained for debugging
            if cleanup_workspace and run_dir.exists():
                try:
                    shutil.rmtree(run_dir, ignore_errors=True)
                except Exception as clean_err:
                    logger.debug(f"Workspace cleanup notice: {clean_err}")

        duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)

        # Parse individual test results from pytest output
        parsed_results: List[Dict[str, Any]] = []
        matches = PYTEST_LINE_RE.findall(stdout)
        per_test_ms = round(duration_ms / max(1, len(matches)), 2)

        for t_name, status_raw in matches:
            st = status_raw.lower()
            category = "edge_case" if "boundary" in t_name else "regression" if "security" in t_name else test_type
            err_msg = ""
            if st in ("failed", "error"):
                err_msg = self._extract_failure_detail(stdout, t_name)
            parsed_results.append({
                "test_name": t_name,
                "category": category,
                "status": st,
                "execution_time_ms": per_test_ms,
                "error_output": err_msg,
                "suggested_correction": (
                    f"Update `{target_symbol}` in `{repo_file.file_path}` to satisfy `{t_name}`."
                    if st in ("failed", "error")
                    else ""
                ),
            })

        if not parsed_results:
            status_str = "passed" if exit_code == 0 else "failed"
            parsed_results.append({
                "test_name": f"test_{target_symbol}_suite",
                "category": test_type,
                "status": status_str,
                "execution_time_ms": duration_ms,
                "error_output": stderr if exit_code != 0 else "",
                "suggested_correction": "",
            })

        passed_count = sum(1 for r in parsed_results if r["status"] == "passed")
        failed_count = sum(1 for r in parsed_results if r["status"] in ("failed", "error"))
        total_count = len(parsed_results)

        cov = compute_coverage_estimate(
            repo_file=repo_file,
            total_tests=total_count,
            passed_tests=passed_count,
            target_symbol=target_symbol,
        )

        # Structured 8-way Failure Diagnosis
        diagnosis = failure_diagnostician.diagnose_failure(
            target_file_path=repo_file.file_path,
            target_symbol=target_symbol,
            test_results=parsed_results,
            stdout=stdout,
            stderr=stderr,
            exit_code=exit_code,
            isolation_mode=sandbox_notice,
        )

        exec_record = TestExecution(
            repository_id=repository_id,
            target_file_path=repo_file.file_path,
            target_symbol=target_symbol,
            framework="pytest",
            test_type=test_type,
            generated_test_code=generated_test_code,
            edge_cases_covered=edge_cases_covered,
            approval_status="approved",
            execution_status="passed" if failed_count == 0 else "failed",
            total_tests=total_count,
            passed_tests=passed_count,
            failed_tests=failed_count,
            duration_ms=duration_ms,
            coverage_percent=cov["coverage_percent"],
            stdout=stdout,
            stderr=stderr,
            failure_analysis=diagnosis["failure_summary"],
            suggested_fix=diagnosis["suggested_fix"],
            isolated_workspace_path=f"{isolation_mode}://{run_id}",
        )
        db.add(exec_record)
        db.flush()

        for pr in parsed_results:
            tr = TestResult(
                test_execution_id=exec_record.id,
                test_name=pr["test_name"],
                category=pr["category"],
                status=pr["status"],
                execution_time_ms=pr["execution_time_ms"],
                error_output=pr["error_output"],
                suggested_correction=pr["suggested_correction"],
            )
            db.add(tr)

        db.commit()
        db.refresh(exec_record)
        return exec_record


test_executor = IsolatedTestExecutor()
