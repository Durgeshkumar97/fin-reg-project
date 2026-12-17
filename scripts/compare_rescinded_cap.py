"""Compare retrieval on the main set for several caps on rescinded chunks in the top k (ADR-0013).

Run: uv run python scripts/compare_rescinded_cap.py [--caps none,2,1,0]
Retrieves each question's ranked candidates once, then applies each cap with the same function that
retrieve() uses, so the reranker runs once per question. Reports page hit@k, evidence hit@k, rescinded
chunks per question, and evidence hits for the cases that need a rescinded source. Main set only; the
held-out set is not used for tuning. No LLM calls.
"""
import argparse
import json

from fin_reg_copilot import config
from fin_reg_copilot.metrics import evidence_hit, retrieval_hit
from fin_reg_copilot.rag import RESCINDED, _limit_rescinded, retrieve


def parse_caps(text):
    """Turn 'none,2,1,0' into [None, 2, 1, 0]."""
    return [None if c.strip().lower() == "none" else int(c) for c in text.split(",")]


def main():
    """Print one row of retrieval metrics per cap."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--caps", default="none,2,1,0")
    args = parser.parse_args()
    caps = parse_caps(args.caps)

    path = config.ROOT / "tests" / "eval_cases.jsonl"
    cases = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    scored = [c for c in cases if c["sources"]]
    needs_rescinded = [c["id"] for c in scored if any(s["file"] in RESCINDED for s in c["sources"])]

    n_cand = max(config.TOP_K, config.RERANK_CANDIDATES)
    ranked = {c["id"]: retrieve(c["question"], k=n_cand, rescinded_cap=n_cand) for c in cases}

    print(f"Main set: {len(cases)} cases, {len(scored)} with sources; "
          f"cases citing a rescinded source: {needs_rescinded}\n")
    print(f"{'cap':<6}{'page hit':>10}{'evid hit':>10}{'resc/q':>8}  evidence hit on {needs_rescinded}")
    for cap in caps:
        top = {cid: _limit_rescinded(chunks, config.TOP_K, cap) for cid, chunks in ranked.items()}
        page = sum(retrieval_hit(c, top[c["id"]]) for c in scored)
        evid = sum(evidence_hit(c, top[c["id"]]) for c in scored)
        resc = sum(ch["source"] in RESCINDED for chunks in top.values() for ch in chunks) / len(cases)
        special = {cid: evidence_hit(next(c for c in scored if c["id"] == cid), top[cid])
                   for cid in needs_rescinded}
        label = "none" if cap is None else str(cap)
        print(f"{label:<6}{page:>6}/{len(scored):<3}{evid:>6}/{len(scored):<3}{resc:>8.2f}  {special}")


if __name__ == "__main__":
    main()
