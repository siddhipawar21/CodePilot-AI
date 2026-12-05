from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from app.models.chunk import CodeChunk
from app.models.execution import ApprovalRequest, GitHubAction, TestExecution
from app.models.file import RepositoryFile
from app.models.repository import IndexingJob, Repository, RepositorySyncEvent


class RepositoryService:
    """Provides repository queries, file inspection, and dashboard telemetry."""

    def list_repositories(self, db: Session) -> List[Dict[str, Any]]:
        repos = db.query(Repository).order_by(Repository.updated_at.desc()).all()
        return [self.serialize_repository(r) for r in repos]

    def get_repository(self, db: Session, repo_id: int) -> Optional[Repository]:
        return db.query(Repository).filter(Repository.id == repo_id).first()

    def serialize_repository(self, repo: Repository, include_tree: bool = False) -> Dict[str, Any]:
        data = {
            "id": repo.id,
            "name": repo.name,
            "owner": repo.owner,
            "full_name": repo.full_name,
            "url": repo.url,
            "description": repo.description,
            "default_branch": repo.default_branch,
            "latest_commit_sha": repo.latest_commit_sha,
            "primary_language": repo.primary_language,
            "languages": repo.languages or {},
            "frameworks": repo.frameworks or [],
            "branches": repo.branches or [],
            "size_kb": repo.size_kb,
            "file_count": repo.file_count,
            "chunk_count": repo.chunk_count,
            "open_issues_count": repo.open_issues_count,
            "stars_count": repo.stars_count,
            "important_files": repo.important_files or [],
            "status": repo.status,
            "error_message": repo.error_message,
            "last_indexed_at": repo.last_indexed_at.isoformat() if repo.last_indexed_at else None,
            "last_synced_at": repo.last_synced_at.isoformat() if repo.last_synced_at else None,
        }
        if include_tree:
            data["folder_tree"] = repo.folder_tree or []
        return data

    def get_dashboard_overview(self, db: Session) -> Dict[str, Any]:
        repos = db.query(Repository).order_by(Repository.updated_at.desc()).all()
        total_files = sum(r.file_count for r in repos)
        total_chunks = sum(r.chunk_count for r in repos)
        total_issues = sum(r.open_issues_count for r in repos)

        all_languages = set()
        for r in repos:
            for lang in (r.languages or {}).keys():
                all_languages.add(lang)

        recent_jobs = (
            db.query(IndexingJob)
            .order_by(IndexingJob.started_at.desc())
            .limit(6)
            .all()
        )
        recent_tests = (
            db.query(TestExecution)
            .order_by(TestExecution.created_at.desc())
            .limit(6)
            .all()
        )
        recent_syncs = (
            db.query(RepositorySyncEvent)
            .order_by(RepositorySyncEvent.created_at.desc())
            .limit(5)
            .all()
        )
        pending_approvals = (
            db.query(ApprovalRequest)
            .filter(ApprovalRequest.status == "pending")
            .count()
        )

        passed_suites = sum(1 for t in recent_tests if t.execution_status == "passed")
        total_test_cases = sum(t.total_tests for t in recent_tests)
        passed_test_cases = sum(t.passed_tests for t in recent_tests)

        return {
            "connected_repositories": len(repos),
            "indexed_files": total_files,
            "indexed_chunks": total_chunks,
            "supported_languages": sorted(all_languages) if all_languages else [
                "Python", "TypeScript", "JavaScript", "Java", "C", "C++", "Go", "Markdown", "JSON", "YAML"
            ],
            "all_supported_languages": [
                "Python", "TypeScript", "JavaScript", "Java", "C", "C++", "Go", "Markdown", "JSON", "YAML"
            ],
            "open_issues": total_issues,
            "pending_approvals": pending_approvals,
            "test_execution_summary": {
                "recent_runs": len(recent_tests),
                "passed_suites": passed_suites,
                "total_test_cases": total_test_cases,
                "passed_test_cases": passed_test_cases,
                "latest_status": recent_tests[0].execution_status if recent_tests else "ready",
            },
            "sync_status": {
                "synced_repositories": sum(1 for r in repos if r.status == "ready"),
                "latest_sync_at": recent_syncs[0].created_at.isoformat() if recent_syncs else None,
                "latest_commit_sha": repos[0].latest_commit_sha[:7] if repos and repos[0].latest_commit_sha else "N/A",
            },
            "repositories": [self.serialize_repository(r) for r in repos],
            "recent_analyses": [
                {
                    "job_id": j.id,
                    "repository_id": j.repository_id,
                    "status": j.status,
                    "stage": j.stage,
                    "progress_percent": j.progress_percent,
                    "total_files": j.total_files,
                    "total_chunks": j.total_chunks,
                    "commit_sha": (j.commit_sha or "")[:7],
                    "started_at": j.started_at.isoformat() if j.started_at else None,
                }
                for j in recent_jobs
            ],
        }


repository_service = RepositoryService()
