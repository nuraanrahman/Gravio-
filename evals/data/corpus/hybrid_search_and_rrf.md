# Hybrid Search and Reciprocal Rank Fusion

Dense vector search and sparse keyword search each have blind spots, and hybrid
search exists to cover for both of them. Vector search, which compares
embeddings by cosine similarity, is excellent at matching meaning even when the
exact words differ — a query about "canine companions" can retrieve a passage
about "dogs" because their embeddings land close together in vector space. But
vector search can struggle with rare proper nouns, exact identifiers, error
codes, or acronyms, because an embedding model may not represent an unfamiliar
token distinctly from similar-looking ones. Keyword search, in contrast, is
exact: if a passage contains the literal string "ERR_CONN_5021" or "Project
Falcon", a keyword index will find it every time, but it will completely miss a
passage that expresses the same idea using different words.

A hybrid retrieval pipeline runs both kinds of search independently against the
same query and produces two ranked lists of candidate passages — one ordered by
keyword relevance and one ordered by embedding similarity. The challenge is
combining these two lists, whose raw scores live on different, incomparable
scales, into a single ranking. Reciprocal Rank Fusion, abbreviated RRF, solves
this by ignoring the raw scores entirely and looking only at each passage's
*rank position* within each list.

For every passage, RRF computes a fusion score by summing a reciprocal-rank term
from each list the passage appears in: score = sum over lists of 1 / (k + rank),
where rank is the passage's zero-based or one-based position in that list and k
is a small constant — commonly 60 — that dampens the influence of very
high-ranked results and keeps the formula stable when a passage appears near the
top of one list but is absent from the other. A passage that ranks highly in
both the keyword list and the vector list accumulates a large combined score and
rises to the top of the fused ranking; a passage that ranks highly in only one
list still receives a modest contribution and remains in contention; a passage
that appears in neither list receives nothing and drops out. The passages are
then sorted by this fused score, and the top candidates move on to the next
stage of the pipeline.

The practical effect of RRF is that the final ranking rewards consensus between
the two retrieval methods while still giving credit to passages that only one
method found. This makes the overall system more robust than either method
alone: a query containing a rare technical term benefits from the keyword list's
exact match, while a query phrased conversationally benefits from the vector
list's semantic match, and RRF lets both kinds of evidence contribute to the
same final ranking without anyone having to manually tune how to weight one
score against the other.
