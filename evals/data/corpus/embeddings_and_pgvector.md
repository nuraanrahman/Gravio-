# Embeddings and pgvector

An embedding is a list of numbers — a vector — produced by a neural network in
such a way that pieces of text with similar meaning end up with vectors that
point in similar directions. Embedding models are trained so that semantic
closeness in language translates into geometric closeness in vector space. Once
text has been converted into embeddings, "does this passage relate to this
question" becomes a numerical question that a computer can answer extremely
quickly: compute the cosine similarity, or equivalently the cosine distance,
between the question's embedding and each passage's embedding, and rank the
passages by how close they are.

Embedding models are described by how many dimensions their output vectors
have. Larger embedding models with more dimensions can encode finer shades of
meaning and tend to perform better on retrieval benchmarks, but they also cost
more to compute, take more storage, and make similarity search slower, so
choosing an embedding size is a tradeoff between retrieval quality and
operating cost. A 3072-dimensional embedding model sits at the high end of that
tradeoff: it captures more nuance than a smaller 1536- or 512-dimensional model,
at a modest increase in storage and compute cost, which makes it an attractive
choice for a system where retrieval quality directly drives the quality of the
final generated answer.

pgvector is an open-source extension for PostgreSQL that adds a native vector
data type and similarity-search operators directly into the database, so that
embeddings can be stored, indexed, and queried with ordinary SQL alongside the
rest of an application's relational data — no separate vector database required.
pgvector supports approximate-nearest-neighbor indexes, including HNSW
(Hierarchical Navigable Small World) graphs, which make similarity search over
millions of vectors fast by trading a small amount of recall for a large amount
of speed.

There is a practical wrinkle when working with very large embeddings: pgvector's
HNSW and IVFFlat index types impose a maximum dimensionality of 2000 on the
full-precision `vector` type, while a high-quality embedding model may produce
3072-dimensional vectors. The fix is to store the embeddings at full precision
in a `vector(3072)` column — preserving complete accuracy for exact comparisons
— but to build the approximate-nearest-neighbor index on a half-precision cast
of that same column, using pgvector's `halfvec` type, which halves the storage
footprint of each dimension and brings the effective indexed width back under
the limit. Queries then cast the query embedding to `halfvec` as well, so the
index can be used, and the small loss of numerical precision in the
half-precision representation has a negligible effect on which passages end up
ranked at the top.
