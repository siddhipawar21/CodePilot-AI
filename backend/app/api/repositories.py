from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agents.analysis_agent import analysis_agent
from app.core.database import get_db
from app.ingestion.github_client import GitHubAPIError
from app.models.file import RepositoryFile
from app.models.repository import IndexingJob
from app.services.indexing_service import indexing_service
from app.services.repository_service import repository_service

router = APIRouter(prefix="/repositories", tags=["Repositories"])


class AnalyzeRepoRequest(BaseModel):
    url: str = Field(..., description="Public GitHub repository URL, e.g. https://github.com/owner/repo")
    max_files: int = Field(default=100, ge=5, le=350)


@router.get("/overview")
def get_overview(db: Session = Depends(get_db)):
    return repository_service.get_dashboard_overview(db)


@router.get("")
def list_repositories(db: Session = Depends(get_db)):
    return {"repositories": repository_service.list_repositories(db)}


@router.post("/analyze")
async def analyze_repository(payload: AnalyzeRepoRequest, db: Session = Depends(get_db)):
    try:
        result = await indexing_service.ingest_and_index_repository(
            db=db,
            url=payload.url,
            max_files=payload.max_files,
        )
        repo = result["repository"]
        job = result["job"]
        return {
            "repository": repository_service.serialize_repository(repo, include_tree=True),
            "job": {
                "id": job.id,
                "status": job.status,
                "stage": job.stage,
                "progress_percent": job.progress_percent,
                "total_files": job.total_files,
                "processed_files": job.processed_files,
                "total_chunks": job.total_chunks,
                "logs": job.logs or [],
            },
        }
    except GitHubAPIError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/{repo_id}")
def get_repository_details(repo_id: int, db: Session = Depends(get_db)):
    repo = repository_service.get_repository(db, repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail=f"Repository #{repo_id} not found.")
    return repository_service.serialize_repository(repo, include_tree=True)


@router.get("/{repo_id}/files")
def list_repository_files(
    repo_id: int,
    role: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    repo = repository_service.get_repository(db, repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail=f"Repository #{repo_id} not found.")

    query = db.query(RepositoryFile).filter(RepositoryFile.repository_id == repo_id)
    if role:
        query = query.filter(RepositoryFile.module_role == role)
    files = query.order_by(RepositoryFile.is_important.desc(), RepositoryFile.file_path.asc()).all()

    return {
        "repository_id": repo_id,
        "files": [
            {
                "id": f.id,
                "file_path": f.file_path,
                "language": f.language,
                "size_bytes": f.size_bytes,
                "line_count": f.line_count,
                "is_important": f.is_important,
                "module_role": f.module_role,
                "symbols": f.symbols or [],
                "imports": f.imports or [],
            }
            for f in files
        ],
    }


@router.get("/{repo_id}/file-content")
def get_file_content(
    repo_id: int,
    file_path: str = Query(..., description="Relative file path inside the repository"),
    start_line: Optional[int] = Query(default=None),
    end_line: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
):
    rf = (
        db.query(RepositoryFile)
        .filter(
            RepositoryFile.repository_id == repo_id,
            RepositoryFile.file_path == file_path,
        )
        .first()
    )
    if not rf:
        raise HTTPException(status_code=404, detail=f"File '{file_path}' not found in repository #{repo_id}.")

    lines = rf.content.splitlines()
    s_line = max(1, start_line or 1)
    e_line = min(len(lines), end_line or len(lines))
    return {
        "file_path": rf.file_path,
        "language": rf.language,
        "line_count": rf.line_count,
        "module_role": rf.module_role,
        "start_line": s_line,
        "end_line": e_line,
        "content": "\n".join(lines[s_line - 1 : e_line]),
        "full_content": rf.content,
        "symbols": rf.symbols or [],
        "imports": rf.imports or [],
    }


@router.get("/{repo_id}/jobs")
def get_indexing_jobs(repo_id: int, db: Session = Depends(get_db)):
    jobs = (
        db.query(IndexingJob)
        .filter(IndexingJob.repository_id == repo_id)
        .order_by(IndexingJob.started_at.desc())
        .limit(5)
        .all()
    )
    return {
        "jobs": [
            {
                "id": j.id,
                "status": j.status,
                "stage": j.stage,
                "progress_percent": j.progress_percent,
                "total_files": j.total_files,
                "processed_files": j.processed_files,
                "total_chunks": j.total_chunks,
                "commit_sha": j.commit_sha,
                "logs": j.logs or [],
                "error_detail": j.error_detail,
                "started_at": j.started_at.isoformat() if j.started_at else None,
                "completed_at": j.completed_at.isoformat() if j.completed_at else None,
            }
            for j in jobs
        ]
    }


@router.get("/{repo_id}/quality")
def get_repository_quality_analysis(repo_id: int, db: Session = Depends(get_db)):
    repo = repository_service.get_repository(db, repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail=f"Repository #{repo_id} not found.")
    return analysis_agent.analyze_repository_quality(db, repo)
