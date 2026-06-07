# BM25 Keyword Ranking

BM25, short for "Best Matching 25", is a probabilistic ranking function used by
keyword search engines to score how well a document matches a query. It is the
modern successor to simple term-frequency counting, and it remains the
keyword-search workhorse behind many production systems — including the sparse
half of a hybrid retrieval pipeline — because it is fast, requires no training,
and produces strong results on exact-term matching.

BM25 scores a document against a query by summing, over every query term that
appears in the document, a weight that depends on two quantities: how often the
term appears in that particular document (term frequency) and how rare the term
is across the whole collection (inverse document frequency). A term that appears
in nearly every document — like "the" or "system" in a technical corpus —
contributes very little to the score, because its low inverse-document-frequency
weight signals that its presence doesn't help distinguish one document from
another. A term that appears in only a handful of documents contributes a lot,
because finding it is strong evidence that the document is relevant to the
query.

What sets BM25 apart from naive term-frequency scoring is term-frequency
saturation. A document that mentions the query term twice should score higher
than one that mentions it zero times, and probably higher than one that mentions
it once — but a document that mentions the term fifty times should not score
twenty-five times higher than one that mentions it twice. BM25 applies a
saturating function so that each additional occurrence of a term contributes
less and less to the score, which prevents long or keyword-stuffed documents
from dominating the rankings simply by repetition. BM25 also normalizes for
document length: a term appearing twice in a fifty-word document is stronger
evidence of relevance than the same term appearing twice in a five-thousand-word
document, and the BM25 formula adjusts its score accordingly using the ratio of
the document's length to the average document length in the collection.

In a multi-tenant retrieval system, it is important that each tenant's keyword
index is built only from that tenant's own documents. If every tenant's
documents were merged into one shared BM25 index, the inverse-document-frequency
statistics — which depend on how often a term appears across the whole
collection — would be skewed by other tenants' content, and a tenant's keyword
search could even surface passages belonging to a different tenant. Maintaining
one independent BM25 index per tenant keeps both the relevance scoring correct
and the tenants' data properly isolated from one another.
