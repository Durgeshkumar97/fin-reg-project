"""Propose Master Circular sources for eval cases that cite rescinded documents.

Run: uv run python scripts/resource_cases.py [--cases tests/eval_cases.jsonl]
For each evidence quote: the Master Circular pages that contain it word for word, or, if none, the
three most similar text windows (BM25) to review by hand. Writes eval/resourcing/<stem>_proposals.jsonl
and changes no case file. No LLM calls.
"""
import argparse
import json
from pathlib import Path

from rank_bm25 import BM25Okapi

from fin_reg_copilot import config
from fin_reg_copilot.ingest import load_pages
from fin_reg_copilot.metrics import normalize
from fin_reg_copilot.rag import tokenize
from fin_reg_copilot.sources import SOURCES

TARGET = "mf_master_circular_mar2026.pdf"
WINDOW, STEP = 400, 200  # characters; overlapping windows so a match is not split at a boundary
OUT_DIR = config.ROOT / "eval" / "resourcing"


def text_windows(pages):
    """Split each page into overlapping character windows; return (page, text) pairs."""
    windows = []
    for page, text in pages.items():
        for start in range(0, max(len(text) - WINDOW, 0) + 1, STEP):
            windows.append((page, text[start:start + WINDOW]))
    return windows


def propose(quote, pages, windows, index, n=3):
    """Exact Master Circular pages for a quote, or the n most similar windows when there are none."""
    q = normalize(quote)
    exact = [page for page, text in pages.items() if q in text]
    if exact:
        return exact, []
    scores = index.get_scores(tokenize(q))
    top = sorted(range(len(windows)), key=lambda i: scores[i], reverse=True)[:n]
    return [], [{"page": windows[i][0], "score": round(float(scores[i]), 2), "text": windows[i][1]}
                for i in top]


def main():
    """Write re-sourcing proposals and print a summary."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", default=str(config.ROOT / "tests" / "eval_cases.jsonl"))
    args = parser.parse_args()
    cases_path = Path(args.cases)

    pages = {p: normalize(t) for p, t in load_pages(config.RAW_DIR / TARGET)}
    windows = text_windows(pages)
    index = BM25Okapi([tokenize(text) for _, text in windows])
    rescinded = {name for name, src in SOURCES.items() if src["status"] == "rescinded"}

    cases = [json.loads(line) for line in cases_path.read_text().splitlines() if line.strip()]
    proposals, by_status = [], {"exact": [], "partial": [], "none": []}
    for case in cases:
        if not any(s["file"] in rescinded for s in case["sources"]):
            continue
        quotes = []
        for quote in case.get("evidence", []):
            exact, candidates = propose(quote, pages, windows, index)
            quotes.append({"quote": quote, "exact_pages": exact, "candidates": candidates})
        found = sum(bool(q["exact_pages"]) for q in quotes)
        status = "exact" if quotes and found == len(quotes) else ("partial" if found else "none")
        by_status[status].append(case["id"])
        proposals.append({"id": case["id"], "question": case["question"], "expected": case["expected"],
                          "old_sources": case["sources"], "status": status, "quotes": quotes})

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / f"{cases_path.stem}_proposals.jsonl"
    out.write_text("".join(json.dumps(p) + "\n" for p in proposals))

    print(f"Cases citing a rescinded source: {len(proposals)} of {len(cases)}")
    for status, ids in by_status.items():
        print(f"  {status:<8} {len(ids):>3}  {ids}")
    print(f"Saved: {out.relative_to(config.ROOT)}")


if __name__ == "__main__":
    main()