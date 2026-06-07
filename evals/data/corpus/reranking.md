# Reranking

A first-stage retriever — whether it is keyword search, vector search, or the
two fused together with Reciprocal Rank Fusion — is built for speed. It has to
sift through potentially millions of candidate passages and return a shortlist
in a few milliseconds, so it relies on relatively cheap scoring methods such as
BM25 term statistics or approximate nearest-neighbor lookups over embeddings.
That speed comes at the cost of precision: the shortlist it returns is "roughly
right" but often contains passages that are topically related to the query
without actually answering it, interleaved with the passages that truly matter.

Reranking is a second-stage refinement step that takes that shortlist —
typically a few dozen candidates — and re-scores each one using a much more
powerful, much slower model that reads the full query and the full passage
together and produces a single relevance score. Because a cross-encoder reranker
considers the query and the passage jointly, rather than comparing
pre-computed, independent embeddings, it can pick up on subtle relationships
that a first-stage retriever misses — for instance, recognizing that a passage
which merely mentions a topic in passing is a worse match than a passage that
directly answers the question, even if both passages produced similar
first-stage scores. Running this expensive comparison over a shortlist of fifty
candidates is computationally feasible in a way that running it over an entire
corpus of a million passages would not be.

After reranking, the pipeline keeps only the top handful of passages — often
five or fewer — to pass into the language model's context window. This step
matters for two reasons. First, it improves context precision, which is the
fraction of retrieved passages that are actually useful for answering the
question; feeding the model a tight set of highly relevant passages, rather than
a looser set of fifty merely-plausible ones, makes it much easier for the model
to write a focused, faithful answer. Second, it keeps the prompt small, which
reduces cost and latency and avoids diluting the model's attention across
irrelevant material — a phenomenon sometimes called "lost in the middle," where
a model given too much context tends to underweight passages that are not near
the beginning or end of the prompt.

A production reranking service typically calls a hosted cross-encoder model —
for example Cohere's rerank models — over the network, and falls back to a
smaller, locally-run cross-encoder model such as a MiniLM-based FlashRank model
if the hosted service is unavailable or not configured. This combination gives
the system the quality of a state-of-the-art reranker when it is available,
without making the whole retrieval pipeline depend on an external API being up.
