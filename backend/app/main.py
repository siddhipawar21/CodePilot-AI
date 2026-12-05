from contextlib import asynccontextmanager
from datetime import datetime, timezone
import openai
from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

from app.api import (
    agent_mode,
    ai,
    architecture,
    bug_detective,
    change_intelligence,
    chat,
    code_review,
    github_actions,
    onboarding,
    repositories,
    security_auditor,
    synchronization,
    testing,
)
from app.core.config import settings
from app.core.database import Base, SessionLocal, engine, get_db
from app.core.logging import logger
from app.core.security import RateLimitMiddleware, mask_secret
from app.ingestion.chunker import CodeChunkPayload
from app.models import CodeChunk, Repository, RepositoryFile, TestExecution, User
from app.rag.embeddings import embedding_service
from app.rag.vector_store import vector_store
from app.services.indexing_service import indexing_service
from app.testing.test_executor import test_executor
from app.testing.test_generator import test_generator


async def bootstrap_initial_workspace() -> None:
    """
    Create database tables and automatically index the live CodePilot AI workspace
    if the database is empty so developers immediately have a real indexed repository.
    """
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        user = db.query(User).first()
        if not user:
            db.add(
                User(
                    username="codepilot_engineer",
                    email="engineer@codepilot.ai",
                    role="lead_developer",
                    experience_level="Intermediate",
                    preferred_language="Python",
                )
            )
            db.commit()

        existing_repo = db.query(Repository).filter(Repository.status == "ready").first()
        if not existing_repo:
            logger.info("Bootstrapping initial repository index for live workspace (codepilot-ai/codepilot-ai)...")
            res = await indexing_service.ingest_and_index_repository(
                db=db,
                url="https://github.com/codepilot-ai/codepilot-ai",
                max_files=80,
            )
            repo = res["repository"]

            # Execute one real isolated TestForge run so dashboard test metrics reflect real execution
            sample_file = (
                db.query(RepositoryFile)
                .filter(RepositoryFile.repository_id == repo.id)
                .order_by(RepositoryFile.is_important.desc())
                .first()
            )
            if sample_file and db.query(TestExecution).count() == 0:
                suite = test_generator.generate_test_suite(
                    repo_file=sample_file,
                    target_symbol="",
                    test_type="unit",
                )
                test_executor.execute_approved_suite(
                    db=db,
                    repository_id=repo.id,
                    repo_file=sample_file,
                    target_symbol=suite["target_symbol"],
                    test_type="unit",
                    generated_test_code=suite["generated_test_code"],
                    edge_cases_covered=suite["edge_cases_covered"],
                )
        else:
            # Hydrate in-memory Qdrant from persisted CodeChunk rows if collection is empty
            try:
                count = vector_store.client.count(collection_name=vector_store.collection_name).count
            except Exception:
                count = 0

            if count == 0:
                db_chunks = db.query(CodeChunk).all()
                if db_chunks:
                    payloads = [
                        CodeChunkPayload(
                            chunk_uid=c.chunk_uid,
                            repository_id=c.repository_id,
                            repository_url=c.repository_url,
                            branch=c.branch,
                            commit_sha=c.commit_sha,
                            file_path=c.file_path,
                            language=c.language,
                            symbol_name=c.symbol_name,
                            symbol_type=c.symbol_type,
                            start_line=c.start_line,
                            end_line=c.end_line,
                            content=c.content,
                            docstring=c.docstring or "",
                            content_hash=c.content_hash,
                            metadata=c.metadata_json or {},
                        )
                        for c in db_chunks
                    ]
                    texts = [
                        f"File: {p.file_path}\nSymbol: {p.symbol_name} ({p.symbol_type})\n{p.docstring}\n{p.content}"
                        for p in payloads
                    ]
                    # Hydrate in-memory vector store instantly with fast local embeddings without blocking on network timeouts
                    vecs = [embedding_service._local_code_embedding(t) for t in texts]
                    vector_store.upsert_chunks(payloads, vecs)
    except Exception as exc:
        logger.warning(f"Bootstrap warning: {exc}")
    finally:
        db.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    await bootstrap_initial_workspace()
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description=(
        "An intelligent engineering platform for understanding codebases, analyzing "
        "software architecture, detecting bugs, generating tests, and assisting "
        "controlled software development workflows."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        settings.FRONTEND_URL,
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(RateLimitMiddleware, max_requests_per_minute=settings.RATE_LIMIT_PER_MINUTE)


@app.get("/health", tags=["Health"])
@app.get(f"{settings.API_V1_PREFIX}/health", tags=["Health"])
def health_check(db: Session = Depends(get_db)):
    settings.reload_env()
    repo_count = db.query(Repository).count()
    return {
        "status": "healthy",
        "service": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "engines": {
            "repository_intelligence": "online",
            "architecture_intelligence": "online",
            "change_intelligence": "online",
            "testforge_ai": "online",
            "bug_detective": "online",
            "code_review_agent": "online",
            "security_auditor": "online",
            "developer_onboarding": "online",
            "codepilot_agent_mode": "online",
            "qdrant_vector_store": "online",
            "mcp_server": "online",
        },
        "openai": {
            "sdk": "openai",
            "sdk_version": openai.__version__,
            "api_type": "responses",
            "configured": settings.has_openai_key,
            "model": settings.OPENAI_MODEL,
            "embedding_model": settings.OPENAI_EMBEDDING_MODEL,
            "timeout_seconds": settings.OPENAI_TIMEOUT_SECONDS,
            "max_output_tokens": settings.OPENAI_MAX_OUTPUT_TOKENS,
        },
        "database_connected": True,
        "indexed_repositories": repo_count,
        "openai_configured": settings.has_openai_key,
        "github_token_configured": settings.has_github_token,
    }


@app.get(f"{settings.API_V1_PREFIX}/settings", tags=["Settings"])
def get_system_settings():
    settings.reload_env()
    return {
        "app_name": settings.APP_NAME,
        "app_env": settings.APP_ENV,
        "database_engine": "PostgreSQL" if "postgres" in settings.DATABASE_URL else "SQLite (Local Persistence)",
        "qdrant_collection": settings.QDRANT_COLLECTION_NAME,
        "qdrant_mode": "Remote Cluster" if settings.QDRANT_URL else "Local Persistent Vector Store",
        "embedding_dimension": settings.EMBEDDING_DIMENSION,
        "openai_sdk_version": openai.__version__,
        "openai_api_type": "OpenAI Responses API (client.responses.create)",
        "openai_model": settings.OPENAI_MODEL,
        "openai_embedding_model": settings.OPENAI_EMBEDDING_MODEL,
        "openai_timeout_seconds": settings.OPENAI_TIMEOUT_SECONDS,
        "openai_key_status": mask_secret(settings.OPENAI_API_KEY) if settings.has_openai_key else "Not Configured (Set OPENAI_API_KEY in backend/.env)",
        "github_token_status": mask_secret(settings.GITHUB_TOKEN) if settings.has_github_token else "Public API Mode (Set GITHUB_TOKEN for write ops)",
        "rate_limit_per_minute": settings.RATE_LIMIT_PER_MINUTE,
        "max_file_size_bytes": settings.MAX_FILE_SIZE_BYTES,
        "max_repo_files": settings.MAX_REPO_FILES,
        "test_execution_timeout_seconds": settings.TEST_EXECUTION_TIMEOUT_SECONDS,
        "security_policies": [
            "Environment-based secrets in backend/.env (zero hardcoded credentials)",
            "Official OpenAI Python SDK using the Responses API (client.responses.create)",
            "Automatic secret redaction in terminal logs and error responses",
            "Untrusted repository prompt-injection sanitization",
            "Secret & private key exclusion filter during indexing",
            "Path traversal protection on file inspection",
            "Human-in-the-loop approval required for all MCP GitHub write actions",
            "Isolated temporary workspace subprocess with stripped env for TestForge",
        ],
    }


app.include_router(ai.router, prefix=settings.API_V1_PREFIX)
app.include_router(repositories.router, prefix=settings.API_V1_PREFIX)
app.include_router(chat.router, prefix=settings.API_V1_PREFIX)
app.include_router(architecture.router, prefix=settings.API_V1_PREFIX)
app.include_router(onboarding.router, prefix=settings.API_V1_PREFIX)
app.include_router(testing.router, prefix=settings.API_V1_PREFIX)
app.include_router(bug_detective.router, prefix=settings.API_V1_PREFIX)
app.include_router(code_review.router, prefix=settings.API_V1_PREFIX)
app.include_router(github_actions.router, prefix=settings.API_V1_PREFIX)
app.include_router(synchronization.router, prefix=settings.API_V1_PREFIX)
app.include_router(change_intelligence.router, prefix=settings.API_V1_PREFIX)
app.include_router(security_auditor.router, prefix=settings.API_V1_PREFIX)
app.include_router(agent_mode.router, prefix=settings.API_V1_PREFIX)
