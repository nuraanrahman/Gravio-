"""
observability.py — Langfuse tracing for the LangGraph CRAG pipeline.

`get_langfuse_handler()` returns a LangChain-compatible CallbackHandler that,
when passed in `graph.ainvoke(..., config={"callbacks": [handler], ...})`,
traces every node and every LLM call (retrieve → grade_relevance → generate
→ grade_hallucination) as a single nested trace — with tenant_id attached as
metadata so traces can be filtered per tenant in the Langfuse UI.

Returns None when Langfuse keys aren't configured, so local dev without a
Langfuse instance still works (the graph simply runs untraced).
"""
from functools import lru_cache

from app.core.config import settings


@lru_cache
def get_langfuse_handler():
    if not (settings.LANGFUSE_PUBLIC_KEY and settings.LANGFUSE_SECRET_KEY):
        return None

    from langfuse.callback import CallbackHandler

    return CallbackHandler(
        public_key=settings.LANGFUSE_PUBLIC_KEY,
        secret_key=settings.LANGFUSE_SECRET_KEY,
        host=settings.LANGFUSE_HOST,
    )


def trace_config(tenant_id: int, user_email: str, trace_name: str) -> dict:
    """LangGraph `config=` dict: attaches the Langfuse callback (if configured) + tenant metadata."""
    handler = get_langfuse_handler()
    config: dict = {"metadata": {"tenant_id": tenant_id, "user_email": user_email}}
    if handler is not None:
        config["callbacks"] = [handler]
        config["run_name"] = trace_name
    return config
