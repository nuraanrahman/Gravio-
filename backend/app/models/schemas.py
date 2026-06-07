"""
Pydantic request/response schemas for the API and internal services.
DocumentChunk matches the chunker output from m2-day1 / capstone.
"""
import uuid
from typing import Literal, Optional

from pydantic import BaseModel, EmailStr, Field


# ── Internal: chunker output ──────────────────────────────────────────────────

class DocumentChunk(BaseModel):
    chunk_id:       str = Field(default_factory=lambda: str(uuid.uuid4()))
    text:           str
    token_count:    int
    source_file:    str
    page_number:    Optional[int] = None
    section_header: Optional[str] = None
    chunk_index:    int
    char_start:     int = 0
    char_end:       int = 0


# ── Auth ──────────────────────────────────────────────────────────────────────

class RegisterRequest(BaseModel):
    tenant_name: str          # display name, e.g. "Acme Corp"
    tenant_slug: str          # unique key, e.g. "acme"
    email:       EmailStr
    password:    str = Field(min_length=6)


class LoginResponse(BaseModel):
    access_token: str
    token_type:   str = "bearer"
    tenant_slug:  str
    email:        str


class MeResponse(BaseModel):
    email:       str
    role:        str
    tenant_slug: str
    tenant_name: str


# ── Documents ─────────────────────────────────────────────────────────────────

class IngestRequest(BaseModel):
    text:        str
    source_file: str


class IngestResponse(BaseModel):
    message:       str
    chunks_stored: int
    tokens_embedded: int


class DocumentInfo(BaseModel):
    source_file: str
    chunks:      int


# ── Query (RAG) ───────────────────────────────────────────────────────────────

class QueryRequest(BaseModel):
    question: str
    top_k:    int = Field(default=5, ge=1, le=20)


class SourceCitation(BaseModel):
    n:              int
    source_file:    str
    section_header: Optional[str] = None
    preview:        str
    full_text:      str
    from_web:       bool = False


class QueryResponse(BaseModel):
    answer:          str
    sources:         list[SourceCitation]
    grounding_grade: Literal["grounded", "hallucinated", "refused"]
    used_web_search: bool
    latency_ms:      int
