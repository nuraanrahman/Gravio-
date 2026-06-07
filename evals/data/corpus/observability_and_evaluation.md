# Observability and Evaluation

Once a RAG pipeline grows beyond a single function call into a multi-step graph
— retrieve, grade relevance, generate, grade hallucination, and possibly
rewrite or search the web — understanding why any single answer came out the
way it did becomes much harder without dedicated tooling. Observability
platforms for language-model applications, such as Langfuse, address this by
recording a structured "trace" for every request: a tree of spans showing each
step the pipeline took, the exact prompt and response at each language-model
call, how many tokens were used, how long each step took, and any custom
metadata the application chooses to attach — for example, which tenant the
request belonged to. A callback handler is attached to the pipeline invocation
so that every node in the graph reports its activity to the trace automatically,
without each node having to add logging calls of its own.

This kind of tracing turns debugging from guesswork into inspection: if a user
reports that an answer was wrong, an engineer can open that exact request's
trace, see precisely which passages were retrieved, whether the relevance
grader accepted or rejected them, what the model generated on its first attempt,
whether the hallucination grader flagged it, and what happened on any retry —
all without having to reproduce the issue. Aggregated across many requests,
the same traces reveal systemic patterns, such as a tenant whose questions
trigger the web-search fallback unusually often, which might indicate that
their document collection has a coverage gap.

Tracing tells you what happened in individual requests; evaluation tells you
whether the system is good overall. RAGAS is a framework purpose-built for
scoring RAG pipelines along several independent metrics, each computed by
asking a capable language model to judge specific aspects of a
question-answer-context triple. Faithfulness measures whether every claim in
the generated answer is actually supported by the retrieved context, penalizing
invented details. Answer relevancy measures whether the answer actually
addresses the question that was asked, by checking how well questions
generated from the answer match the original question. Context precision
measures whether the retrieved passages that were actually useful are ranked
near the top of the retrieved set, rather than being buried beneath irrelevant
material. Context recall measures whether the retrieved passages collectively
contain enough information to support a complete, correct answer, compared
against a reference ground-truth answer.

Running this evaluation suite against a representative set of questions —
spanning straightforward factual questions, multi-hop questions that require
combining information from more than one passage, edge cases that probe the
system's boundaries, and out-of-scope questions that the document collection
simply cannot answer — produces a scorecard that can be tracked over time. When
a metric falls short of its target, the scorecard also points toward the fix:
low context precision suggests narrowing the number of passages kept after
reranking, low faithfulness suggests tightening the generation prompt's
grounding instructions, and low answer relevancy or recall suggests widening
the retrieval candidate pool so the right passages have a better chance of
being found in the first place.
