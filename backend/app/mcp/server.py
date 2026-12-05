from typing import Any, Dict, List
from sqlalchemy.orm import Session

from app.mcp.github_tools import mcp_github_tools
from app.models.repository import Repository


MCP_TOOL_MANIFEST: List[Dict[str, Any]] = [
    {
        "name": "get_repository_info",
        "action_type": "read",
        "requires_approval": False,
        "description": "Retrieve indexed repository metadata, languages, frameworks, branch, and commit SHA.",
        "parameters": ["repository_id"],
    },
    {
        "name": "list_repository_files",
        "action_type": "read",
        "requires_approval": False,
        "description": "List indexed files in the repository with module roles, line counts, and symbol counts.",
        "parameters": ["repository_id", "role_filter?"],
    },
    {
        "name": "search_repository",
        "action_type": "read",
        "requires_approval": False,
        "description": "Perform hybrid semantic + symbol search across repository code chunks.",
        "parameters": ["repository_id", "query", "top_k?"],
    },
    {
        "name": "get_file_contents",
        "action_type": "read",
        "requires_approval": False,
        "description": "Read verified source file contents and extracted AST symbols for a line range.",
        "parameters": ["repository_id", "file_path", "start_line?", "end_line?"],
    },
    {
        "name": "list_issues",
        "action_type": "read",
        "requires_approval": False,
        "description": "List open or closed GitHub issues for the repository.",
        "parameters": ["repository_id", "state?"],
    },
    {
        "name": "get_issue_details",
        "action_type": "read",
        "requires_approval": False,
        "description": "Fetch full details and metadata for a specific GitHub issue number.",
        "parameters": ["repository_id", "issue_number"],
    },
    {
        "name": "list_commits",
        "action_type": "read",
        "requires_approval": False,
        "description": "Read and summarize recent commit history from the repository.",
        "parameters": ["repository_id", "limit?"],
    },
    {
        "name": "create_issue",
        "action_type": "write",
        "requires_approval": True,
        "description": "Prepare a new GitHub issue proposal. Requires explicit human approval before execution.",
        "parameters": ["repository_id", "title", "body", "labels?"],
    },
    {
        "name": "prepare_pull_request",
        "action_type": "write",
        "requires_approval": True,
        "description": "Prepare a structured Pull Request description and draft PR proposal. Requires explicit human approval.",
        "parameters": ["repository_id", "title", "body", "head_branch", "base_branch?"],
    },
    {
        "name": "inspect_commit",
        "action_type": "read",
        "requires_approval": False,
        "description": "Inspects commit changes, AST symbol mutations, blast radius, and 100-point risk score for a specific commit SHA.",
        "parameters": ["repository_id", "commit_sha"],
    },
    {
        "name": "compare_branches",
        "action_type": "read",
        "requires_approval": False,
        "description": "Compares two branches (base..head) and calculates dependency impact, differential bugs, and risk assessment.",
        "parameters": ["repository_id", "base_branch", "head_branch"],
    },
    {
        "name": "read_pull_request_changes",
        "action_type": "read",
        "requires_approval": False,
        "description": "Analyzes Pull Request changes, AST symbol modifications, and differential bugs.",
        "parameters": ["repository_id", "pr_number", "diff_text?"],
    },
    {
        "name": "analyze_change_impact",
        "action_type": "read",
        "requires_approval": False,
        "description": "Evaluates arbitrary unified git diff text against indexed repository files and maps downstream impact graph.",
        "parameters": ["repository_id", "diff_text"],
    },
    {
        "name": "propose_doc_update",
        "action_type": "write",
        "requires_approval": True,
        "description": "Queue a proposed documentation update based on detected drift for explicit human approval.",
        "parameters": ["repository_id", "target_file", "patch_markdown", "summary?"],
    },
    {
        "name": "propose_regression_pr",
        "action_type": "write",
        "requires_approval": True,
        "description": "Queue a draft regression test PR proposal for explicit human approval.",
        "parameters": ["repository_id", "title", "target_file", "head_branch", "test_code"],
    },
]


class MCPServer:
    """Model Context Protocol Server dispatcher for CodePilot AI."""

    def list_tools(self) -> List[Dict[str, Any]]:
        return MCP_TOOL_MANIFEST

    async def invoke_tool(
        self,
        db: Session,
        repository: Repository,
        tool_name: str,
        arguments: Dict[str, Any],
    ) -> Dict[str, Any]:
        if tool_name == "get_repository_info":
            data = await mcp_github_tools.get_repository_info(db, repository)
            return {"tool": tool_name, "mode": "read", "result": data}

        if tool_name == "list_repository_files":
            data = await mcp_github_tools.list_repository_files(
                db, repository, role_filter=arguments.get("role_filter")
            )
            return {"tool": tool_name, "mode": "read", "result": data}

        if tool_name == "search_repository":
            data = await mcp_github_tools.search_repository(
                db,
                repository,
                query=arguments.get("query", "architecture"),
                top_k=int(arguments.get("top_k", 5)),
            )
            return {"tool": tool_name, "mode": "read", "result": data}

        if tool_name == "get_file_contents":
            file_path = arguments.get("file_path") or (repository.important_files or [""])[0]
            data = await mcp_github_tools.get_file_contents(
                db,
                repository,
                file_path=file_path,
                start_line=arguments.get("start_line"),
                end_line=arguments.get("end_line"),
            )
            return {"tool": tool_name, "mode": "read", "result": data}

        if tool_name == "list_issues":
            data = await mcp_github_tools.list_issues(
                db, repository, state=arguments.get("state", "open")
            )
            return {"tool": tool_name, "mode": "read", "result": data}

        if tool_name == "get_issue_details":
            issue_num = int(arguments.get("issue_number", 101))
            data = await mcp_github_tools.get_issue_details(db, repository, issue_num)
            return {"tool": tool_name, "mode": "read", "result": data}

        if tool_name == "list_commits":
            data = await mcp_github_tools.list_commits(
                db, repository, limit=int(arguments.get("limit", 10))
            )
            return {"tool": tool_name, "mode": "read", "result": data}

        if tool_name == "create_issue":
            proposal = await mcp_github_tools.create_issue_proposal(
                db,
                repository,
                title=arguments.get("title", "Architecture improvement proposal"),
                body=arguments.get("body", "Generated by CodePilot AI with verified repository citations."),
                labels=arguments.get("labels"),
            )
            return {"tool": tool_name, "mode": "write_pending_approval", "approval_request": proposal}

        if tool_name == "prepare_pull_request":
            proposal = await mcp_github_tools.prepare_pull_request_proposal(
                db,
                repository,
                title=arguments.get("title", "feat: improve module test coverage and documentation"),
                body=arguments.get("body", "Automated PR description prepared by CodePilot AI."),
                head_branch=arguments.get("head_branch", "feat/codepilot-improvement"),
                base_branch=arguments.get("base_branch"),
                target_files=arguments.get("target_files"),
            )
            return {"tool": tool_name, "mode": "write_pending_approval", "approval_request": proposal}

        # ---------------------------------------------------------------------
        # PHASE 5: CHANGE INTELLIGENCE TOOLS
        # ---------------------------------------------------------------------
        if tool_name == "inspect_commit":
            data = await mcp_github_tools.inspect_commit(
                db, repository, commit_sha=arguments.get("commit_sha", "HEAD")
            )
            return {"tool": tool_name, "mode": "read", "result": data}

        if tool_name == "compare_branches":
            data = await mcp_github_tools.compare_branches(
                db,
                repository,
                base_branch=arguments.get("base_branch", "main"),
                head_branch=arguments.get("head_branch", "HEAD"),
            )
            return {"tool": tool_name, "mode": "read", "result": data}

        if tool_name == "read_pull_request_changes":
            data = await mcp_github_tools.read_pull_request_changes(
                db,
                repository,
                pr_number=int(arguments.get("pr_number", 1)),
                diff_text=arguments.get("diff_text"),
            )
            return {"tool": tool_name, "mode": "read", "result": data}

        if tool_name == "analyze_change_impact":
            data = await mcp_github_tools.analyze_change_impact(
                db, repository, diff_text=arguments.get("diff_text", "")
            )
            return {"tool": tool_name, "mode": "read", "result": data}

        if tool_name == "propose_doc_update":
            proposal = await mcp_github_tools.propose_doc_update(
                db,
                repository,
                target_file=arguments.get("target_file", "README.md"),
                patch_markdown=arguments.get("patch_markdown", "# Updated Docs"),
                summary=arguments.get("summary", "Doc update proposal"),
            )
            return {"tool": tool_name, "mode": "write_pending_approval", "approval_request": proposal}

        if tool_name == "propose_regression_pr":
            proposal = await mcp_github_tools.propose_regression_pr(
                db,
                repository,
                title=arguments.get("title", "test: add regression tests"),
                target_file=arguments.get("target_file", "tests/test_regression.py"),
                head_branch=arguments.get("head_branch", "test/regression-suite"),
                test_code=arguments.get("test_code", "# Regression test code"),
            )
            return {"tool": tool_name, "mode": "write_pending_approval", "approval_request": proposal}

        raise ValueError(f"Unknown MCP tool: {tool_name}")


mcp_server = MCPServer()
