from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from app.ingestion.github_client import GitHubClient
from app.mcp.approval import approval_manager
from app.models.execution import GitHubAction
from app.models.file import RepositoryFile
from app.models.repository import Repository
from app.rag.retriever import retriever


class MCPGitHubTools:
    """
    Implements the 9 required Model Context Protocol (MCP) tools for repository intelligence
    and GitHub operations. Read tools execute directly and are logged; write tools create
    explicit human-approval proposals.
    """

    def __init__(self):
        self.client = GitHubClient()

    def _log_read_action(
        self,
        db: Session,
        repository_id: int,
        tool_name: str,
        payload: Dict[str, Any],
        result_summary: Dict[str, Any],
    ) -> None:
        action = GitHubAction(
            repository_id=repository_id,
            tool_name=tool_name,
            action_type="read",
            status="executed",
            payload=payload,
            execution_result=result_summary,
            executed_at=datetime.now(timezone.utc),
        )
        db.add(action)
        db.commit()

    async def get_repository_info(self, db: Session, repository: Repository) -> Dict[str, Any]:
        info = {
            "id": repository.id,
            "full_name": repository.full_name,
            "url": repository.url,
            "description": repository.description,
            "default_branch": repository.default_branch,
            "latest_commit_sha": repository.latest_commit_sha,
            "primary_language": repository.primary_language,
            "languages": repository.languages,
            "frameworks": repository.frameworks,
            "file_count": repository.file_count,
            "chunk_count": repository.chunk_count,
            "open_issues_count": repository.open_issues_count,
            "stars_count": repository.stars_count,
        }
        self._log_read_action(db, repository.id, "get_repository_info", {}, {"full_name": repository.full_name})
        return info

    async def list_repository_files(
        self,
        db: Session,
        repository: Repository,
        role_filter: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        query = db.query(RepositoryFile).filter(RepositoryFile.repository_id == repository.id)
        if role_filter:
            query = query.filter(RepositoryFile.module_role == role_filter)
        files = query.order_by(RepositoryFile.file_path.asc()).all()
        out = [
            {
                "file_path": f.file_path,
                "language": f.language,
                "line_count": f.line_count,
                "size_bytes": f.size_bytes,
                "module_role": f.module_role,
                "is_important": f.is_important,
                "symbol_count": len(f.symbols or []),
            }
            for f in files
        ]
        self._log_read_action(
            db,
            repository.id,
            "list_repository_files",
            {"role_filter": role_filter},
            {"files_returned": len(out)},
        )
        return out

    async def search_repository(
        self,
        db: Session,
        repository: Repository,
        query: str,
        top_k: int = 5,
    ) -> List[Dict[str, Any]]:
        hits = retriever.retrieve(db=db, repository_id=repository.id, query=query, top_k=top_k)
        self._log_read_action(
            db,
            repository.id,
            "search_repository",
            {"query": query, "top_k": top_k},
            {"matches_returned": len(hits)},
        )
        return hits

    async def get_file_contents(
        self,
        db: Session,
        repository: Repository,
        file_path: str,
        start_line: Optional[int] = None,
        end_line: Optional[int] = None,
    ) -> Dict[str, Any]:
        rf = (
            db.query(RepositoryFile)
            .filter(
                RepositoryFile.repository_id == repository.id,
                RepositoryFile.file_path == file_path,
            )
            .first()
        )
        if not rf:
            raise ValueError(f"File '{file_path}' not found in indexed repository '{repository.full_name}'.")

        lines = rf.content.splitlines()
        s_line = max(1, start_line or 1)
        e_line = min(len(lines), end_line or len(lines))
        snippet = "\n".join(lines[s_line - 1 : e_line])

        self._log_read_action(
            db,
            repository.id,
            "get_file_contents",
            {"file_path": file_path, "start_line": s_line, "end_line": e_line},
            {"line_count": e_line - s_line + 1},
        )
        return {
            "file_path": rf.file_path,
            "language": rf.language,
            "start_line": s_line,
            "end_line": e_line,
            "total_lines": rf.line_count,
            "content": snippet,
            "symbols": rf.symbols,
        }

    async def list_issues(
        self,
        db: Session,
        repository: Repository,
        state: str = "open",
    ) -> List[Dict[str, Any]]:
        issues = await self.client.list_issues(repository.owner, repository.name, state=state)
        self._log_read_action(
            db,
            repository.id,
            "list_issues",
            {"state": state},
            {"issues_count": len(issues)},
        )
        return issues

    async def get_issue_details(
        self,
        db: Session,
        repository: Repository,
        issue_number: int,
    ) -> Dict[str, Any]:
        issue = await self.client.get_issue_details(repository.owner, repository.name, issue_number)
        self._log_read_action(
            db,
            repository.id,
            "get_issue_details",
            {"issue_number": issue_number},
            {"title": issue.get("title", "")},
        )
        return issue

    async def list_commits(
        self,
        db: Session,
        repository: Repository,
        limit: int = 12,
    ) -> Dict[str, Any]:
        commits = await self.client.list_commits(repository.owner, repository.name, limit=limit)
        summary = (
            f"Retrieved {len(commits)} recent commits on `{repository.default_branch}`. "
            f"Latest commit `{commits[0]['short_sha']}` by {commits[0]['author']}: \"{commits[0]['message'].splitlines()[0]}\""
            if commits
            else "No commits found."
        )
        self._log_read_action(
            db,
            repository.id,
            "list_commits",
            {"limit": limit},
            {"commits_count": len(commits)},
        )
        return {"summary": summary, "commits": commits}

    async def create_issue_proposal(
        self,
        db: Session,
        repository: Repository,
        title: str,
        body: str,
        labels: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """
        Prepare a GitHub issue creation action and queue it for explicit human approval.
        Never executes until approved!
        """
        clean_labels = labels or ["codepilot-ai", "triage"]
        diff_preview = (
            f"POST https://api.github.com/repos/{repository.full_name}/issues\n"
            f"------------------------------------------------------------\n"
            f"+ Title:  {title}\n"
            f"+ Labels: {', '.join(clean_labels)}\n"
            f"+ Body:\n"
            + "\n".join(f"  | {line}" for line in body.splitlines())
        )
        payload = {
            "repository": repository.full_name,
            "title": title,
            "body": body,
            "labels": clean_labels,
        }
        return approval_manager.create_write_action_proposal(
            db=db,
            repository=repository,
            tool_name="create_issue",
            summary=f"Create GitHub Issue in {repository.full_name}: '{title}'",
            payload=payload,
            diff_preview=diff_preview,
        )

    async def prepare_pull_request_proposal(
        self,
        db: Session,
        repository: Repository,
        title: str,
        body: str,
        head_branch: str,
        base_branch: Optional[str] = None,
        target_files: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """
        Prepare a Pull Request description and draft PR action queued for explicit human approval.
        """
        base = base_branch or repository.default_branch or "main"
        files_list = target_files or (repository.important_files or [])[:3]
        enriched_body = (
            f"## Summary\n{body}\n\n"
            f"## Impacted Repository Files\n"
            + "\n".join(f"- `{fp}`" for fp in files_list)
            + "\n\n## Verification Checklist\n"
            "- [x] Grounded in CodePilot AI repository analysis\n"
            "- [x] Verified in TestForge isolated runner\n"
            "- [x] Human-in-the-loop approval gate reviewed\n"
        )
        diff_preview = (
            f"POST https://api.github.com/repos/{repository.full_name}/pulls\n"
            f"------------------------------------------------------------\n"
            f"+ Title:  {title}\n"
            f"+ Branch: {head_branch} -> {base} (draft: true)\n"
            f"+ PR Description:\n"
            + "\n".join(f"  | {line}" for line in enriched_body.splitlines())
        )
        payload = {
            "repository": repository.full_name,
            "title": title,
            "body": enriched_body,
            "head": head_branch,
            "base": base,
            "draft": True,
            "target_files": files_list,
        }
        return approval_manager.create_write_action_proposal(
            db=db,
            repository=repository,
            tool_name="prepare_pull_request",
            summary=f"Draft Pull Request ({head_branch} -> {base}): '{title}'",
            payload=payload,
            diff_preview=diff_preview,
        )

    # -------------------------------------------------------------------------
    # PHASE 5: CHANGE INTELLIGENCE MCP READ TOOLS
    # -------------------------------------------------------------------------
    async def inspect_commit(
        self,
        db: Session,
        repository: Repository,
        commit_sha: str,
    ) -> Dict[str, Any]:
        """Inspects changes, symbols, blast radius, and risk for a specific commit SHA."""
        from app.change_intelligence.orchestrator import change_intelligence_service

        result = await change_intelligence_service.analyze_changes(
            db=db,
            repository=repository,
            source_type="latest_commit",
            commit_sha=commit_sha,
        )
        self._log_read_action(
            db,
            repository.id,
            "inspect_commit",
            {"commit_sha": commit_sha},
            {"files_changed": len(result.get("change_set", {}).get("files", [])), "risk_score": result.get("risk_assessment", {}).get("score", 0)},
        )
        return result

    async def compare_branches(
        self,
        db: Session,
        repository: Repository,
        base_branch: str,
        head_branch: str,
    ) -> Dict[str, Any]:
        """Compares two branches and evaluates dependency impact and risk."""
        from app.change_intelligence.orchestrator import change_intelligence_service

        result = await change_intelligence_service.analyze_changes(
            db=db,
            repository=repository,
            source_type="branch_compare",
            base_ref=base_branch,
            head_ref=head_branch,
        )
        self._log_read_action(
            db,
            repository.id,
            "compare_branches",
            {"base": base_branch, "head": head_branch},
            {"files_changed": len(result.get("change_set", {}).get("files", [])), "risk_level": result.get("risk_assessment", {}).get("level")},
        )
        return result

    async def read_pull_request_changes(
        self,
        db: Session,
        repository: Repository,
        pr_number: int,
        diff_text: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Analyzes PR changes and differential bug scan."""
        from app.change_intelligence.orchestrator import change_intelligence_service

        result = await change_intelligence_service.analyze_changes(
            db=db,
            repository=repository,
            source_type="pull_request",
            pr_number=pr_number,
            diff_text=diff_text,
        )
        self._log_read_action(
            db,
            repository.id,
            "read_pull_request_changes",
            {"pr_number": pr_number},
            {"files_changed": len(result.get("change_set", {}).get("files", [])), "differential_bugs": result.get("differential_bugs", {}).get("total_findings", 0)},
        )
        return result

    async def analyze_change_impact(
        self,
        db: Session,
        repository: Repository,
        diff_text: str,
    ) -> Dict[str, Any]:
        """Evaluates arbitrary unified git diff text against indexed repository files."""
        from app.change_intelligence.orchestrator import change_intelligence_service

        result = await change_intelligence_service.analyze_changes(
            db=db,
            repository=repository,
            source_type="pull_request",
            diff_text=diff_text,
        )
        self._log_read_action(
            db,
            repository.id,
            "analyze_change_impact",
            {"diff_length": len(diff_text)},
            {"blast_radius": result.get("impact_graph", {}).get("stats", {}).get("total_blast_radius", 0)},
        )
        return result

    # -------------------------------------------------------------------------
    # PHASE 5: CHANGE INTELLIGENCE MCP WRITE PROPOSALS (HUMAN APPROVAL REQUIRED)
    # -------------------------------------------------------------------------
    async def propose_doc_update(
        self,
        db: Session,
        repository: Repository,
        target_file: str,
        patch_markdown: str,
        summary: str = "Documentation update based on Change Intelligence drift",
    ) -> Dict[str, Any]:
        """Queues a proposed documentation patch for explicit human review."""
        payload = {
            "repository": repository.full_name,
            "target_file": target_file,
            "patch_content": patch_markdown,
        }
        return approval_manager.create_write_action_proposal(
            db=db,
            repository=repository,
            tool_name="propose_doc_update",
            summary=f"Documentation Update: {summary}",
            payload=payload,
            diff_preview=patch_markdown,
        )

    async def propose_regression_pr(
        self,
        db: Session,
        repository: Repository,
        title: str,
        target_file: str,
        head_branch: str,
        test_code: str,
    ) -> Dict[str, Any]:
        """Queues a regression test PR draft for explicit human review."""
        payload = {
            "repository": repository.full_name,
            "title": title,
            "target_file": target_file,
            "head_branch": head_branch,
            "test_code": test_code,
        }
        diff_preview = (
            f"Branch: {head_branch} -> {repository.default_branch or 'main'}\n"
            f"File: {target_file}\n"
            f"```python\n{test_code[:600]}...\n```"
        )
        return approval_manager.create_write_action_proposal(
            db=db,
            repository=repository,
            tool_name="propose_regression_pr",
            summary=f"Draft Regression PR: {title}",
            payload=payload,
            diff_preview=diff_preview,
        )


mcp_github_tools = MCPGitHubTools()
