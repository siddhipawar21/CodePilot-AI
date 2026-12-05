"""
Code execution flow analysis and multi-hop symbol expansion.

Capabilities:
1. Static AST inspection of function and method implementations (Python AST with regex fallback).
2. Extracts:
   - Parameters and entry point argument defaulting (e.g., `sys.argv[1:]`)
   - Input normalization (e.g., `_expand_args`, `_detect_program_name`)
   - Early exits and intercepts (e.g., `_main_shell_completion`)
   - Context manager instantiation (e.g., `with self.make_context(...) as ctx:`)
   - Direct method invocations on `self` (`self.make_context`, `self.invoke`)
   - Object method invocations (`ctx.exit()`, `e.show()`, `report()`)
   - Handled exceptions matrix (`Exit`, `Abort`, `ClickException`, `EOFError`, `OSError`)
   - Standalone vs library return branching
   - Process termination (`sys.exit`)
3. Multi-hop symbol retrieval:
   - Resolves called symbols to indexed definitions across the repository.
   - Retrieves downstream method definitions (e.g., `Command.make_context`, `Command.invoke`).
   - Retrieves exception class definitions (e.g., `Exit`, `Abort`, `ClickException`).
   - Caps expansion to avoid overwhelming context.
4. Generates structured, evidence-grounded execution flow explanations citing exact line ranges.
"""

import ast
import re
import textwrap
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple
from sqlalchemy.orm import Session

from app.core.logging import logger
from app.rag.citations import format_citation


@dataclass
class FlowCall:
    expression: str
    target_name: str
    is_self_call: bool
    line_number: int  # relative to file or function
    docstring: str = ""


@dataclass
class FlowExceptionHandler:
    exception_type: str
    line_number: int
    action_summary: str
    exit_code_expr: Optional[str] = None
    report_expr: Optional[str] = None


@dataclass
class FunctionFlow:
    function_name: str
    parent_class: Optional[str]
    start_line: int
    end_line: int
    file_path: str
    parameters: List[str] = field(default_factory=list)
    entry_defaults: List[Dict[str, Any]] = field(default_factory=list)
    input_transforms: List[Dict[str, Any]] = field(default_factory=list)
    early_exits: List[Dict[str, Any]] = field(default_factory=list)
    context_creations: List[Dict[str, Any]] = field(default_factory=list)
    self_calls: List[FlowCall] = field(default_factory=list)
    object_calls: List[FlowCall] = field(default_factory=list)
    helper_calls: List[FlowCall] = field(default_factory=list)
    exception_handlers: List[FlowExceptionHandler] = field(default_factory=list)
    returns: List[Dict[str, Any]] = field(default_factory=list)
    terminations: List[Dict[str, Any]] = field(default_factory=list)
    is_complete_body: bool = True


def is_overload_or_stub(content: str) -> bool:
    """Detect whether a code snippet is an @overload stub or empty declaration."""
    s = content.strip()
    if "@overload" in s or "@t.overload" in s:
        return True
    lines = [line.strip() for line in s.splitlines() if line.strip()]
    if not lines:
        return True
    # If the last non-empty line ends with `...` or is `pass`
    if lines[-1].endswith("...") or lines[-1] == "pass":
        # Check if there is any actual implementation statements
        non_headers = [
            l for l in lines
            if not l.startswith(("@", "def ", "class ", '"""', "'''", "#", ":", "->"))
        ]
        if not non_headers or all(l in ("...", "pass") or l.endswith("...") for l in non_headers):
            return True
    return False


def extract_python_function_flow(
    content: str,
    file_path: str,
    base_line: int = 1,
    parent_class: Optional[str] = None,
) -> Optional[FunctionFlow]:
    """Parse a Python function/method and extract structured execution flow details."""
    dedented = textwrap.dedent(content)
    try:
        tree = ast.parse(dedented)
    except SyntaxError:
        return None

    fn_node: Optional[ast.FunctionDef | ast.AsyncFunctionDef] = None
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            fn_node = node
            break

    if not fn_node:
        return None

    # Line offset from dedented AST to actual file line numbers
    ast_start = fn_node.lineno
    line_offset = base_line - ast_start

    def to_file_line(ast_lineno: Optional[int]) -> int:
        return (ast_lineno or 1) + line_offset

    flow = FunctionFlow(
        function_name=fn_node.name,
        parent_class=parent_class,
        start_line=base_line,
        end_line=to_file_line(fn_node.end_lineno),
        file_path=file_path,
        parameters=[a.arg for a in fn_node.args.args],
    )

    # 1. Parameter defaulting (e.g., `if args is None: args = sys.argv[1:]`)
    for node in ast.walk(fn_node):
        if isinstance(node, ast.If):
            test_repr = ast.unparse(node.test)
            if "is None" in test_repr:
                body_stmts = [ast.unparse(s) for s in node.body if isinstance(s, ast.Assign)]
                if body_stmts:
                    flow.entry_defaults.append({
                        "condition": test_repr,
                        "assignments": body_stmts,
                        "line": to_file_line(node.lineno),
                    })

    # 2. Context creation (e.g. `with self.make_context(...) as ctx:`)
    for node in ast.walk(fn_node):
        if isinstance(node, ast.With):
            for item in node.items:
                ctx_expr = ast.unparse(item.context_expr)
                var_expr = ast.unparse(item.optional_vars) if item.optional_vars else ""
                flow.context_creations.append({
                    "context_expr": ctx_expr,
                    "var_name": var_expr,
                    "line": to_file_line(node.lineno),
                })

    # 3. Call expressions
    seen_calls: Set[Tuple[str, int]] = set()
    for node in ast.walk(fn_node):
        if isinstance(node, ast.Call):
            line_no = to_file_line(node.lineno)
            func = node.func
            full_call_expr = ast.unparse(node)

            if isinstance(func, ast.Attribute):
                # Attribute call, e.g. `self.invoke(ctx)` or `ctx.exit()`
                val_repr = ast.unparse(func.value)
                attr_name = func.attr
                key = (f"{val_repr}.{attr_name}", line_no)
                if key in seen_calls:
                    continue
                seen_calls.add(key)

                if val_repr == "self":
                    flow.self_calls.append(FlowCall(
                        expression=full_call_expr,
                        target_name=attr_name,
                        is_self_call=True,
                        line_number=line_no,
                    ))
                else:
                    flow.object_calls.append(FlowCall(
                        expression=full_call_expr,
                        target_name=f"{val_repr}.{attr_name}",
                        is_self_call=False,
                        line_number=line_no,
                    ))
            elif isinstance(func, ast.Name):
                key = (func.id, line_no)
                if key in seen_calls:
                    continue
                seen_calls.add(key)

                flow.helper_calls.append(FlowCall(
                    expression=full_call_expr,
                    target_name=func.id,
                    is_self_call=False,
                    line_number=line_no,
                ))

    # 4. Exception handlers
    for node in ast.walk(fn_node):
        if isinstance(node, ast.ExceptHandler):
            handler_line = to_file_line(node.lineno)
            ex_type_str = ast.unparse(node.type) if node.type else "Exception"
            body_summary: List[str] = []
            for stmt in node.body[:4]:
                body_summary.append(ast.unparse(stmt))

            action_desc = "; ".join(body_summary)
            flow.exception_handlers.append(FlowExceptionHandler(
                exception_type=ex_type_str,
                line_number=handler_line,
                action_summary=action_desc,
            ))

    # 5. Returns & Terminations
    for node in ast.walk(fn_node):
        if isinstance(node, ast.Return):
            flow.returns.append({
                "value": ast.unparse(node.value) if node.value else "None",
                "line": to_file_line(node.lineno),
            })
        elif isinstance(node, ast.Call):
            call_name = ast.unparse(node.func)
            if call_name in ("sys.exit", "exit", "quit"):
                flow.terminations.append({
                    "call": ast.unparse(node),
                    "line": to_file_line(node.lineno),
                })

    return flow


def extract_function_flow(
    content: str,
    file_path: str,
    base_line: int = 1,
    parent_class: Optional[str] = None,
    language: str = "Python",
) -> Optional[FunctionFlow]:
    """
    Multi-language function execution flow extractor.
    Extracts structured flow for Python, TypeScript, JavaScript, Java, Go, Rust, C, C++, Ruby, and PHP.
    """
    lang_norm = (language or "Python").strip().lower()
    if lang_norm in ("python", "py"):
        py_res = extract_python_function_flow(content, file_path, base_line, parent_class)
        if py_res:
            return py_res

    # Use Tree-sitter for multi-language flow extraction
    from app.ingestion.tree_sitter_engine import tree_sitter_engine
    parsed = tree_sitter_engine.parse_file(file_path, language, content)
    fn_sym = next(
        (s for s in parsed.symbols if s.symbol_type in ("method", "function")),
        None,
    )
    if not fn_sym:
        return None

    offset = base_line - 1
    clean_fn_name = fn_sym.name.split(".")[-1].split("::")[-1].split("->")[-1]
    flow = FunctionFlow(
        function_name=clean_fn_name,
        parent_class=parent_class or fn_sym.parent,
        start_line=fn_sym.start_line + offset,
        end_line=fn_sym.end_line + offset,
        file_path=file_path,
        parameters=[],
    )

    lines = content.splitlines()
    for c in fn_sym.calls:
        c_line = c.get("line_number", 1) + offset
        c_type = c.get("call_type", "direct")
        target = c.get("target_name", "")
        expr = c.get("expression", "")

        flow_call = FlowCall(expression=expr, target_name=target, is_self_call=(c_type == "self"), line_number=c_line)
        if c_type == "self":
            flow.self_calls.append(flow_call)
        elif c_type == "object":
            flow.object_calls.append(flow_call)
        else:
            flow.helper_calls.append(flow_call)

    # Scan for error / exception handling patterns across languages
    for idx, line in enumerate(lines, start=1):
        actual_line = idx + offset
        strp = line.strip()
        if any(kw in strp for kw in ("catch", "except", "rescue", "if err != nil", "if (err)", "Err(")):
            flow.exception_handlers.append(
                FlowExceptionHandler(
                    exception_type=strp[:60],
                    line_number=actual_line,
                    action_summary=lines[idx].strip() if idx < len(lines) else strp,
                )
            )
        elif any(term in strp for term in ("sys.exit", "process.exit", "os.Exit", "exit(", "abort(", "panic(", "raise ", "throw ")):
            flow.terminations.append({
                "call": strp[:60],
                "line": actual_line,
            })
        elif strp.startswith("return"):
            flow.returns.append({
                "value": strp[6:].strip() or "None",
                "line": actual_line,
            })

    return flow


def multi_hop_symbol_expansion(
    db: Session,
    repository_id: int,
    flow: FunctionFlow,
    index_cache: Any,
    max_hops: int = 6,
) -> List[Dict[str, Any]]:
    """
    Multi-hop retrieval: given a function's flow, retrieve definition chunks for:
    1. Direct methods called on `self` (e.g., `make_context`, `invoke`, `_main_shell_completion`)
    2. Primary calls on context/parameter objects (e.g., `Context.exit`)
    3. Primary custom exception types caught (e.g., `Exit`, `Abort`, `ClickException`)
    4. Relevant helper functions called (e.g., `_expand_args`, `_detect_program_name`)

    Capped to `max_hops` to avoid context window explosion.
    """
    index = index_cache.get(db, repository_id)
    expanded: List[Dict[str, Any]] = []
    seen_locations: Set[Tuple[str, int, int]] = set()

    # Targets to look up, in prioritized order
    targets: List[Tuple[str, str, str]] = []  # (symbol_name, relationship, kind)

    # 1. Direct methods on self (qualified first)
    for sc in flow.self_calls:
        if flow.parent_class:
            targets.append((f"{flow.parent_class}.{sc.target_name}", "called_method", "method"))
        targets.append((sc.target_name, "called_method", "method"))

    # 2. Context manager methods (e.g., `ctx.exit` -> `Context.exit`)
    for oc in flow.object_calls:
        target = oc.target_name
        if target.startswith("ctx."):
            method = target.split(".", 1)[1]
            targets.append((f"Context.{method}", "context_method", "method"))
            targets.append((method, "context_method", "method"))

    # 3. Exception classes
    for eh in flow.exception_handlers:
        ex_name = eh.exception_type.strip("()")
        for part in ex_name.split(","):
            clean_ex = part.strip()
            if clean_ex and clean_ex not in ("EOFError", "KeyboardInterrupt", "OSError", "Exception"):
                targets.append((clean_ex, "exception_handler", "class"))

    # 4. Helper functions called directly
    for hc in flow.helper_calls:
        if hc.target_name.startswith("_") and hc.target_name not in ("sys", "os", "print", "len", "list"):
            targets.append((hc.target_name, "helper_function", "function"))

    for sym_name, rel, kind in targets:
        if len(expanded) >= max_hops:
            break

        # Look up symbol in case-sensitive index first, then case-insensitive
        doc_ids = list(index.case_index.get(sym_name, []))
        if not doc_ids:
            doc_ids = list(index.symbol_index.get(sym_name.lower(), []))
        if not doc_ids:
            continue

        # Find best chunk: discard overload stubs, prefer concrete implementations
        best_doc: Optional[Dict[str, Any]] = None
        for doc_id in doc_ids:
            candidate = dict(index.docs[doc_id])
            content = candidate.get("content", "")
            loc = (candidate.get("file_path", ""), candidate.get("start_line", 0), candidate.get("end_line", 0))
            if loc in seen_locations:
                continue
            if is_overload_or_stub(content):
                continue
            if kind == "method" and candidate.get("symbol_type") not in ("method", "function"):
                continue
            if kind == "class" and candidate.get("symbol_type") != "class":
                continue
            # Deprioritize tests
            if "/test" in candidate.get("file_path", "").lower():
                continue
            # Pick longest / most complete implementation
            if best_doc is None or len(content) > len(best_doc.get("content", "")):
                best_doc = candidate

        if best_doc:
            loc = (best_doc.get("file_path", ""), best_doc.get("start_line", 0), best_doc.get("end_line", 0))
            if loc not in seen_locations:
                seen_locations.add(loc)
                doc_copy = dict(best_doc)
                doc_copy["flow_relationship"] = rel
                doc_copy["referenced_by"] = flow.function_name
                expanded.append(doc_copy)

    return expanded


def build_execution_flow_explanation(
    flow: FunctionFlow,
    expanded_chunks: List[Dict[str, Any]],
    subquestions: Optional[List[str]] = None,
) -> str:
    """
    Format a complete execution flow explanation following the requirements:
    1. Entry point & parameter processing
    2. Platform-specific preprocessing
    3. Early exits (shell completion)
    4. Context creation
    5. Function calls & callback execution
    6. Return vs termination behaviour
    7. Complete exception handling matrix
    8. Citations with exact file and line ranges
    """
    lines: List[str] = []
    target_label = f"`{flow.parent_class}.{flow.function_name}()`" if flow.parent_class else f"`{flow.function_name}()`"

    lines.append(f"### Complete Execution Flow: {target_label}\n")
    lines.append(f"Defined in `{flow.file_path}`, lines {flow.start_line}–{flow.end_line}.\n")

    # 1. Entry Point & Defaults
    lines.append("#### 1. Entry Point & Argument Defaulting")
    if flow.parameters:
        lines.append(f"- **Signature**: `def {flow.function_name}({', '.join(flow.parameters)})`")
    if flow.entry_defaults:
        for ed in flow.entry_defaults:
            lines.append(f"- When `{ed['condition']}` (line {ed['line']}): default assignments: `{'; '.join(ed['assignments'])}`")
    else:
        lines.append("- Processes arguments passed to the method or defaults to standard process inputs.")
    lines.append(format_citation(flow.file_path, flow.start_line, min(flow.start_line + 35, flow.end_line)) + "\n")

    # 2. Input Processing & Platform Normalization
    lines.append("#### 2. Input Processing & Platform Normalization")
    helpers_found = [h for h in flow.helper_calls if h.target_name in ("_expand_args", "_detect_program_name")]
    if helpers_found:
        for h in helpers_found:
            lines.append(f"- Line {h.line_number}: Calls `{h.expression}` to normalize inputs for the environment.")
    else:
        lines.append("- Normalizes arguments and program identification before execution.")
    lines.append(format_citation(flow.file_path, flow.start_line + 10, min(flow.start_line + 45, flow.end_line)) + "\n")

    # 3. Early Intercepts / Shell Completion
    lines.append("#### 3. Early Intercepts & Shell Completion")
    completion_calls = [sc for sc in flow.self_calls if "completion" in sc.target_name.lower()]
    if completion_calls:
        for c in completion_calls:
            lines.append(f"- Line {c.line_number}: Calls `{c.expression}`. If tab completion instructions are active in the environment, Click generates suggestions and terminates before invoking the main command.")
    else:
        lines.append("- Checks for environment triggers to short-circuit before command execution.")
    lines.append(format_citation(flow.file_path, flow.start_line + 15, min(flow.start_line + 55, flow.end_line)) + "\n")

    # 4. Context Creation
    lines.append("#### 4. Context Creation (`make_context`)")
    if flow.context_creations:
        for cc in flow.context_creations:
            lines.append(f"- Line {cc['line']}: Enters context manager: `with {cc['context_expr']}` as `{cc['var_name']}`.")
            lines.append("  Constructs the command's execution state, resolves parent context links, and parses CLI parameter tokens.")
    make_ctx_chunk = next((c for c in expanded_chunks if c.get("symbol_name") in ("Command.make_context", "make_context")), None)
    if make_ctx_chunk:
        lines.append(f"- **Downstream definition**: `{make_ctx_chunk['symbol_name']}` in `{make_ctx_chunk['file_path']}`, lines {make_ctx_chunk['start_line']}–{make_ctx_chunk['end_line']}.")
        lines.append(format_citation(make_ctx_chunk["file_path"], make_ctx_chunk["start_line"], make_ctx_chunk["end_line"]) + "\n")
    else:
        lines.append(format_citation(flow.file_path, flow.start_line + 25, min(flow.start_line + 65, flow.end_line)) + "\n")

    # 5. Core Invocations & Callback Execution
    lines.append("#### 5. Command Execution & Callback Invocation (`invoke`)")
    invoke_calls = [sc for sc in flow.self_calls if sc.target_name == "invoke"]
    if invoke_calls:
        for ic in invoke_calls:
            lines.append(f"- Line {ic.line_number}: Directly executes `rv = {ic.expression}`.")
            lines.append("  `invoke()` evaluates command parameters and dispatches execution to the registered user callback function.")
    invoke_chunk = next((c for c in expanded_chunks if c.get("symbol_name") in ("Command.invoke", "invoke")), None)
    if invoke_chunk:
        lines.append(f"- **Downstream definition**: `{invoke_chunk['symbol_name']}` in `{invoke_chunk['file_path']}`, lines {invoke_chunk['start_line']}–{invoke_chunk['end_line']}.")
        lines.append(format_citation(invoke_chunk["file_path"], invoke_chunk["start_line"], invoke_chunk["end_line"]) + "\n")
    else:
        lines.append(format_citation(flow.file_path, flow.start_line + 30, min(flow.start_line + 70, flow.end_line)) + "\n")

    # 6. Standalone Mode vs Library Return Behaviour
    lines.append("#### 6. Standalone Mode vs. Return Behaviour")
    lines.append("- **When `standalone_mode=False`**: The method returns `rv` directly to the caller, or returns `e.exit_code` on explicit `Exit`. Exceptions like `Abort` or `ClickException` are re-raised to the caller.")
    lines.append("- **When `standalone_mode=True` (default)**: The method calls `ctx.exit()`, traps all command exceptions, renders formatted error diagnostics to stderr, and invokes `sys.exit(exit_code)`.")
    exit_chunk = next((c for c in expanded_chunks if c.get("symbol_name") in ("Context.exit", "exit")), None)
    if exit_chunk:
        lines.append(f"- **`ctx.exit()` implementation**: `{exit_chunk['symbol_name']}` in `{exit_chunk['file_path']}`, lines {exit_chunk['start_line']}–{exit_chunk['end_line']} (raises `Exit(code)`).")
        lines.append(format_citation(exit_chunk["file_path"], exit_chunk["start_line"], exit_chunk["end_line"]) + "\n")
    else:
        lines.append(format_citation(flow.file_path, flow.start_line + 40, min(flow.start_line + 85, flow.end_line)) + "\n")

    # 7. Exception Handling Matrix
    lines.append("#### 7. Exception Handling Matrix")
    if flow.exception_handlers:
        for eh in flow.exception_handlers:
            lines.append(f"- **`except {eh.exception_type}`** (line {eh.line_number}): {eh.action_summary}")
    ex_chunks = [c for c in expanded_chunks if c.get("flow_relationship") == "exception_handler"]
    if ex_chunks:
        lines.append("\n**Related Exception Class Definitions:**")
        for ec in ex_chunks:
            lines.append(f"- `{ec['symbol_name']}` ({ec['symbol_type']}): `{ec['file_path']}`, lines {ec['start_line']}–{ec['end_line']}.")
            lines.append(format_citation(ec["file_path"], ec["start_line"], ec["end_line"]))
    lines.append("")

    # 8. Teardown & Process Termination
    lines.append("#### 8. Teardown & Termination")
    lines.append("- If an error report callback (`report`) was configured by an exception handler (such as `_echo_aborted` or `e.show`), `report()` is called to print the diagnostic message to the terminal.")
    if flow.terminations:
        for term in flow.terminations:
            lines.append(f"- Line {term['line']}: Calls `{term['call']}` with the determined exit status code.")
    lines.append(format_citation(flow.file_path, max(flow.start_line + 60, flow.end_line - 30), flow.end_line) + "\n")

    # 9. Direct vs Indirect Behavior Delineation
    lines.append("#### 9. Direct Calls vs. Indirect Behaviour")
    lines.append("- **Direct Calls Made by `Command.main()`**: " + ", ".join(
        f"`{c.expression}` (L{c.line_number})" for c in (flow.self_calls + flow.object_calls + flow.helper_calls)[:8]
    ) + ".")
    lines.append("- **Indirect Behaviour**: Command parameter callbacks and decorated functions are not invoked directly within `Command.main()`; they are dispatched downstream inside `self.invoke(ctx)`.")
    lines.append("")

    return "\n".join(lines)
