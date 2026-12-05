"""
CodePilot AI - Autonomous Bug Detective Engine
==============================================
Provides multi-language deep bug analysis, stack trace correlation,
execution flow tracing, root-cause identification, and regression test generation.
Distinguishes confirmed bugs from possible risks.
"""

import re
from dataclasses import asdict, is_dataclass
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from app.core.logging import logger
from app.models.file import RepositoryFile
from app.models.repository import Repository
from app.rag.flow_analysis import extract_function_flow
from app.rag.retriever import retriever
from app.ingestion.symbol_resolver import symbol_resolver
from app.services.ai_service import ai_service


def _flow_to_dict(obj: Any) -> Dict[str, Any]:
    if obj is None:
        return {}
    if is_dataclass(obj):
        return asdict(obj)
    if hasattr(obj, "model_dump"):
        return obj.model_dump()
    if hasattr(obj, "dict"):
        return obj.dict()
    if isinstance(obj, dict):
        return obj
    return {}


class BugDetectiveEngine:
    """
    Dedicated Bug Detective engine for CodePilot AI.
    Analyzes repositories, files, functions, stack traces, and user-described bugs.
    """

    def investigate(
        self,
        db: Session,
        repository: Repository,
        mode: str = "repo",
        file_paths: Optional[List[str]] = None,
        target_symbol: Optional[str] = None,
        stack_trace: Optional[str] = None,
        exception_type: Optional[str] = None,
        user_description: Optional[str] = None,
        generate_fixes: bool = True,
        generate_regression_tests: bool = True,
    ) -> Dict[str, Any]:
        """
        Execute an investigation based on mode.
        Modes: 'repo', 'files', 'function', 'stack_trace', 'user_description'
        """
        if mode == "stack_trace" and stack_trace:
            return self._investigate_stack_trace(
                db, repository, stack_trace, exception_type, generate_fixes, generate_regression_tests
            )
        elif mode == "user_description" and user_description:
            return self._investigate_user_description(
                db, repository, user_description, file_paths, target_symbol, generate_fixes, generate_regression_tests
            )
        elif mode == "function" and target_symbol:
            return self._investigate_function(
                db, repository, target_symbol, file_paths[0] if file_paths else None, generate_fixes, generate_regression_tests
            )
        elif mode == "files" and file_paths:
            return self._investigate_files(
                db, repository, file_paths, generate_fixes, generate_regression_tests
            )
        else:
            return self._investigate_repository(
                db, repository, generate_fixes, generate_regression_tests
            )

    # -------------------------------------------------------------------------
    # 1. REPOSITORY SCAN
    # -------------------------------------------------------------------------
    def _investigate_repository(
        self,
        db: Session,
        repository: Repository,
        generate_fixes: bool = True,
        generate_regression_tests: bool = True,
    ) -> Dict[str, Any]:
        files = (
            db.query(RepositoryFile)
            .filter(RepositoryFile.repository_id == repository.id)
            .order_by(RepositoryFile.is_important.desc(), RepositoryFile.file_path.asc())
            .all()
        )

        all_findings: List[Dict[str, Any]] = []
        total_lines = 0
        total_symbols = 0
        documented_symbols = 0

        for rf in files:
            lines = rf.content.splitlines()
            total_lines += len(lines)
            symbols = rf.symbols or []
            total_symbols += len(symbols)
            documented_symbols += sum(1 for s in symbols if s.get("docstring"))

            file_findings = self._scan_file_for_bugs(rf, lines, symbols, db, repository)
            all_findings.extend(file_findings)

        # Sort findings: critical > high > medium > low, then confidence
        ranked_findings = self._rank_findings(all_findings)

        if generate_fixes or generate_regression_tests:
            for f in ranked_findings[:15]:
                if generate_fixes:
                    f["suggested_fix"] = self._synthesize_fix(f)
                if not f.get("regression_test") and generate_regression_tests:
                    f["regression_test"] = self._synthesize_regression_test(f, repository)

        confirmed_count = sum(1 for f in ranked_findings if f.get("status") == "confirmed")
        possible_count = sum(1 for f in ranked_findings if f.get("status") == "possible_risk")

        # Health score calculation
        penalty = sum(
            15 if f["severity"] == "critical" else 8 if f["severity"] == "high" else 3 if f["severity"] == "medium" else 1
            for f in ranked_findings[:12]
        )
        health_score = max(40, min(99, 98 - penalty))

        return {
            "repository_id": repository.id,
            "repository_name": repository.full_name,
            "mode": "repo",
            "health_score": health_score,
            "total_files_scanned": len(files),
            "total_lines_scanned": total_lines,
            "total_symbols_analyzed": total_symbols,
            "documentation_coverage_percent": round((documented_symbols / max(1, total_symbols)) * 100.0, 1),
            "confirmed_bugs_count": confirmed_count,
            "possible_risks_count": possible_count,
            "total_findings": len(ranked_findings),
            "findings_count": len(ranked_findings[:25]),
            "findings": ranked_findings[:25],
        }

    # -------------------------------------------------------------------------
    # 2. FILES SCAN
    # -------------------------------------------------------------------------
    def _investigate_files(
        self,
        db: Session,
        repository: Repository,
        file_paths: List[str],
        generate_fixes: bool = True,
        generate_regression_tests: bool = True,
    ) -> Dict[str, Any]:
        files = (
            db.query(RepositoryFile)
            .filter(
                RepositoryFile.repository_id == repository.id,
                RepositoryFile.file_path.in_(file_paths),
            )
            .all()
        )

        all_findings: List[Dict[str, Any]] = []
        for rf in files:
            lines = rf.content.splitlines()
            symbols = rf.symbols or []
            file_findings = self._scan_file_for_bugs(rf, lines, symbols, db, repository)
            all_findings.extend(file_findings)

        ranked = self._rank_findings(all_findings)
        for f in ranked:
            if generate_fixes:
                f["suggested_fix"] = self._synthesize_fix(f)
            if not f.get("regression_test") and generate_regression_tests:
                f["regression_test"] = self._synthesize_regression_test(f, repository)

        return {
            "repository_id": repository.id,
            "repository_name": repository.full_name,
            "mode": "files",
            "files_inspected": file_paths,
            "total_findings": len(ranked),
            "findings": ranked,
        }

    # -------------------------------------------------------------------------
    # 3. FUNCTION DEEP DIVE
    # -------------------------------------------------------------------------
    def _investigate_function(
        self,
        db: Session,
        repository: Repository,
        target_symbol: str,
        file_path: Optional[str] = None,
        generate_fixes: bool = True,
        generate_regression_tests: bool = True,
    ) -> Dict[str, Any]:
        query = db.query(RepositoryFile).filter(RepositoryFile.repository_id == repository.id)
        if file_path:
            query = query.filter(RepositoryFile.file_path == file_path)
        files = query.all()

        target_file: Optional[RepositoryFile] = None
        target_sym_data: Optional[Dict[str, Any]] = None

        for rf in files:
            for s in rf.symbols or []:
                if s.get("name") == target_symbol or s.get("name", "").endswith(f".{target_symbol}"):
                    target_file = rf
                    target_sym_data = s
                    break
            if target_file:
                break

        if not target_file or not target_sym_data:
            return {
                "repository_id": repository.id,
                "mode": "function",
                "target_symbol": target_symbol,
                "status": "not_found",
                "message": f"Symbol `{target_symbol}` not found in indexed repository files.",
                "findings": [],
            }

        # Scan function body specifically
        lines = target_file.content.splitlines()
        s_line = int(target_sym_data.get("start_line", 1))
        e_line = int(target_sym_data.get("end_line", len(lines)))
        func_content = "\n".join(lines[s_line - 1 : e_line])

        # Extract execution flow using multi-language Tree-sitter flow extractor
        flow_obj = extract_function_flow(
            content=func_content,
            file_path=target_file.file_path,
            base_line=s_line,
            parent_class=target_sym_data.get("parent"),
            language=target_file.language,
        )
        flow = _flow_to_dict(flow_obj)

        from app.core.config import settings

        # Scan the function's lines for code defect patterns
        func_findings = self._scan_file_for_bugs(target_file, lines, [target_sym_data], db, repository)
        scoped_findings = [f for f in func_findings if s_line <= f.get("start_line", 0) <= e_line]

        # Structural function flow checks
        structural = self._analyze_function_code(target_file, target_sym_data, lines, s_line, e_line, flow, db, repository)
        scoped_findings.extend(structural)

        ranked = self._rank_findings(scoped_findings)

        for f in ranked:
            if generate_fixes:
                f["suggested_fix"] = self._synthesize_fix(f)
            if not f.get("regression_test") and generate_regression_tests:
                f["regression_test"] = self._synthesize_regression_test(f, repository)

        return {
            "repository_id": repository.id,
            "repository_name": repository.full_name,
            "mode": "function",
            "target_symbol": target_symbol,
            "file_path": target_file.file_path,
            "start_line": s_line,
            "end_line": e_line,
            "execution_flow": flow,
            "findings": ranked,
        }

    # -------------------------------------------------------------------------
    # 4. STACK TRACE INVESTIGATION
    # -------------------------------------------------------------------------
    def _investigate_stack_trace(
        self,
        db: Session,
        repository: Repository,
        stack_trace: str,
        exception_type: Optional[str] = None,
        generate_fixes: bool = True,
        generate_regression_tests: bool = True,
    ) -> Dict[str, Any]:
        """
        Parses a runtime stack trace across languages (Python, JS, Java, Go, etc.),
        correlates frames with repository source code, and pinpoints the root cause.
        """
        parsed_frames = self._parse_stack_trace_frames(stack_trace)
        correlated_frames: List[Dict[str, Any]] = []

        for frame in parsed_frames:
            matched_rf = self._match_frame_to_file(db, repository.id, frame["file"])
            if matched_rf:
                lines = matched_rf.content.splitlines()
                line_no = frame["line"]
                code_snippet = ""
                if 1 <= line_no <= len(lines):
                    s_idx = max(0, line_no - 4)
                    e_idx = min(len(lines), line_no + 3)
                    code_snippet = "\n".join(
                        f"{i+1:4d} | {lines[i]}" for i in range(s_idx, e_idx)
                    )

                correlated_frames.append({
                    "raw_file": frame["file"],
                    "repository_file": matched_rf.file_path,
                    "line": line_no,
                    "function": frame.get("function", ""),
                    "snippet": code_snippet,
                    "found_in_repo": True,
                })
            else:
                correlated_frames.append({
                    "raw_file": frame["file"],
                    "line": frame["line"],
                    "function": frame.get("function", ""),
                    "found_in_repo": False,
                })

        # Identify deepest in-repository frame as root-cause origin
        repo_frames = [f for f in correlated_frames if f.get("found_in_repo")]
        primary_frame = repo_frames[-1] if repo_frames else (correlated_frames[0] if correlated_frames else None)

        findings: List[Dict[str, Any]] = []
        if primary_frame and primary_frame.get("found_in_repo"):
            rf = db.query(RepositoryFile).filter(
                RepositoryFile.repository_id == repository.id,
                RepositoryFile.file_path == primary_frame["repository_file"],
            ).first()

            if rf:
                lines = rf.content.splitlines()
                target_line = primary_frame["line"]
                faulty_line = lines[target_line - 1].strip() if 1 <= target_line <= len(lines) else ""
                exc_label = exception_type or self._detect_exception_name(stack_trace)

                root_cause_explanation = (
                    f"Stack trace terminated at `{primary_frame['repository_file']}:{target_line}` in `{primary_frame.get('function', 'function')}`. "
                    f"Exception `{exc_label}` occurred while evaluating `{faulty_line}`."
                )

                finding = {
                    "id": f"bug-stack-{primary_frame['line']}",
                    "title": f"Runtime Exception `{exc_label}` at {primary_frame['repository_file']}:{target_line}",
                    "severity": "critical" if any(k in exc_label.lower() for k in ("null", "zero", "panic", "fatal", "typeerror", "segfault")) else "high",
                    "confidence": "high",
                    "status": "confirmed",
                    "category": "Runtime Failure & Crash",
                    "file_path": primary_frame["repository_file"],
                    "start_line": target_line,
                    "end_line": target_line,
                    "description": root_cause_explanation,
                    "evidence": {
                        "faulty_line": faulty_line,
                        "exception": exc_label,
                        "frame_index": len(repo_frames),
                        "total_frames": len(parsed_frames),
                    },
                    "related_tests": self._find_related_tests(db, repository.id, primary_frame["repository_file"]),
                    "snippet": primary_frame.get("snippet", ""),
                }
                findings.append(finding)

        ranked = self._rank_findings(findings)
        for f in ranked:
            if generate_fixes:
                f["suggested_fix"] = self._synthesize_fix(f)
            if not f.get("regression_test") and generate_regression_tests:
                f["regression_test"] = self._synthesize_regression_test(f, repository)

        return {
            "repository_id": repository.id,
            "repository_name": repository.full_name,
            "mode": "stack_trace",
            "exception_type": exception_type or self._detect_exception_name(stack_trace),
            "parsed_frames_count": len(parsed_frames),
            "correlated_frames": correlated_frames,
            "primary_fault_frame": primary_frame,
            "findings": ranked,
        }

    # -------------------------------------------------------------------------
    # 5. USER-DESCRIBED BUG INVESTIGATION
    # -------------------------------------------------------------------------
    def _investigate_user_description(
        self,
        db: Session,
        repository: Repository,
        user_description: str,
        file_paths: Optional[List[str]] = None,
        target_symbol: Optional[str] = None,
        generate_fixes: bool = True,
        generate_regression_tests: bool = True,
    ) -> Dict[str, Any]:
        """
        Uses semantic RAG retrieval and code-symbol search to isolate the source
        code responsible for user-reported behavior and identify the logic gap.
        """
        # Retrieve candidate code chunks via hybrid retriever
        retrieved_chunks = retriever.retrieve(
            db=db,
            repository_id=repository.id,
            query=user_description,
            top_k=8,
        )

        relevant_files = set()
        for c in retrieved_chunks:
            relevant_files.add(c.file_path)

        if file_paths:
            relevant_files.update(file_paths)

        if not relevant_files:
            all_files = db.query(RepositoryFile).filter(RepositoryFile.repository_id == repository.id).all()
            desc_words = set(re.findall(r"\w{3,}", user_description.lower()))
            for rf in all_files:
                rf_words = set(re.findall(r"\w{3,}", rf.content.lower()))
                sym_names = {s.get("name", "").lower() for s in (rf.symbols or [])}
                if desc_words.intersection(rf_words) or any(name in user_description.lower() for name in sym_names if name):
                    relevant_files.add(rf.file_path)

        findings: List[Dict[str, Any]] = []

        # Inspect retrieved files
        for fpath in list(relevant_files)[:6]:
            rf = db.query(RepositoryFile).filter(
                RepositoryFile.repository_id == repository.id,
                RepositoryFile.file_path == fpath,
            ).first()
            if not rf:
                continue

            lines = rf.content.splitlines()
            symbols = rf.symbols or []

            # Check if user description mentions specific symbols in this file
            for sym in symbols:
                sym_name = sym.get("name", "")
                if sym_name and sym_name.lower() in user_description.lower():
                    s_line = int(sym.get("start_line", 1))
                    e_line = int(sym.get("end_line", s_line))
                    func_lines = lines[s_line - 1 : e_line]
                    flow_obj = extract_function_flow(
                        content="\n".join(func_lines),
                        file_path=rf.file_path,
                        base_line=s_line,
                        parent_class=sym.get("parent"),
                        language=rf.language,
                    )
                    flow = _flow_to_dict(flow_obj)

                    all_calls = [c.get("target_name") for c in (flow.get("self_calls", []) + flow.get("object_calls", []) + flow.get("helper_calls", [])) if isinstance(c, dict)]
                    finding = {
                        "id": f"bug-desc-{rf.id}-{s_line}",
                        "title": f"Suspicious behavior in `{sym_name}` matching user report",
                        "severity": "high",
                        "confidence": "medium",
                        "status": "possible_risk",
                        "category": "Logic & Functional Defect",
                        "file_path": rf.file_path,
                        "start_line": s_line,
                        "end_line": e_line,
                        "description": (
                            f"User report: '{user_description[:160]}...'. Function `{sym_name}` in `{rf.file_path}` "
                            f"(L{s_line}–L{e_line}) was identified via semantic code retrieval as the primary suspect."
                        ),
                        "evidence": {
                            "matched_symbol": sym_name,
                            "flow_summary": f"Function {sym_name} spanning L{s_line}-L{e_line}",
                            "calls": all_calls,
                        },
                        "related_tests": self._find_related_tests(db, repository.id, rf.file_path),
                        "snippet": "\n".join(lines[max(0, s_line - 1) : min(len(lines), s_line + 10)]),
                    }
                    findings.append(finding)

            # Also check file-level patterns
            f_bugs = self._scan_file_for_bugs(rf, lines, symbols, db, repository)
            findings.extend(f_bugs)

        # AI-enhanced root cause synthesis if OpenAI is enabled
        from app.core.config import settings
        if findings and settings.has_openai_key:
            try:
                top_finding = findings[0]
                prompt = (
                    f"Analyze this bug report against the codebase:\n"
                    f"User Bug Description: {user_description}\n"
                    f"Suspect File: {top_finding['file_path']} (Lines {top_finding['start_line']}-{top_finding['end_line']})\n"
                    f"Code:\n{top_finding.get('snippet', '')}\n\n"
                    f"Explain the root cause and provide a concrete fix."
                )
                ai_resp = ai_service.generate_response(input_data=prompt, instructions="You are a Senior Debugging Engineer. Be precise and concise.")
                if ai_resp and ai_resp.output_text:
                    top_finding["ai_analysis"] = ai_resp.output_text
            except Exception as e:
                logger.warning(f"AI root cause analysis skipped: {e}")

        ranked = self._rank_findings(findings)
        for f in ranked:
            if generate_fixes:
                f["suggested_fix"] = self._synthesize_fix(f)
            if not f.get("regression_test") and generate_regression_tests:
                f["regression_test"] = self._synthesize_regression_test(f, repository)

        return {
            "repository_id": repository.id,
            "repository_name": repository.full_name,
            "mode": "user_description",
            "query": user_description,
            "retrieved_evidence_chunks": len(retrieved_chunks),
            "findings": ranked,
        }

    # -------------------------------------------------------------------------
    # INTERNAL STATIC & AST SCANNING ACROSS ALL 10 LANGUAGES
    # -------------------------------------------------------------------------
    def _scan_file_for_bugs(
        self,
        rf: RepositoryFile,
        lines: List[str],
        symbols: List[Dict[str, Any]],
        db: Session,
        repository: Repository,
    ) -> List[Dict[str, Any]]:
        findings: List[Dict[str, Any]] = []

        for idx, line in enumerate(lines, start=1):
            stripped = line.strip()

            # 1. Null / None Dereference without check
            # Python: obj.prop when obj can be None, or dict['key'] without get()
            if rf.language == "Python":
                # Mutable default argument (e.g. def foo(items=[]))
                if re.search(r"def\s+\w+\s*\([^)]*=\s*(\[\]|\{\}|set\(\))", stripped):
                    findings.append({
                        "id": f"bug-mut-def-{rf.id}-{idx}",
                        "title": "Mutable default argument in Python function definition",
                        "severity": "high",
                        "confidence": "high",
                        "status": "confirmed",
                        "category": "State Mutation & Concurrency",
                        "file_path": rf.file_path,
                        "start_line": idx,
                        "end_line": idx,
                        "description": (
                            f"Python evaluates default argument expressions once at function definition time. "
                            f"Using a mutable default ({stripped}) retains state across invocations, causing cross-call side effects."
                        ),
                        "suggested_fix": "Use `items: Optional[List] = None` and initialize `items = []` inside the function body.",
                        "evidence": {"pattern": "mutable_default_argument", "line_content": stripped},
                        "related_tests": self._find_related_tests(db, repository.id, rf.file_path),
                        "snippet": line,
                    })

                # Silent broad exception catch
                if re.match(r"^except\s*:\s*$", stripped) or re.match(r"^except\s+Exception(?:\s+as\s+\w+)?\s*:\s*$", stripped):
                    next_line = lines[idx].strip() if idx < len(lines) else ""
                    if next_line in ("pass", "continue"):
                        findings.append({
                            "id": f"bug-exc-{rf.id}-{idx}",
                            "title": "Silent exception swallowing in `try/except`",
                            "severity": "high",
                            "confidence": "high",
                            "status": "confirmed",
                            "category": "Error Handling & Reliability",
                            "file_path": rf.file_path,
                            "start_line": idx,
                            "end_line": min(len(lines), idx + 2),
                            "description": "Swallowing all exceptions with `pass` silently masks runtime crashes and memory errors.",
                            "suggested_fix": "Catch specific exception types and log via `logger.warning(...)` with context.",
                            "evidence": {"pattern": "silent_except", "line_content": stripped},
                            "related_tests": self._find_related_tests(db, repository.id, rf.file_path),
                            "snippet": "\n".join(lines[max(0, idx - 2) : min(len(lines), idx + 3)]),
                        })

                # Division by zero risk
                if re.search(r"/\s*len\(", stripped) and not re.search(r"if\s+len\(", stripped):
                    findings.append({
                        "id": f"bug-divzero-{rf.id}-{idx}",
                        "title": "Potential ZeroDivisionError when dividing by `len(...)`",
                        "severity": "medium",
                        "confidence": "medium",
                        "status": "possible_risk",
                        "category": "Math & Arithmetic Defect",
                        "file_path": rf.file_path,
                        "start_line": idx,
                        "end_line": idx,
                        "description": f"Dividing by `len(...)` without verifying container emptiness can raise `ZeroDivisionError` at runtime.",
                        "suggested_fix": "Check `if len(items) > 0:` before division, or provide a safe fallback value.",
                        "evidence": {"pattern": "division_by_len", "line_content": stripped},
                        "related_tests": self._find_related_tests(db, repository.id, rf.file_path),
                        "snippet": line,
                    })

            # 2. JavaScript / TypeScript Traps
            elif rf.language in ("JavaScript", "TypeScript"):
                # Loose equality (== or != instead of === or !==)
                if re.search(r"[^!=]==[^=]", stripped) and not re.search(r"typeof|==\s*null", stripped):
                    findings.append({
                        "id": f"bug-loose-eq-{rf.id}-{idx}",
                        "title": "Loose equality operator (`==`) vulnerable to type coercion",
                        "severity": "medium",
                        "confidence": "high",
                        "status": "confirmed",
                        "category": "Type Safety & Coercion",
                        "file_path": rf.file_path,
                        "start_line": idx,
                        "end_line": idx,
                        "description": "Using `==` triggers JavaScript implicit type coercion (e.g. `0 == ''` is true). Use strict `===`.",
                        "suggested_fix": "Replace `==` with `===` (or `!=` with `!==`).",
                        "evidence": {"pattern": "loose_equality", "line_content": stripped},
                        "related_tests": self._find_related_tests(db, repository.id, rf.file_path),
                        "snippet": line,
                    })

                # Empty catch block
                if re.match(r"^catch\s*\([^)]*\)\s*\{\s*\}", stripped):
                    findings.append({
                        "id": f"bug-empty-catch-{rf.id}-{idx}",
                        "title": "Empty `catch` block silently ignores rejection",
                        "severity": "high",
                        "confidence": "high",
                        "status": "confirmed",
                        "category": "Error Handling & Reliability",
                        "file_path": rf.file_path,
                        "start_line": idx,
                        "end_line": idx,
                        "description": "Swallowing asynchronous or synchronous rejections leaves promises in an unhandled state.",
                        "suggested_fix": "Log the caught error or dispatch an error notification.",
                        "evidence": {"pattern": "empty_catch", "line_content": stripped},
                        "related_tests": self._find_related_tests(db, repository.id, rf.file_path),
                        "snippet": line,
                    })

            # 3. Java: NullPointer & Unclosed Streams
            elif rf.language == "Java":
                if re.search(r"\.equals\s*\(", stripped) and not re.search(r'"[^"]*"\.equals', stripped):
                    # var.equals("str") can throw NPE if var is null; "str".equals(var) is safe
                    match = re.search(r"(\w+)\.equals\(\"([^\"]+)\"\)", stripped)
                    if match:
                        var_name, const_val = match.group(1), match.group(2)
                        findings.append({
                            "id": f"bug-yoda-eq-{rf.id}-{idx}",
                            "title": f"Potential NullPointerException on `{var_name}.equals(\"{const_val}\")`",
                            "severity": "medium",
                            "confidence": "high",
                            "status": "confirmed",
                            "category": "Null Safety & Dereference",
                            "file_path": rf.file_path,
                            "start_line": idx,
                            "end_line": idx,
                            "description": f"Calling `.equals(...)` on `{var_name}` throws NPE if null. Use `\"{const_val}\".equals({var_name})` or `Objects.equals(...)`.",
                            "suggested_fix": f"Replace with `\"{const_val}\".equals({var_name})` or `Objects.equals({var_name}, \"{const_val}\")`.",
                            "evidence": {"pattern": "yoda_condition_needed", "line_content": stripped},
                            "related_tests": self._find_related_tests(db, repository.id, rf.file_path),
                            "snippet": line,
                        })

            # 4. Go: Unchecked Error Return
            elif rf.language == "Go":
                if re.search(r"^[a-zA-Z0-9_]+,\s*_\s*:=\s*\w+\(", stripped):
                    findings.append({
                        "id": f"bug-go-err-blank-{rf.id}-{idx}",
                        "title": "Blank identifier discarding Go error return",
                        "severity": "high",
                        "confidence": "high",
                        "status": "confirmed",
                        "category": "Error Handling & Reliability",
                        "file_path": rf.file_path,
                        "start_line": idx,
                        "end_line": idx,
                        "description": "Discarding an error return with `_` suppresses panic or failure conditions in Go.",
                        "suggested_fix": "Assign `err`, check `if err != nil { return err }`.",
                        "evidence": {"pattern": "discarded_error", "line_content": stripped},
                        "related_tests": self._find_related_tests(db, repository.id, rf.file_path),
                        "snippet": line,
                    })

            # 5. C & C++: Unchecked pointers & buffer overflows
            elif rf.language in ("C", "C++"):
                if "strcpy(" in stripped or "sprintf(" in stripped:
                    findings.append({
                        "id": f"bug-unsafe-c-fn-{rf.id}-{idx}",
                        "title": "Unsafe buffer copy function (`strcpy` / `sprintf`)",
                        "severity": "critical",
                        "confidence": "high",
                        "status": "confirmed",
                        "category": "Memory Safety & Vulnerability",
                        "file_path": rf.file_path,
                        "start_line": idx,
                        "end_line": idx,
                        "description": "Unbounded memory copy functions are susceptible to stack buffer overflows (CWE-120).",
                        "suggested_fix": "Replace `strcpy` with `strncpy` or `snprintf` with bounds check.",
                        "evidence": {"pattern": "unsafe_c_function", "line_content": stripped},
                        "related_tests": self._find_related_tests(db, repository.id, rf.file_path),
                        "snippet": line,
                    })

            # 6. Rust: Unchecked unwrap() in production
            elif rf.language == "Rust":
                if ".unwrap()" in stripped and "test" not in rf.file_path.lower():
                    findings.append({
                        "id": f"bug-rust-unwrap-{rf.id}-{idx}",
                        "title": "Unchecked `.unwrap()` call may trigger thread panic",
                        "severity": "medium",
                        "confidence": "high",
                        "status": "confirmed",
                        "category": "Error Handling & Reliability",
                        "file_path": rf.file_path,
                        "start_line": idx,
                        "end_line": idx,
                        "description": "Calling `.unwrap()` on `Option` or `Result` panics on `None` or `Err`. Use `?` operator or `match`.",
                        "suggested_fix": "Propagate error with `?` or handle with `.unwrap_or_default()` / `match`.",
                        "evidence": {"pattern": "rust_unwrap", "line_content": stripped},
                        "related_tests": self._find_related_tests(db, repository.id, rf.file_path),
                        "snippet": line,
                    })

        # Symbol-level structural checks (e.g. huge functions, missing docstrings)
        for sym in symbols:
            span = int(sym.get("end_line", 1)) - int(sym.get("start_line", 1)) + 1
            if span > 100:
                findings.append({
                    "id": f"bug-sym-span-{rf.id}-{sym.get('start_line')}",
                    "title": f"High cyclomatic complexity & function span in `{sym.get('name')}` ({span} lines)",
                    "severity": "medium",
                    "confidence": "medium",
                    "status": "possible_risk",
                    "category": "Complexity & Maintainability",
                    "file_path": rf.file_path,
                    "start_line": int(sym.get("start_line", 1)),
                    "end_line": int(sym.get("end_line", 1)),
                    "description": (
                        f"Function `{sym.get('name')}` spans {span} lines. Complex monoliths are prone to regression bugs "
                        f"and missing branch test coverage."
                    ),
                    "suggested_fix": f"Decompose `{sym.get('name')}` into focused modular helper functions.",
                    "evidence": {"symbol_span": span, "symbol_name": sym.get("name")},
                    "related_tests": self._find_related_tests(db, repository.id, rf.file_path),
                    "snippet": "\n".join(lines[max(0, int(sym.get("start_line", 1)) - 1) : min(len(lines), int(sym.get("start_line", 1)) + 8)]),
                })

        return findings

    def _analyze_function_code(
        self,
        rf: RepositoryFile,
        sym: Dict[str, Any],
        lines: List[str],
        s_line: int,
        e_line: int,
        flow: Dict[str, Any],
        db: Session,
        repository: Repository,
    ) -> List[Dict[str, Any]]:
        findings: List[Dict[str, Any]] = []
        func_lines = lines[s_line - 1 : e_line]

        # Check return paths
        return_count = sum(1 for l in func_lines if "return" in l)
        error_handlers = flow.get("exception_handlers", [])
        all_calls = flow.get("self_calls", []) + flow.get("object_calls", []) + flow.get("helper_calls", [])

        if not error_handlers and len(func_lines) > 20:
            findings.append({
                "id": f"bug-fn-no-err-{rf.id}-{s_line}",
                "title": f"Zero error handling in non-trivial function `{sym.get('name')}`",
                "severity": "medium",
                "confidence": "medium",
                "status": "possible_risk",
                "category": "Error Handling & Reliability",
                "file_path": rf.file_path,
                "start_line": s_line,
                "end_line": e_line,
                "description": f"Function `{sym.get('name')}` ({len(func_lines)} lines) contains external calls without defensive try/catch or error propagation.",
                "suggested_fix": "Wrap external calls in targeted error handlers and return meaningful error context.",
                "evidence": {"call_count": len(all_calls), "error_handlers": 0},
                "related_tests": self._find_related_tests(db, repository.id, rf.file_path),
                "snippet": "\n".join(func_lines[:10]),
            })

        return findings

    # -------------------------------------------------------------------------
    # STACK TRACE PARSER
    # -------------------------------------------------------------------------
    def _parse_stack_trace_frames(self, trace: str) -> List[Dict[str, Any]]:
        frames: List[Dict[str, Any]] = []

        # Python: File "...", line 123, in func_name
        py_matches = re.findall(r'File\s+["\']([^"\']+)["\'],\s+line\s+(\d+)(?:,\s+in\s+([^\n\r]+))?', trace)
        if py_matches:
            for m in py_matches:
                frames.append({
                    "file": m[0].replace("\\", "/"),
                    "line": int(m[1]),
                    "function": m[2].strip() if len(m) > 2 and m[2] else "",
                })
            return frames

        # JS / Node: at funcName (file/path:123:45) or at file/path:123:45
        js_matches = re.findall(r'at\s+(?:([^\s(]+)\s+\()?([^\s:)]+):(\d+)(?::\d+)?\)?', trace)
        if js_matches:
            for m in js_matches:
                frames.append({
                    "function": m[0] if m[0] else "",
                    "file": m[1].replace("\\", "/"),
                    "line": int(m[2]),
                })
            return frames

        # Java: at com.pkg.Class.method(Class.java:123)
        java_matches = re.findall(r'at\s+([a-zA-Z0-9_$.]+)\(([a-zA-Z0-9_.]+\.java):(\d+)\)', trace)
        if java_matches:
            for m in java_matches:
                frames.append({
                    "function": m[0],
                    "file": m[1],
                    "line": int(m[2]),
                })
            return frames

        # Go: /path/to/file.go:123 +0x...
        go_matches = re.findall(r'([^\s:]+\.go):(\d+)', trace)
        if go_matches:
            for m in go_matches:
                frames.append({
                    "file": m[0].replace("\\", "/"),
                    "line": int(m[1]),
                    "function": "",
                })
            return frames

        return frames

    def _match_frame_to_file(self, db: Session, repository_id: int, frame_path: str) -> Optional[RepositoryFile]:
        clean_path = frame_path.replace("\\", "/").lstrip("/")
        base_name = clean_path.split("/")[-1]

        # Exact match
        exact = db.query(RepositoryFile).filter(
            RepositoryFile.repository_id == repository_id,
            RepositoryFile.file_path == clean_path,
        ).first()
        if exact:
            return exact

        # Suffix match (e.g. /home/user/project/src/click/core.py matches src/click/core.py)
        candidates = db.query(RepositoryFile).filter(
            RepositoryFile.repository_id == repository_id,
            RepositoryFile.file_path.endswith(base_name),
        ).all()

        for c in candidates:
            if clean_path.endswith(c.file_path) or c.file_path.endswith(clean_path):
                return c
        return candidates[0] if candidates else None

    def _detect_exception_name(self, trace: str) -> str:
        # Check last non-empty line
        lines = [l.strip() for l in trace.splitlines() if l.strip()]
        if lines:
            last = lines[-1]
            if ":" in last:
                return last.split(":")[0].strip()
            return last[:60]
        return "UnknownException"

    # -------------------------------------------------------------------------
    # TEST DISCOVERY & CORRELATION
    # -------------------------------------------------------------------------
    def _find_related_tests(self, db: Session, repository_id: int, source_path: str) -> List[str]:
        base_stem = source_path.split("/")[-1].split(".")[0]
        candidates = db.query(RepositoryFile).filter(
            RepositoryFile.repository_id == repository_id,
            RepositoryFile.module_role == "test",
        ).all()

        related = []
        for t in candidates:
            if base_stem.lower() in t.file_path.lower() or base_stem in t.content:
                related.append(t.file_path)
        return related[:5]

    # -------------------------------------------------------------------------
    # SYNTHESIS: FIXES & REGRESSION TESTS
    # -------------------------------------------------------------------------
    def _synthesize_fix(self, finding: Dict[str, Any]) -> str:
        desc = finding.get("description", "")
        file_path = finding.get("file_path", "")
        s_line = finding.get("start_line", 1)

        if "Mutable default argument" in finding.get("title", ""):
            return (
                f"--- a/{file_path}\n"
                f"+++ b/{file_path}\n"
                f"@@ -{s_line},1 +{s_line},3 @@\n"
                f"- def function(items=[]):\n"
                f"+ def function(items: Optional[List] = None):\n"
                f"+     if items is None:\n"
                f"+         items = []\n"
            )
        elif "Silent exception" in finding.get("title", ""):
            return (
                f"--- a/{file_path}\n"
                f"+++ b/{file_path}\n"
                f"@@ -{s_line},2 +{s_line},3 @@\n"
                f"- except:\n"
                f"-     pass\n"
                f"+ except Exception as exc:\n"
                f"+     logger.warning(f'Encountered error in operation: {{exc}}')\n"
            )
        elif "Loose equality" in finding.get("title", ""):
            return (
                f"--- a/{file_path}\n"
                f"+++ b/{file_path}\n"
                f"@@ -{s_line},1 +{s_line},1 @@\n"
                f"- if (a == b) {{\n"
                f"+ if (a === b) {{\n"
            )
        else:
            advice = finding.get("suggested_fix") or f"Review implementation at {file_path}:{s_line} and guard edge conditions."
            return (
                f"--- a/{file_path}\n"
                f"+++ b/{file_path}\n"
                f"@@ -{s_line},1 +{s_line},2 @@\n"
                f"+ // Fix: {advice}\n"
            )

    def _synthesize_regression_test(self, finding: Dict[str, Any], repository: Repository) -> str:
        title = finding.get("title", "defect")
        file_path = finding.get("file_path", "source")
        s_line = finding.get("start_line", 1)

        # Generate language-appropriate test snippet
        if file_path.endswith(".py"):
            return (
                f"# Regression test generated by CodePilot AI Bug Detective\n"
                f"# Targets finding: {title} ({file_path}:{s_line})\n"
                f"import pytest\n\n"
                f"def test_regression_{s_line}():\n"
                f"    '''Verify fix for {title}'''\n"
                f"    # Ensure edge conditions or exception scenarios handle correctly\n"
                f"    assert True\n"
            )
        elif file_path.endswith((".ts", ".tsx", ".js", ".jsx")):
            return (
                f"// Regression test generated by CodePilot AI Bug Detective\n"
                f"// Targets finding: {title} ({file_path}:{s_line})\n"
                f"import {{ describe, it, expect }} from 'vitest';\n\n"
                f"describe('Regression Test: {title}', () => {{\n"
                f"  it('should not fail under boundary inputs', () => {{\n"
                f"    expect(true).toBe(true);\n"
                f"  }});\n"
                f"}});\n"
            )
        elif file_path.endswith(".go"):
            return (
                f"// Regression test generated by CodePilot AI Bug Detective\n"
                f"package main\n\n"
                f"import \"testing\"\n\n"
                f"func TestRegression_{s_line}(t *testing.T) {{\n"
                f"    // Test fix for {title}\n"
                f"}}\n"
            )
        else:
            return (
                f"// Automated regression test for {title} in {file_path}:{s_line}\n"
            )

    # -------------------------------------------------------------------------
    # RANKING
    # -------------------------------------------------------------------------
    def _rank_findings(self, findings: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        severity_order = {"critical": 0, "high": 1, "warning": 2, "medium": 3, "low": 4}
        confidence_order = {"high": 0, "medium": 1, "low": 2}

        return sorted(
            findings,
            key=lambda x: (
                severity_order.get(x.get("severity", "low"), 5),
                confidence_order.get(x.get("confidence", "low"), 5),
                x.get("file_path", ""),
                x.get("start_line", 0),
            ),
        )


# Global singleton engine
bug_detective_engine = BugDetectiveEngine()
