#!/usr/bin/env python3
"""
run_eval.py — RAGAS evaluation of the multi-tenant hybrid RAG platform.

Prerequisites:
  1. The backend is running:
       cd backend && uvicorn app.main:app --reload
  2. OPENAI_API_KEY is set (RAGAS uses it as the LLM judge + embeddings)

Usage:
  python evals/run_eval.py
  python evals/run_eval.py --url http://localhost:8000 --top-k 5
  python evals/run_eval.py --skip-fix          # baseline only, no auto-fix

Ported from m2-day6-rag-evals/scripts/run_eval.py, adapted to:
  - the new tenant-scoped /auth and /query API ("tenant_slug:email" login convention)
  - QueryResponse.sources[].full_text, which exposes complete retrieved-chunk text
    directly (the old harness needed a separate /rag/search call for that)
  - the project's explicit bar: Faithfulness, Context Precision and Answer
    Relevancy must all clear 0.85 (Context Recall is reported, not gating)
"""
import argparse
import json
import math
import os
import sys
from datetime import datetime
from pathlib import Path

import httpx

# ── Paths ──────────────────────────────────────────────────────────────────────
ROOT        = Path(__file__).resolve().parent
DATA_DIR    = ROOT / "data"
CORPUS_DIR  = DATA_DIR / "corpus"
RESULTS_DIR = ROOT / "results"
BACKEND_DIR = ROOT.parent / "backend"
BACKEND_ENV = BACKEND_DIR / ".env"

# ── Constants ──────────────────────────────────────────────────────────────────
DEFAULT_URL = "http://localhost:8000"
EVAL_TENANT_NAME = "Ragas Eval Co"
EVAL_TENANT_SLUG = "ragas-eval"
EVAL_EMAIL       = "eval@ragas-eval.com"
EVAL_PASS        = "ragas-eval-password-42"

# The user's bar: faithfulness, context precision and answer relevancy must all
# clear 0.85. Context recall is reported alongside but does not gate the run.
TARGETS = {
    "Faithfulness":      0.85,
    "Answer Relevancy":  0.85,
    "Context Precision": 0.85,
    "Context Recall":    0.70,
}
GATING_METRICS = ["Faithfulness", "Answer Relevancy", "Context Precision"]

RAGAS_METRIC_KEYS = {
    "Faithfulness":      "faithfulness",
    "Answer Relevancy":  "answer_relevancy",
    "Context Precision": "context_precision",
    "Context Recall":    "context_recall",
}

# RAGAS's metrics assume the system is *trying* to substantively answer using
# the context. For out_of_scope questions the correct behaviour is a refusal —
# which RAGAS systematically scores as low Faithfulness/Answer-Relevancy/
# Context-Precision (a refusal doesn't reverse-generate a similar question, and
# "the corpus has nothing about X" isn't a claim the retrieved chunks support).
# So: judge in-scope questions with RAGAS (the metrics that mean something for
# substantive answers), and out-of-scope questions with a plain refusal check
# (the property that actually matters for them). This also halves judge-LLM
# sample count (15 vs 20), cutting token spend rather than adding to it.
REFUSAL_PHRASES = [
    "don't have", "do not have", "doesn't contain", "does not contain",
    "no information", "not contain", "cannot find", "can't find",
    "couldn't find", "could not find", "not in the", "outside the scope",
    "not covered", "i don't know", "i do not know", "unable to answer",
    "not able to answer", "knowledge base does not", "no relevant",
]


def is_refusal(answer: str) -> bool:
    """Heuristic: does the answer decline rather than fabricate a substantive reply?"""
    a = answer.lower()
    return any(phrase in a for phrase in REFUSAL_PHRASES)


def score_refusals(qa_pairs: list[dict], answers: list[str]) -> dict:
    """For out_of_scope questions, the only thing that matters is: did it refuse?"""
    flags = [is_refusal(ans) for ans in answers]
    rate  = round(sum(flags) / len(flags), 4) if flags else 0.0
    return {
        "refusal_rate": rate,
        "total":        len(flags),
        "refused":      sum(flags),
        "details": [
            {"id": pair["id"], "question": pair["question"], "refused": flag}
            for pair, flag in zip(qa_pairs, flags)
        ],
    }


def split_by_scope(
    qa_pairs: list[dict], answers: list[str], contexts: list[list[str]]
) -> tuple[tuple, tuple]:
    """Partition (pairs, answers, contexts) into (in_scope, out_of_scope) groups."""
    in_scope:  list[tuple] = []
    oos:       list[tuple] = []
    for pair, ans, ctx in zip(qa_pairs, answers, contexts):
        (oos if pair["category"] == "out_of_scope" else in_scope).append((pair, ans, ctx))

    def _unzip(rows):
        if not rows:
            return [], [], []
        p, a, c = zip(*rows)
        return list(p), list(a), list(c)

    return _unzip(in_scope), _unzip(oos)


# ── Environment ────────────────────────────────────────────────────────────────

def load_env() -> None:
    """Load .env from the backend first, then a local fallback."""
    env_file = BACKEND_ENV if BACKEND_ENV.exists() else ROOT / ".env"
    if not env_file.exists():
        return
    for raw in env_file.read_text().splitlines():
        line = raw.strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, val = line.partition("=")
            os.environ.setdefault(key.strip(), val.strip())


# ── Auth + corpus seeding ──────────────────────────────────────────────────────

def get_token(client: httpx.Client, base_url: str) -> str:
    """Register the eval tenant (ignore 400 if it already exists), then log in."""
    reg = client.post(
        f"{base_url}/auth/register",
        json={
            "tenant_name": EVAL_TENANT_NAME,
            "tenant_slug": EVAL_TENANT_SLUG,
            "email": EVAL_EMAIL,
            "password": EVAL_PASS,
        },
    )
    if reg.status_code == 201:
        return reg.json()["access_token"]

    login = client.post(
        f"{base_url}/auth/login",
        data={"username": f"{EVAL_TENANT_SLUG}:{EVAL_EMAIL}", "password": EVAL_PASS},
    )
    login.raise_for_status()
    return login.json()["access_token"]


def seed_corpus(client: httpx.Client, base_url: str, headers: dict) -> None:
    """Ingest the corpus markdown files into the eval tenant, unless already present."""
    existing = client.get(f"{base_url}/documents", headers=headers, timeout=30.0)
    existing.raise_for_status()
    docs = existing.json()
    if docs:
        print(f"  Corpus already ingested ({len(docs)} documents, "
              f"{sum(d['chunks'] for d in docs)} chunks) — skipping.")
        return

    files = sorted(CORPUS_DIR.glob("*.md"))
    if not files:
        print(f"  ERROR: no corpus files found in {CORPUS_DIR}")
        sys.exit(1)

    print(f"  Ingesting {len(files)} corpus documents ...")
    for f in files:
        resp = client.post(
            f"{base_url}/documents/ingest",
            json={"text": f.read_text(encoding="utf-8"), "source_file": f.name},
            headers=headers,
            timeout=120.0,
        )
        resp.raise_for_status()
        body = resp.json()
        print(f"    {f.name}: {body['chunks_stored']} chunks, {body['tokens_embedded']} tokens")


# ── API calls ──────────────────────────────────────────────────────────────────

def call_query(
    client: httpx.Client,
    base_url: str,
    headers: dict,
    question: str,
    top_k: int,
) -> tuple[str, list[str]]:
    """
    Call /query for the answer. QueryResponse.sources[].full_text carries the
    complete retrieved-chunk text, so a single call yields both the answer and
    the contexts RAGAS needs (no separate search call required).
    """
    resp = client.post(
        f"{base_url}/query",
        json={"question": question, "top_k": top_k},
        headers=headers,
        timeout=120.0,
    )
    resp.raise_for_status()
    body = resp.json()
    answer = body["answer"]
    contexts = [s["full_text"] for s in body["sources"]]
    return answer, contexts if contexts else [""]


def collect_responses(
    qa_pairs: list[dict],
    base_url: str,
    headers: dict,
    top_k: int,
    label: str = "run",
) -> tuple[list[str], list[list[str]]]:
    """Call /query for every QA pair. Returns (answers, contexts)."""
    answers:  list[str]       = []
    contexts: list[list[str]] = []

    print(f"\n[{label}] Querying {base_url} for {len(qa_pairs)} questions (top_k={top_k}) ...")
    with httpx.Client() as client:
        for i, pair in enumerate(qa_pairs, 1):
            q = pair["question"]
            print(f"  [{i:02d}/{len(qa_pairs)}] {q[:65]}", end="", flush=True)
            try:
                answer, ctx = call_query(client, base_url, headers, q, top_k)
                answers.append(answer)
                contexts.append(ctx)
                tag = "(OOS)" if pair["category"] == "out_of_scope" else f"({len(ctx)}c)"
                print(f" {tag}")
            except httpx.HTTPStatusError as exc:
                print(f" HTTP {exc.response.status_code}")
                answers.append("Error retrieving answer.")
                contexts.append([""])
            except Exception as exc:
                print(f" ERR: {exc}")
                answers.append("Error retrieving answer.")
                contexts.append([""])

    return answers, contexts


# ── Ragas evaluation ───────────────────────────────────────────────────────────

def run_ragas_eval(
    qa_pairs: list[dict],
    answers:  list[str],
    contexts: list[list[str]],
) -> dict[str, float]:
    """Build a Ragas EvaluationDataset and run the four standard metrics."""
    print("\nRunning Ragas evaluation (LLM judge calls OpenAI) ...")

    import warnings
    warnings.filterwarnings("ignore", category=DeprecationWarning)

    # ── ragas 0.4.x API ────────────────────────────────────────────────────
    from openai import OpenAI
    from ragas import EvaluationDataset, SingleTurnSample, evaluate
    from ragas.metrics._faithfulness import faithfulness
    from ragas.metrics._answer_relevance import answer_relevancy
    from ragas.metrics._context_precision import context_precision
    from ragas.metrics._context_recall import context_recall
    from ragas.llms import llm_factory
    from langchain_openai import OpenAIEmbeddings

    api_key = os.environ["OPENAI_API_KEY"]
    oai_client = OpenAI(api_key=api_key)
    llm = llm_factory("gpt-4o-mini", client=oai_client)
    emb = OpenAIEmbeddings(api_key=api_key, model="text-embedding-3-large")

    samples = [
        SingleTurnSample(
            user_input=pair["question"],
            response=answer,
            retrieved_contexts=ctx,
            reference=pair["ground_truth"],
        )
        for pair, answer, ctx in zip(qa_pairs, answers, contexts)
    ]
    dataset = EvaluationDataset(samples=samples)
    result  = evaluate(
        dataset=dataset,
        metrics=[faithfulness, answer_relevancy, context_precision, context_recall],
        llm=llm,
        embeddings=emb,
        show_progress=True,
    )

    raw = {
        "Faithfulness":      result[RAGAS_METRIC_KEYS["Faithfulness"]],
        "Answer Relevancy":  result[RAGAS_METRIC_KEYS["Answer Relevancy"]],
        "Context Precision": result[RAGAS_METRIC_KEYS["Context Precision"]],
        "Context Recall":    result[RAGAS_METRIC_KEYS["Context Recall"]],
    }

    def _mean(v):
        vals = [float(x) for x in (v if isinstance(v, list) else [v]) if not math.isnan(float(x))]
        return round(sum(vals) / len(vals), 4) if vals else 0.0

    return {k: _mean(v) for k, v in raw.items()}


# ── Pretty printing ────────────────────────────────────────────────────────────

def _status(score: float, target: float) -> str:
    if score >= target:
        return "OK"
    if score >= target * 0.95:
        return "BELOW"
    return "FAILING"


def print_table(scores: dict[str, float], title: str = "") -> None:
    if title:
        print(f"\n{'='*58}")
        print(f"  {title}")
        print("=" * 58)
    print(f"\n{'Metric':<22}  {'Score':>7}  {'Target':>7}  Status")
    print("-" * 52)
    for metric, target in TARGETS.items():
        score = scores.get(metric, 0.0)
        gating = "" if metric in GATING_METRICS else "  (reported only)"
        print(f"{metric:<22}  {score:>7.2f}  {target:>7.2f}  {_status(score, target)}{gating}")
    print()


def print_refusal_table(refusal: dict, title: str = "") -> None:
    if title:
        print(f"\n{'='*58}")
        print(f"  {title}")
        print("=" * 58)
    rate = refusal["refusal_rate"]
    status = "OK" if rate >= 0.8 else "FAILING"
    print(f"\nRefused {refusal['refused']}/{refusal['total']} out-of-scope questions "
          f"(rate {rate:.2f}, target >= 0.80)  Status: {status}")
    for d in refusal["details"]:
        mark = "refused" if d["refused"] else "ANSWERED (should have refused)"
        print(f"  [{d['id']}] {mark:<32} {d['question'][:60]}")
    print()


def print_comparison(before: dict[str, float], after: dict[str, float]) -> None:
    print(f"\n{'='*68}")
    print("  Before / After Comparison")
    print("=" * 68)
    print(f"\n{'Metric':<22}  {'Before':>7}  {'After':>7}  {'Delta':>7}  {'Target':>7}  Status")
    print("-" * 68)
    for metric, target in TARGETS.items():
        b = before.get(metric, 0.0)
        a = after.get(metric, 0.0)
        d = a - b
        delta_str = f"+{d:.2f}" if d >= 0 else f"{d:.2f}"
        print(f"{metric:<22}  {b:>7.2f}  {a:>7.2f}  {delta_str:>7}  {target:>7.2f}  {_status(a, target)}")
    print()


# ── Diagnostic fix ─────────────────────────────────────────────────────────────

def diagnose_lowest(scores: dict[str, float]) -> str:
    """Return the gating metric furthest below its target (relative to target)."""
    return min(GATING_METRICS, key=lambda k: scores[k] / TARGETS[k])


def apply_fix(lowest: str, current_top_k: int) -> dict:
    """
    Apply the appropriate fix from the diagnostic guide and return a config
    dict describing what changed for the second run.

    Context Precision / Answer Relevancy are tuned purely via the per-request
    `top_k`, which now drives the reranker's `top_n` directly (see
    backend/app/graph/nodes.py::retrieve_node) — no server restart needed.
    Faithfulness requires patching the generation prompt, which does.
    """
    print(f"\n{'-'*58}")
    print(f"DIAGNOSIS: Lowest gating metric -> {lowest}")
    print(f"{'-'*58}")

    if lowest == "Context Precision":
        new_top_k = max(3, current_top_k - 2)
        print(f"FIX: Context Precision low -> reducing top_k {current_top_k} -> {new_top_k}")
        print("     Fewer, more precise chunks reaching the LLM improves precision.")
        return {"top_k": new_top_k, "fix": f"reduced top_k to {new_top_k} (context precision)", "restart": False}

    if lowest == "Faithfulness":
        print("FIX: Faithfulness low -> patching the generation system prompt for stricter grounding")
        patched = _patch_system_prompt()
        if patched:
            print("  Server restart required: re-launch uvicorn to pick up the change.")
        return {"top_k": current_top_k, "fix": "patched generation system prompt (faithfulness)", "restart": patched}

    # Answer Relevancy
    new_top_k = min(15, current_top_k + 5)
    print(f"FIX: {lowest} low -> widening retrieval top_k {current_top_k} -> {new_top_k}")
    print("     A wider context window gives the model more relevant material to draw on.")
    return {"top_k": new_top_k, "fix": f"increased top_k to {new_top_k} ({lowest.lower()})", "restart": False}


def _patch_system_prompt() -> bool:
    """
    Add stricter 'do not add information beyond the passages' lines to the
    generate_node system prompt in app/graph/nodes.py. This is the precise
    fix for Faithfulness — it stops the LLM from padding answers with details
    that are not present in the retrieved context.
    """
    nodes_file = BACKEND_DIR / "app" / "graph" / "nodes.py"
    if not nodes_file.exists():
        print(f"  Cannot find {nodes_file} — skipping auto-patch")
        return False

    source = nodes_file.read_text(encoding="utf-8")

    old_fragment = (
        '"Cite sources by their bracketed number, e.g. [1], when you use them. "\n'
        '        "If the passages don\'t contain the answer, say so plainly."'
    )
    new_fragment = (
        '"Do not include information that is not present in the passages, and do not '
        'infer or extrapolate beyond what they explicitly state. "\n'
        '        "Cite sources by their bracketed number, e.g. [1], when you use them. "\n'
        '        "If the passages don\'t contain the answer, say so plainly."'
    )

    if old_fragment in source:
        nodes_file.write_text(source.replace(old_fragment, new_fragment, 1), encoding="utf-8")
        print(f"  Patched: {nodes_file.relative_to(BACKEND_DIR.parent)}")
        return True

    print(f"  Expected prompt fragment not found — check {nodes_file.name} manually")
    return False


# ── Result persistence ─────────────────────────────────────────────────────────

def save_results(
    scores_v1:  dict[str, float],
    top_k_v1:   int,
    scores_v2:  dict[str, float] | None = None,
    fix_info:   dict | None = None,
    refusal_v1: dict | None = None,
    refusal_v2: dict | None = None,
) -> Path:
    RESULTS_DIR.mkdir(exist_ok=True)
    n = len(list(RESULTS_DIR.glob("results_v*.json"))) + 1
    payload: dict = {
        "date": datetime.now().isoformat(),
        "pipeline_config": {
            "top_k":            top_k_v1,
            "hybrid_candidates": os.environ.get("HYBRID_CANDIDATES", "50"),
            "rerank_model":     "cohere-rerank-v3.5 / flashrank-fallback",
            "embedding_model":  "text-embedding-3-large (3072d)",
            "generation_model": "claude-haiku-4-5",
            "judge_llm":        "gpt-4o-mini",
            "judge_embeddings": "text-embedding-3-large",
        },
        "scores": {k: round(v, 4) for k, v in scores_v1.items()},
        "gating_metrics": GATING_METRICS,
        "targets": TARGETS,
    }
    if scores_v2:
        payload["scores_after_fix"] = {k: round(v, 4) for k, v in scores_v2.items()}
    if fix_info:
        payload["fix_applied"] = fix_info
    if refusal_v1:
        payload["out_of_scope_refusal"] = {
            "rate": refusal_v1["refusal_rate"], "refused": refusal_v1["refused"], "total": refusal_v1["total"],
        }
    if refusal_v2:
        payload["out_of_scope_refusal_after_fix"] = {
            "rate": refusal_v2["refusal_rate"], "refused": refusal_v2["refused"], "total": refusal_v2["total"],
        }

    out = RESULTS_DIR / f"results_v{n}.json"
    out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"Results saved -> {out.relative_to(ROOT.parent)}")
    return out


# ── Entry point ────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(description="RAGAS eval for the multi-tenant hybrid RAG platform")
    parser.add_argument("--url",      default=DEFAULT_URL,    help="Backend base URL")
    parser.add_argument("--top-k",    type=int, default=5,    help="top_k for the baseline run")
    parser.add_argument("--skip-fix", action="store_true",    help="Print baseline table only, skip fix")
    args = parser.parse_args()

    load_env()

    if not os.environ.get("OPENAI_API_KEY"):
        print("ERROR: OPENAI_API_KEY is not set.")
        print("  Set it in the environment or in backend/.env")
        sys.exit(1)

    dataset_path = DATA_DIR / "eval_dataset.json"
    if not dataset_path.exists():
        print(f"ERROR: Dataset not found at {dataset_path}")
        sys.exit(1)

    qa_pairs: list[dict] = json.loads(dataset_path.read_text(encoding="utf-8"))
    print(f"Loaded {len(qa_pairs)} QA pairs  "
          f"[factual: {sum(1 for p in qa_pairs if p['category']=='factual')}, "
          f"multi_hop: {sum(1 for p in qa_pairs if p['category']=='multi_hop')}, "
          f"edge_case: {sum(1 for p in qa_pairs if p['category']=='edge_case')}, "
          f"out_of_scope: {sum(1 for p in qa_pairs if p['category']=='out_of_scope')}]")

    print(f"\nAuthenticating as eval tenant '{EVAL_TENANT_SLUG}' ...")
    try:
        with httpx.Client() as client:
            token = get_token(client, args.url)
            headers = {"Authorization": f"Bearer {token}"}
            print("  Authenticated. Seeding corpus ...")
            seed_corpus(client, args.url, headers)
    except httpx.ConnectError:
        print(f"\nERROR: Cannot connect to {args.url}")
        print("Make sure the backend is running:")
        print("  cd backend && uvicorn app.main:app --reload")
        sys.exit(1)

    # ── Baseline run ───────────────────────────────────────────────────────────
    answers_v1, contexts_v1 = collect_responses(
        qa_pairs, args.url, headers, top_k=args.top_k, label="baseline"
    )

    (in_pairs_v1, in_answers_v1, in_contexts_v1), (oos_pairs_v1, oos_answers_v1, _) = \
        split_by_scope(qa_pairs, answers_v1, contexts_v1)

    print(f"\nJudging {len(in_pairs_v1)} in-scope answers with Ragas "
          f"(factual/multi_hop/edge_case — substantive-answer metrics) ...")
    scores_v1 = run_ragas_eval(in_pairs_v1, in_answers_v1, in_contexts_v1)
    print_table(scores_v1, title="BASELINE RESULTS — in-scope questions (RAGAS)")

    refusal_v1 = score_refusals(oos_pairs_v1, oos_answers_v1)
    print_refusal_table(refusal_v1, title="BASELINE — out-of-scope questions (refusal check)")

    if args.skip_fix:
        save_results(scores_v1, args.top_k, refusal_v1=refusal_v1)
        return

    if all(scores_v1[m] >= TARGETS[m] for m in GATING_METRICS):
        print("All gating metrics (Faithfulness, Answer Relevancy, Context Precision) "
              "already clear 0.85 — no tuning needed.")
        save_results(scores_v1, args.top_k, refusal_v1=refusal_v1)
        return

    # ── Diagnose + fix ─────────────────────────────────────────────────────────
    lowest  = diagnose_lowest(scores_v1)
    fix_cfg = apply_fix(lowest, args.top_k)
    fixed_top_k = fix_cfg["top_k"]

    if fix_cfg.get("restart"):
        print("\nPress Enter after restarting the server to continue with the re-run,")
        print("or Ctrl+C to save baseline results only.")
        try:
            input()
        except KeyboardInterrupt:
            print("\nSaving baseline results and exiting.")
            save_results(scores_v1, args.top_k, fix_info=fix_cfg, refusal_v1=refusal_v1)
            return

    # ── Re-run after fix ───────────────────────────────────────────────────────
    answers_v2, contexts_v2 = collect_responses(
        qa_pairs, args.url, headers, top_k=fixed_top_k, label="after-fix"
    )
    (in_pairs_v2, in_answers_v2, in_contexts_v2), (oos_pairs_v2, oos_answers_v2, _) = \
        split_by_scope(qa_pairs, answers_v2, contexts_v2)

    scores_v2 = run_ragas_eval(in_pairs_v2, in_answers_v2, in_contexts_v2)
    refusal_v2 = score_refusals(oos_pairs_v2, oos_answers_v2)

    print_comparison(scores_v1, scores_v2)
    print_refusal_table(refusal_v2, title="AFTER-FIX — out-of-scope questions (refusal check)")

    delta = scores_v2[lowest] - scores_v1[lowest]
    improved = delta > 0.01
    arrow = f"+{delta:.2f} IMPROVED" if improved else f"{delta:+.2f} NO CHANGE"
    print(f"Fix outcome for {lowest}: {arrow}")

    if all(scores_v2[m] >= TARGETS[m] for m in GATING_METRICS):
        print("\nAll gating metrics now clear 0.85.")
    else:
        still_low = [m for m in GATING_METRICS if scores_v2[m] < TARGETS[m]]
        print(f"\nStill below target: {', '.join(still_low)} — re-run with further tuning.")

    save_results(scores_v1, args.top_k, scores_v2, fix_cfg, refusal_v1, refusal_v2)


if __name__ == "__main__":
    main()
