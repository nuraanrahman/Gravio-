"""
SQLAlchemy ORM models.

Multi-tenancy is enforced by a `tenant_id` foreign key on every data row
(Chunk, QueryLog). Every retrieval query filters by it, and the in-memory BM25
index is partitioned by it — so one tenant can never see another's corpus.
"""
import uuid
from datetime import datetime, timezone

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Column, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.core.config import settings
from app.core.db import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Tenant(Base):
    """An organisation. All users and data belong to exactly one tenant."""
    __tablename__ = "tenants"

    id         = Column(Integer, primary_key=True, index=True)
    name       = Column(String, nullable=False)
    slug       = Column(String, unique=True, index=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=_utcnow)

    users  = relationship("User", back_populates="tenant", cascade="all, delete")
    chunks = relationship("Chunk", back_populates="tenant", cascade="all, delete")


class User(Base):
    """A member of a tenant. Email is unique within the tenant."""
    __tablename__ = "users"
    __table_args__ = (UniqueConstraint("tenant_id", "email", name="uq_user_tenant_email"),)

    id              = Column(Integer, primary_key=True, index=True)
    tenant_id       = Column(Integer, ForeignKey("tenants.id"), nullable=False, index=True)
    email           = Column(String, nullable=False, index=True)
    hashed_password = Column(String, nullable=False)
    role            = Column(String, nullable=False, default="member")  # "admin" | "member"
    created_at      = Column(DateTime(timezone=True), default=_utcnow)

    tenant = relationship("Tenant", back_populates="users")


class Chunk(Base):
    """One document chunk + its 3072-dim embedding, owned by a tenant."""
    __tablename__ = "chunks"

    id              = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id       = Column(Integer, ForeignKey("tenants.id"), nullable=False, index=True)
    text            = Column(Text, nullable=False)
    token_count     = Column(Integer)
    source_file     = Column(String, nullable=False)
    page_number     = Column(Integer)
    section_header  = Column(String)
    chunk_index     = Column(Integer, nullable=False)
    embedding       = Column(Vector(settings.EMBEDDING_DIM))   # 3072-dim
    embedding_model = Column(String, nullable=False, default=settings.EMBEDDING_MODEL)
    created_at      = Column(DateTime(timezone=True), default=_utcnow)

    tenant = relationship("Tenant", back_populates="chunks")


class QueryLog(Base):
    """One row per /query call — feeds the lightweight metrics view."""
    __tablename__ = "query_logs"

    id              = Column(Integer, primary_key=True, index=True)
    tenant_id       = Column(Integer, ForeignKey("tenants.id"), nullable=False, index=True)
    user_id         = Column(Integer, ForeignKey("users.id"), nullable=False)
    question        = Column(Text, nullable=False)
    answer          = Column(Text)
    grounding_grade = Column(String)   # "grounded" | "hallucinated" | "refused"
    used_web_search = Column(Integer, default=0)
    latency_ms      = Column(Integer)
    created_at      = Column(DateTime(timezone=True), default=_utcnow)
