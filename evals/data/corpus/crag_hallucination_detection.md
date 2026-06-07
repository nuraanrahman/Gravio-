# Corrective RAG and Hallucination Detection

Corrective Retrieval-Augmented Generation, abbreviated CRAG, is an architecture
that wraps the standard retrieve-then-generate pipeline in a self-checking loop,
so that the system can notice when its own retrieval or generation has gone
wrong and take corrective action instead of confidently returning a bad answer.
CRAG is commonly implemented as a graph of steps — a state machine — where each
step can route to different next steps depending on what it finds, rather than
a fixed, linear sequence.

The first checkpoint in a CRAG loop is relevance grading. After the retriever
returns its candidate passages, a lightweight model is asked to judge, for each
passage, whether it is actually relevant to the user's question — a focused
yes-or-no judgment that is much cheaper than full answer generation. If enough
passages are judged relevant, the pipeline proceeds straight to generation.  If
too few are relevant, the pipeline can take corrective action: it might rewrite
the user's question into a clearer or more specific form and search again, or it
might fall back to an external web search to find information the tenant's own
document collection does not contain.

The second checkpoint is hallucination grading, which runs after the language
model has produced a draft answer. Here, a grading model compares the draft
answer against the retrieved passages and classifies the answer as "grounded"
— meaning every claim in the answer is supported by the retrieved passages —
or "hallucinated" — meaning the answer contains claims that go beyond, or
contradict, what the passages actually say. This check is what catches the
case where retrieval succeeded (the right passages were found) but generation
failed (the model still wrote something unsupported).

When an answer is graded as hallucinated, the CRAG loop does not simply give up.
It can route back to generation with a stricter prompt that explicitly warns the
model that its previous attempt was flagged and instructs it to use only
information explicitly stated in the passages, raising the bar for what counts
as "grounded enough" to pass. A retry counter limits how many times this loop
can run, so the system cannot spin forever; once the retry budget is exhausted
and the answer still cannot be grounded, the system falls back to a refusal —
explicitly telling the user that it does not have enough reliable information to
answer, rather than returning a guess. This refusal path is the system's last
line of defense against confidently presenting an unfaithful answer, and a
well-tuned CRAG pipeline should reach for it rarely, but reliably, whenever the
evidence genuinely does not support a confident response.
