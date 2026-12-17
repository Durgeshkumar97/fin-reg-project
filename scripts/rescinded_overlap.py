"""Measure how much of each rescinded chunk is carried over, word for word, into the in-force PDFs.

Run: uv run python scripts/rescinded_overlap.py [--cases tests/eval_cases.jsonl] [--shingle 8]
Containment of a rescinded chunk = share of its word shingles (runs of N consecutive tokens) that
appear anywhere in the in-force PDFs. Unlike comparing two chunks, this does not depend on where the
chunk boundaries fall or on the in-force twin reaching the same top k. Prints the distribution for
every rescinded chunk in the index and for the rescinded chunks that reach the top k of the main set
(the held-out set is not used for tuning). No LLM calls.
"""
import argparse
import json
from itertools import pairwise
from pathlib import Path

from fin_reg_copilot import config
from fin_reg_copilot.ingest import build_records, load_pages
from fin_reg_copilot.rag import retrieve, tokenize
from fin_reg_copilot.sources import SOURCES

BUCKETS = [0.0, 0.2, 0.4, 0.6, 0.8, 0.95, 1.01]


def shingles(text, n):
    """Return the set of n-token shingles of a text."""
    tokens = tokenize(text)
    return {tuple(tokens[i:i + n]) for i in range(max(len(tokens) - n + 1, 0))}


def histogram(values):
    """Count values per bucket and return printable lines."""
    lines = []
    for low, high in pairwise(BUCKETS):
        count = sum(low <= v < high for v in values)
        label = f"{low:.2f}-{min(high, 1.0):.2f}"
        lines.append(f"  {label}  {count:>4}  {'#' * min(count, 60)}")
    return lines


def main():
    """Print containment distributions for all rescinded chunks and for those in the top k."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", default=str(config.ROOT / "tests" / "eval_cases.jsonl"))
    parser.add_argument("--shingle", type=int, default=8)
    parser.add_argument("--list-below", type=float, default=None,
                        help="also list rescinded chunks with containment below this value")
    args = parser.parse_args()

    rescinded = {name for name, src in SOURCES.items() if src["status"] == "rescinded"}
    in_force = [name for name, src in SOURCES.items() if src["status"] == "in_force"]
    in_force_shingles = set()
    for name in in_force:
        for _, text in load_pages(config.RAW_DIR / name):
            in_force_shingles |= shingles(text, args.shingle)

    def containment(text):
        own = shingles(text, args.shingle)
        return len(own & in_force_shingles) / len(own) if own else 0.0

    scored = [(containment(rec["text"]), rec) for rec in build_records() if rec["source"] in rescinded]
    all_scores = [score for score, _ in scored]
    print(f"All rescinded chunks in the index: {len(all_scores)}")
    print("\n".join(histogram(all_scores)))
    if args.list_below is not None:
        for score, rec in sorted(scored, key=lambda x: x[0]):
            if score < args.list_below:
                snippet = " ".join(rec["text"].split())[:110]
                print(f"  {score:.2f}  {rec['source']} p.{rec['page']}: {snippet}")

    cases = [json.loads(line) for line in Path(args.cases).read_text().splitlines() if line.strip()]
    top_scores = []
    for case in cases:
        for c in retrieve(case["question"]):
            if c["source"] in rescinded:
                top_scores.append(containment(c["text"]))
    print(f"\nRescinded chunks in the top k of the main set: {len(top_scores)}")
    print("\n".join(histogram(top_scores)))


if __name__ == "__main__":
    main()
