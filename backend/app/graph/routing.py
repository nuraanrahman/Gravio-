"""
routing.py — conditional edge functions, identical decision trees to m2-day12.
"""
from langgraph.graph import END

from app.graph.state import CRAGState


def route_after_relevance(state: CRAGState) -> str:
    """relevant chunks exist → generate | no chunks & retried>=2 → web_search | else rewrite"""
    has_relevant = len(state.get("relevant_chunks", [])) > 0
    retry_count = state.get("retry_count", 0)

    if has_relevant:
        return "generate"
    elif retry_count >= 2:
        return "web_search"
    return "rewrite"


def route_after_hallucination(state: CRAGState) -> str:
    """grounded → END | hallucinated & retried>=3 → refuse | else regenerate"""
    grade = state.get("hallucination_grade", "grounded")
    retry_count = state.get("retry_count", 0)

    if grade == "grounded":
        return END
    elif retry_count >= 3:
        return "refuse"
    return "generate"
