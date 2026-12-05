"""Compare retrieval with and without rerankers on the eval set. No LLM calls.

Run: uv run python scripts/compare_rerankers.py
First run downloads each reranker model into data/models (about 1.4 GB in total).
"""
import json
import time

from fin_reg_copilot import config, rag
from fin_reg_copilot.metrics import evidence_hit, retrieval_hit

MODELS = [
    "",  # no reranker: plain vector search (current pipeline)
    "Xenova/ms-marco-MiniLM-L-6-v2",
    "Xenova/ms-marco-MiniLM-L-12-v2",
    "jinaai/jina-reranker-v1-tiny-en",
    "BAAI/bge-reranker-base",
]


def main():
    """Print evidence hit@k, page hit@k and speed for each reranker option."""
    cases = [json.loads(line) for line in (config.ROOT / "tests" / "eval_cases.jsonl").read_text().splitlines()
             if line.strip()]
    scored = [c for c in cases if c["sources"]]
    n = len(scored)
    print(f"{n} scored cases, top_k={config.TOP_K}, candidates={config.RERANK_CANDIDATES}\n")
    print(f"{'reranker':<34}{'evid@k':>8}{'hit@k':>8}{'s/query':>9}  evidence misses")

    for model in MODELS:
        rag.retrieve("warm-up query", rerank_model=model)  # load the model before timing
        start = time.perf_counter()
        evid_misses, page_misses = [], []
        for c in scored:
            chunks = rag.retrieve(c["question"], rerank_model=model)
            if not evidence_hit(c, chunks):
                evid_misses.append(c["id"])
            if not retrieval_hit(c, chunks):
                page_misses.append(c["id"])
        per_query = (time.perf_counter() - start) / n
        name = model or "(none: vector search only)"
        evid = f"{n - len(evid_misses)}/{n}"
        hit = f"{n - len(page_misses)}/{n}"
        print(f"{name:<34}{evid:>8}{hit:>8}{per_query:>9.2f}  {evid_misses}")


if __name__ == "__main__":
    main()