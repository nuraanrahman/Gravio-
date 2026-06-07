"""
graph.py — compile the CRAG StateGraph (same shape as m2-day12-crag):

  retrieve → grade_relevance → [route_after_relevance]
                                  ├─ generate → grade_hallucination → [route_after_hallucination]
                                  │                                       ├─ END
                                  │                                       ├─ generate   (retry)
                                  │                                       └─ refuse → END
                                  ├─ rewrite   → retrieve   (loop)
                                  └─ web_search → generate

No checkpointer: each /query call is a single, independent, stateless
invocation (no multi-turn conversation to resume), and skipping it avoids
sqlite file-locking across concurrent async requests from many tenants.
"""
from langgraph.graph import END, StateGraph

from app.graph.graders import grade_hallucination_node, grade_relevance_node
from app.graph.nodes import generate_node, refuse_node, retrieve_node, rewrite_node, web_search_node
from app.graph.routing import route_after_hallucination, route_after_relevance
from app.graph.state import CRAGState


def build_graph():
    builder = StateGraph(CRAGState)

    builder.add_node("retrieve", retrieve_node)
    builder.add_node("grade_relevance", grade_relevance_node)
    builder.add_node("rewrite", rewrite_node)
    builder.add_node("web_search", web_search_node)
    builder.add_node("generate", generate_node)
    builder.add_node("grade_hallucination", grade_hallucination_node)
    builder.add_node("refuse", refuse_node)

    builder.set_entry_point("retrieve")

    builder.add_edge("retrieve", "grade_relevance")
    builder.add_edge("rewrite", "retrieve")
    builder.add_edge("web_search", "generate")
    builder.add_edge("generate", "grade_hallucination")
    builder.add_edge("refuse", END)

    builder.add_conditional_edges(
        "grade_relevance",
        route_after_relevance,
        {"generate": "generate", "rewrite": "rewrite", "web_search": "web_search"},
    )
    builder.add_conditional_edges(
        "grade_hallucination",
        route_after_hallucination,
        {END: END, "generate": "generate", "refuse": "refuse"},
    )

    return builder.compile()


graph = build_graph()
