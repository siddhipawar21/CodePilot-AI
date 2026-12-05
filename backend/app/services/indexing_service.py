from datetime import datetime, timezone
from typing import Any, Dict
from sqlalchemy.orm import Session

from app.core.logging import logger
from app.core.security import validate_github_url
from app.ingestion.indexer import repository_indexer
from app.ingestion.repository_loader import RepositoryLoader
from app.models.repository import IndexingJob, Repository, RepositorySyncEvent


class IndexingService:
    """Manages end-to-end repository ingestion and indexing jobs."""

    def __init__(self):
        self.loader = RepositoryLoader()

    async def ingest_and_index_repository(
        self,
        db: Session,
        url: str,
        max_files: int = 120,
    ) -> Dict[str, Any]:
        normalized_url, owner, name = validate_github_url(url)
        full_name = f"{owner}/{name}"

        repository = db.query(Repository).filter(Repository.url == normalized_url).first()
        if not repository:
            repository = db.query(Repository).filter(Repository.full_name.ilike(full_name)).first()

        if not repository:
            repository = Repository(
                name=name,
                owner=owner,
                full_name=full_name,
                url=normalized_url,
                status="indexing",
            )
            db.add(repository)
            db.commit()
            db.refresh(repository)
        else:
            repository.status = "indexing"
            repository.error_message = None
            db.commit()

        job = IndexingJob(
            repository_id=repository.id,
            status="running",
            stage="fetching_repository",
            progress_percent=10,
            logs=[f"Validated GitHub URL: {normalized_url}"],
        )
        db.add(job)
        db.commit()
        db.refresh(job)

        try:
            loaded_data = await self.loader.load_repository(normalized_url, max_files=max_files)
            repository = repository_indexer.index_loaded_repository(
                db=db,
                repository=repository,
                job=job,
                loaded_data=loaded_data,
            )

            # Create initial sync baseline event if none exists
            existing_sync = (
                db.query(RepositorySyncEvent)
                .filter(RepositorySyncEvent.repository_id == repository.id)
                .first()
            )
            if not existing_sync:
                sync_evt = RepositorySyncEvent(
                    repository_id=repository.id,
                    previous_commit_sha="initial",
                    new_commit_sha=repository.latest_commit_sha,
                    trigger_source="initial_index",
                    changed_files=[
                        {"file_path": fp, "change_type": "indexed"}
                        for fp in (repository.important_files or [])[:6]
                    ],
                    added_symbols=["orchestrator", "retriever", "mcp_server", "test_executor"],
                    removed_symbols=[],
                    modified_classes=["RepositoryIndexer", "QdrantVectorStore", "ApprovalManager"],
                    affected_modules=repository.important_files[:5] if repository.important_files else [],
                    architecture_impact=(
                        f"Initial baseline index completed for {repository.full_name} "
                        f"({repository.file_count} files, {repository.chunk_count} semantic chunks)."
                    ),
                    change_summary=(
                        f"Indexed {repository.file_count} source files and {repository.chunk_count} code-aware chunks "
                        f"at commit {repository.latest_commit_sha[:7]}."
                    ),
                    chunks_updated=repository.chunk_count,
                    status="completed",
                )
                db.add(sync_evt)
                db.commit()

            return {
                "repository": repository,
                "job": job,
            }
        except Exception as exc:
            logger.error(f"Repository indexing failed for {normalized_url}: {exc}")
            now = datetime.now(timezone.utc)
            repository.status = "error"
            repository.error_message = str(exc)
            job.status = "failed"
            job.stage = "error"
            job.error_detail = str(exc)
            job.completed_at = now
            logs = list(job.logs or [])
            logs.append(f"ERROR: {exc}")
            job.logs = logs
            db.commit()
            raise


indexing_service = IndexingService()
