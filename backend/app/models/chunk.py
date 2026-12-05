from datetime import datetime, timezone
from sqlalchemy import Column, DateTime, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import relationship

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class CodeChunk(Base):
    __tablename__ = "code_chunks"

    id = Column(Integer, primary_key=True, index=True)
    chunk_uid = Column(String(120), unique=True, nullable=False, index=True)
    repository_id = Column(Integer, ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False, index=True)
    file_id = Column(Integer, ForeignKey("repository_files.id", ondelete="CASCADE"), nullable=False, index=True)
    repository_url = Column(String(500), nullable=False)
    branch = Column(String(100), default="main")
    commit_sha = Column(String(100), default="")
    file_path = Column(String(600), nullable=False, index=True)
    language = Column(String(80), nullable=False, index=True)
    symbol_name = Column(String(255), nullable=False, index=True)
    symbol_type = Column(String(80), nullable=False, index=True)  # function, class, method, module, doc_section
    start_line = Column(Integer, nullable=False)
    end_line = Column(Integer, nullable=False)
    content = Column(Text, nullable=False)
    docstring = Column(Text, default="")
    content_hash = Column(String(64), nullable=False, index=True)
    metadata_json = Column(JSON, default=dict)
    indexed_at = Column(DateTime(timezone=True), default=utcnow)

    repository = relationship("Repository", back_populates="chunks")
    file = relationship("RepositoryFile", back_populates="chunks")
