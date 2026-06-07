"""
graders.py — cheap LLM judges on Claude Haiku 4.5 (max_tokens kept small).

Same two-grader design as m2-day12-crag (relevance + hallucination), ported
from ChatOpenAI/gpt-4o-mini to ChatAnthropic/claude-haiku-4-5.
"""
from langchain_anthropic import ChatAnthropic
from langchain_core.messages import HumanMessage, SystemMessage

from app.core.config import settings
from app.graph.state import CRAGState

_grader_llm = ChatAnthropic(model=settings.GENERATION_MODEL, max_tokens=10, temperature=0)


async def grade_relevance_node(state: CRAGState) -> dict:
    """Keep only chunks an LLM judge marks 'yes' as useful for the question."""
    question = state["question"]
    system = SystemMessage(content=(
        "You are a strict relevance grader. Given a question and a passage, decide "
        "whether the passage directly addresses what the question is asking — not just "
        "shares a topic or keyword with it. A passage that merely mentions related concepts "
        "in passing is NOT relevant; it must contain the substance of the answer. "
        "When in doubt, answer 'no' — passing through a borderline passage is worse than "
        "dropping a useful one. Reply with exactly one word: 'yes' or 'no'."
    ))

    relevant: list[dict] = []
    for chunk in state.get("retrieved_chunks", []):
        human = HumanMessage(content=f"Question: {question}\n\nPassage: {chunk['text'][:800]}")
        resp = await _grader_llm.ainvoke([system, human])
        if resp.content.strip().lower().startswith("yes"):
            relevant.append(chunk)

    return {"relevant_chunks": relevant}


async def grade_hallucination_node(state: CRAGState) -> dict:
    """
    Decide whether `generation` is grounded in `relevant_chunks`.
    Increments retry_count on "hallucinated" so route_after_hallucination
    can terminate the retry loop (see routing.py).
    """
    context = "\n\n".join(c["text"][:600] for c in state.get("relevant_chunks", []))
    system = SystemMessage(content=(
        "You are a hallucination grader. Given context passages and an answer, "
        "decide if every factual claim in the answer is supported by the context. "
        "Reply with exactly one word: 'grounded' or 'hallucinated'."
    ))
    human = HumanMessage(content=f"Context:\n{context}\n\nAnswer:\n{state.get('generation', '')}")
    resp = await _grader_llm.ainvoke([system, human])
    grade = "grounded" if "grounded" in resp.content.strip().lower() else "hallucinated"

    updates: dict = {"hallucination_grade": grade}
    if grade == "hallucinated":
        updates["retry_count"] = state.get("retry_count", 0) + 1
    return updates
