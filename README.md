# Multi-Tenant Hybrid RAG Platform

A production-shaped Retrieval-Augmented Generation platform: register a tenant,
upload documents, ask questions, and get grounded, citation-backed answers —
with every tenant's data fully isolated, retrieval quality driven by a hybrid
BM25 + dense-embedding pipeline fused with Reciprocal Rank Fusion and reranked,
answer quality guarded by a self-correcting LangGraph CRAG loop, every request
traced end-to-end in Langfuse, and the whole pipeline measured against a RAGAS
evaluation suite.

## Architecture

```
React + Vite (frontend)
   │  JWT (Bearer), tenant-scoped
   ▼
FastAPI (backend)
   ├── /auth        register tenant + user, login   → JWT carries {sub, tenant_id}
   ├── /documents   ingest / list / delete            (every query WHERE tenant_id = …)
   └── /query       → LangGraph CRAG pipeline
                        retrieve  (hybrid: BM25 ⊕ pgvector, RRF-fused, tenant-scoped)
                          → grade_relevance   (Claude Haiku 4.5)
                            → generate         (Claude Haiku 4.5, cited passages)
                              → grade_hallucination (Claude Haiku 4.5)
                                → grounded answer + citations + grounding badge
                                  (or: rewrite/web-search retry, or refuse)
Postgres + pgvector   chunks(tenant_id, text, embedding vector(3072), …)
Langfuse              full trace per request: retrieve → grade → generate → grade
```

### Why these choices

- **Tenancy via `tenant_id` row-filtering**: every tenant's rows live in shared
  tables, and a single dependency (`get_current_user`) resolves the caller's
  identity *and* tenant from their JWT — every downstream query inherits the
  correct `tenant_id` from one chokepoint, so isolation is structural rather
  than a convention every endpoint has to remember.
- **Per-tenant BM25 indexes**: a shared keyword index across tenants would skew
  each tenant's term-frequency statistics with other tenants' vocabulary (and
  risk leaking results across tenants); this platform keeps one independent
  BM25 index per tenant.
- **3072-dimensional embeddings (`text-embedding-3-large`) over pgvector's
  2000-dim index cap**: embeddings are stored at full precision in a
  `vector(3072)` column, but the HNSW approximate-nearest-neighbor index is
  built on a `halfvec(3072)` cast of that column (requires pgvector ≥ 0.7),
  bringing the indexed width back under the limit with negligible loss to
  ranking quality. See [core/db.py](backend/app/core/db.py) and
  [services/hybrid_retriever.py](backend/app/services/hybrid_retriever.py).
- **Hybrid retrieval, RRF-fused, then reranked**: BM25 (exact keyword matches —
  identifiers, acronyms, rare terms) and pgvector cosine search (semantic
  matches) run independently, are fused with Reciprocal Rank Fusion (k=60), and
  the fused candidates are reranked by a cross-encoder (Cohere `rerank-v3.5`,
  with a local FlashRank fallback) before reaching the LLM.
- **LangGraph CRAG loop**: a relevance grader checks retrieved passages before
  generation (routing to query rewriting or web search if too few are
  relevant), and a hallucination grader checks the generated answer afterward
  (routing to a stricter regeneration retry, bounded by a retry counter, or to
  an explicit refusal once the budget is exhausted). No checkpointer is
  attached — each `/query` call is a single, stateless invocation, and skipping
  the checkpointer avoids file-locking contention across concurrent
  multi-tenant requests. See [graph/graph.py](backend/app/graph/graph.py).
- **Langfuse tracing**: a `CallbackHandler` is attached to every graph
  invocation (`config={"callbacks": [...], "metadata": {"tenant_id": …}}`), so
  the full retrieve → grade → generate → grade chain shows up as one trace,
  tagged by tenant, with per-step latency and token counts.

## Project layout

```
backend/    FastAPI app — core/ (config, db, security, observability), models/
            (ORM + schemas), routers/ (auth, documents, query), services/
            (chunker, embedder, hybrid_retriever, reranker), graph/ (CRAG)
frontend/   React + Vite + TypeScript — auth, document upload, search,
            grounding badge, citations
evals/      RAGAS evaluation harness — seed corpus, QA dataset, run_eval.py
docker-compose.yml   postgres (pgvector) + langfuse + backend + frontend
DEPLOYMENT.md        local Docker Compose + cloud deploy guide
```

## Running locally

```bash
cp backend/.env.example backend/.env   # fill in your API keys
docker compose up --build
```

- App:      http://localhost:3000
- API docs: http://localhost:8000/docs
- Langfuse: http://localhost:3001

See [DEPLOYMENT.md](DEPLOYMENT.md) for the full setup walkthrough, including
cloud deployment notes for managed Postgres + Railway/Fly/Render.

## Evaluation (RAGAS)

[evals/run_eval.py](evals/run_eval.py) seeds a dedicated eval tenant with a
corpus of original technical documents covering this platform's own concepts
(RAG fundamentals, hybrid search & RRF, BM25, embeddings & pgvector, reranking,
CRAG, multi-tenancy, observability), runs a 20-question dataset spanning
factual, multi-hop, edge-case, and out-of-scope categories
([evals/data/eval_dataset.json](evals/data/eval_dataset.json)) against `/query`,
and scores the results with RAGAS (`gpt-4o-mini` judge,
`text-embedding-3-large` judge embeddings).

Target — **Faithfulness, Answer Relevancy, and Context Precision must all clear
0.85** (Context Recall is reported alongside but does not gate the run):

```bash
cd evals
pip install -r requirements.txt   # separate env — see requirements.txt notes
python run_eval.py
```

| Metric             | Score | Target | Status |
|--------------------|-------|--------|--------|
| Faithfulness       |  TBD  |  0.85  |  TBD   |
| Answer Relevancy   |  TBD  |  0.85  |  TBD   |
| Context Precision  |  TBD  |  0.85  |  TBD   |
| Context Recall     |  TBD  |  0.70  |  TBD   |

*(Run `python evals/run_eval.py` against a live deployment and replace this
table with the contents of `evals/results/results_vN.json`.)*

The harness includes a tuning loop: when a gating metric falls short, it
diagnoses the lowest-scoring one and applies the matching fix — narrowing or
widening `top_k` (which drives the reranker's `top_n` directly, no restart
needed) for Context Precision / Answer Relevancy, or patching the generation
prompt for stricter grounding (restart required) for Faithfulness — then
re-runs and reports the before/after comparison.
