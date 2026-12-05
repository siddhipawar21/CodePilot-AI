from datetime import datetime, timezone
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import relationship

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(120), unique=True, nullable=False, index=True)
    email = Column(String(255), unique=True, nullable=False)
    role = Column(String(50), default="developer")
    experience_level = Column(String(50), default="intermediate")
    preferred_language = Column(String(50), default="Python")
    created_at = Column(DateTime(timezone=True), default=utcnow)


class Repository(Base):
    __tablename__ = "repositories"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), nullable=False, index=True)
    owner = Column(String(200), nullable=False, index=True)
    full_name = Column(String(400), unique=True, nullable=False, index=True)
    url = Column(String(500), unique=True, nullable=False)
    description = Column(Text, default="")
    default_branch = Column(String(100), default="main")
    latest_commit_sha = Column(String(100), default="")
    primary_language = Column(String(80), default="Unknown")
    languages = Column(JSON, default=dict)  # e.g., {"Python": 65.2, "TypeScript": 34.8}
    frameworks = Column(JSON, default=list)  # e.g., ["FastAPI", "Next.js", "Tailwind CSS"]
    branches = Column(JSON, default=list)
    size_kb = Column(Integer, default=0)
    file_count = Column(Integer, default=0)
    chunk_count = Column(Integer, default=0)
    open_issues_count = Column(Integer, default=0)
    stars_count = Column(Integer, default=0)
    important_files = Column(JSON, default=list)
    folder_tree = Column(JSON, default=list)
    architecture_summary = Column(JSON, default=dict)
    status = Column(String(50), default="pending", index=True)  # pending, indexing, ready, error
    error_message = Column(Text, nullable=True)
    last_indexed_at = Column(DateTime(timezone=True), nullable=True)
    last_synced_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    files = relationship("RepositoryFile", back_populates="repository", cascade="all, delete-orphan")
    chunks = relationship("CodeChunk", back_populates="repository", cascade="all, delete-orphan")
    indexing_jobs = relationship("IndexingJob", back_populates="repository", cascade="all, delete-orphan")
    conversations = relationship("Conversation", back_populates="repository", cascade="all, delete-orphan")
    onboarding_guides = relationship("OnboardingGuide", back_populates="repository", cascade="all, delete-orphan")
    sync_events = relationship("RepositorySyncEvent", back_populates="repository", cascade="all, delete-orphan")


class IndexingJob(Base):
    __tablename__ = "indexing_jobs"

    id = Column(Integer, primary_key=True, index=True)
    repository_id = Column(Integer, ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False, index=True)
    status = Column(String(50), default="running", index=True)  # running, completed, failed
    stage = Column(String(120), default="initializing")
    progress_percent = Column(Integer, default=0)
    total_files = Column(Integer, default=0)
    processed_files = Column(Integer, default=0)
    total_chunks = Column(Integer, default=0)
    commit_sha = Column(String(100), default="")
    logs = Column(JSON, default=list)
    error_detail = Column(Text, nullable=True)
    started_at = Column(DateTime(timezone=True), default=utcnow)
    completed_at = Column(DateTime(timezone=True), nullable=True)

    repository = relationship("Repository", back_populates="indexing_jobs")


class OnboardingGuide(Base):
    __tablename__ = "onboarding_guides"

    id = Column(Integer, primary_key=True, index=True)
    repository_id = Column(Integer, ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False, index=True)
    experience_level = Column(String(50), nullable=False)
    preferred_language = Column(String(80), nullable=False)
    area_of_interest = Column(String(120), nullable=False)
    contribution_type = Column(String(120), nullable=False)
    overview = Column(Text, nullable=False)
    architecture_explanation = Column(Text, nullable=False)
    setup_steps = Column(JSON, default=list)
    execution_flow = Column(JSON, default=list)
    important_files = Column(JSON, default=list)
    key_modules = Column(JSON, default=list)
    learning_sequence = Column(JSON, default=list)
    starter_tasks = Column(JSON, default=list)
    citations = Column(JSON, default=list)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    repository = relationship("Repository", back_populates="onboarding_guides")


class RepositorySyncEvent(Base):
    __tablename__ = "repository_sync_events"

    id = Column(Integer, primary_key=True, index=True)
    repository_id = Column(Integer, ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False, index=True)
    previous_commit_sha = Column(String(100), default="")
    new_commit_sha = Column(String(100), default="")
    trigger_source = Column(String(50), default="manual")  # webhook, polling, manual
    changed_files = Column(JSON, default=list)
    added_symbols = Column(JSON, default=list)
    removed_symbols = Column(JSON, default=list)
    modified_classes = Column(JSON, default=list)
    affected_modules = Column(JSON, default=list)
    architecture_impact = Column(Text, default="")
    change_summary = Column(Text, default="")
    chunks_updated = Column(Integer, default=0)
    status = Column(String(50), default="completed")
    created_at = Column(DateTime(timezone=True), default=utcnow)

    repository = relationship("Repository", back_populates="sync_events")
