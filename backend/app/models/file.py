from datetime import datetime, timezone
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import relationship

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class RepositoryFile(Base):
    __tablename__ = "repository_files"

    id = Column(Integer, primary_key=True, index=True)
    repository_id = Column(Integer, ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False, index=True)
    file_path = Column(String(600), nullable=False, index=True)
    language = Column(String(80), nullable=False, index=True)
    size_bytes = Column(Integer, default=0)
    line_count = Column(Integer, default=0)
    content_hash = Column(String(64), nullable=False, index=True)
    content = Column(Text, nullable=False)
    is_important = Column(Boolean, default=False)
    module_role = Column(String(100), default="module")  # api, service, model, component, config, test, docs
    symbols = Column(JSON, default=list)  # list of extracted functions/classes/exports
    imports = Column(JSON, default=list)  # list of imported modules/files
    indexed_at = Column(DateTime(timezone=True), default=utcnow)

    repository = relationship("Repository", back_populates="files")
    chunks = relationship("CodeChunk", back_populates="file", cascade="all, delete-orphan")
