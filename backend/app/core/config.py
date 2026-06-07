"""
config.py — centralised settings loaded from the environment / .env file.

Follows the month-2 capstone pattern (pydantic-settings + a singleton instance),
extended for this project: Anthropic generation, Langfuse observability, and the
3072-dim OpenAI embedding model.
"""
from functools import lru_cache

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # ── Database ──────────────────────────────────────────────────────────────
    DATABASE_URL: str = "postgresql://rag:rag@localhost:5432/rag"

    @property
    def async_database_url(self) -> str:
        """asyncpg driver URL derived from the standard DATABASE_URL."""
        return self.DATABASE_URL.replace("postgresql://", "postgresql+asyncpg://", 1)

    # ── LLM providers ─────────────────────────────────────────────────────────
    OPENAI_API_KEY: str = ""          # embeddings (text-embedding-3-large) + RAGAS judge
    ANTHROPIC_API_KEY: str = ""       # generation + CRAG graders (Claude Haiku 4.5)
    COHERE_API_KEY: str = ""          # reranking (rerank-v3.5); FlashRank fallback if empty
    TAVILY_API_KEY: str = ""          # optional web-search fallback in CRAG

    # ── Models ────────────────────────────────────────────────────────────────
    EMBEDDING_MODEL: str = "text-embedding-3-large"
    EMBEDDING_DIM: int = 3072
    GENERATION_MODEL: str = "claude-haiku-4-5"

    # ── Retrieval tuning (exposed for the RAGAS tuning loop) ───────────────────
    HYBRID_CANDIDATES: int = 50       # top-N from each of vector + BM25 before RRF
    RERANK_TOP_N: int = 5             # chunks kept after reranking → LLM context

    # ── Auth (JWT) ────────────────────────────────────────────────────────────
    SECRET_KEY: str = "dev-secret-change-in-prod"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    # ── Observability (Langfuse) ──────────────────────────────────────────────
    LANGFUSE_PUBLIC_KEY: str = ""
    LANGFUSE_SECRET_KEY: str = ""
    LANGFUSE_HOST: str = "http://localhost:3000"

    # ── App ───────────────────────────────────────────────────────────────────
    ENVIRONMENT: str = "dev"
    LOG_LEVEL: str = "INFO"

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8", "extra": "ignore"}


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
