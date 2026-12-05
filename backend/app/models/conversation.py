from datetime import datetime, timezone
from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import relationship

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Conversation(Base):
    __tablename__ = "conversations"

    id = Column(Integer, primary_key=True, index=True)
    repository_id = Column(Integer, ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(255), default="Repository Architecture Session")
    created_at = Column(DateTime(timezone=True), default=utcnow)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    repository = relationship("Repository", back_populates="conversations")
    messages = relationship("Message", back_populates="conversation", cascade="all, delete-orphan")


class Message(Base):
    __tablename__ = "messages"

    id = Column(Integer, primary_key=True, index=True)
    conversation_id = Column(Integer, ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(String(40), nullable=False)  # user, assistant
    content = Column(Text, nullable=False)
    verification_status = Column(String(50), default="verified")  # verified, partial, insufficient_evidence
    confidence_score = Column(Float, default=1.0)
    latency_ms = Column(Float, default=0.0)
    agent_trace = Column(JSON, default=list)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    conversation = relationship("Conversation", back_populates="messages")
    citations = relationship("Citation", back_populates="message", cascade="all, delete-orphan")


class Citation(Base):
    __tablename__ = "citations"

    id = Column(Integer, primary_key=True, index=True)
    message_id = Column(Integer, ForeignKey("messages.id", ondelete="CASCADE"), nullable=False, index=True)
    chunk_uid = Column(String(120), nullable=True)
    file_path = Column(String(600), nullable=False)
    symbol_name = Column(String(255), default="")
    symbol_type = Column(String(80), default="code")
    start_line = Column(Integer, nullable=False)
    end_line = Column(Integer, nullable=False)
    snippet = Column(Text, default="")
    relevance_score = Column(Float, default=0.0)

    message = relationship("Message", back_populates="citations")
