"""Propose in-force sources for eval cases that cite rescinded documents.

Run: uv run python scripts/resource_cases.py [--cases tests/eval_cases.jsonl]
Searches every PDF marked in_force in sources.py. For each evidence quote: the pages that contain
it word for word, or, if none, the most similar text windows (BM25) to review by hand: the top
three overall plus the best window from each in-force PDF not already among them, so a short
circular is never crowded out by the Master Circular. Writes eval/resourcing/<stem>_proposals.jsonl
and changes no case file. No LLM calls.
"""
import argparse
import json
from collections import Counter
from pathlib import Path

from rank_bm25 import BM25Okapi

from fin_reg_copilot import config
from fin_reg_copilot.ingest import load_pages
from fin_reg_copilot.metrics import normalize
from fin_reg_copilot.rag import tokenize
from fin_reg_copilot.sources import SOURCES

WINDOW, STEP = 400, 200  # characters; overlapping windows so a match is not split at a boundary
TOP_N = 3
OUT_DIR = config.ROOT / "eval" / "resourcing"


def in_force_files():
    """Return the in-force PDF names from sources.py; stop if any is missing from data/raw."""
    files = sorted(name for name, src in SOURCES.items() if src["status"] == "in_force")
    missing = [name for name in files if not (config.RAW_DIR / name).exists()]
    if missing:
        raise SystemExit(f"In-force PDFs missing from {config.RAW_DIR}: {missing}")
    return files


def text_windows(pages):
    """Split each page into overlapping character windows; return (file, page, text) triples."""
    windows = []
    for (file, page), text in pages.items():
        for start in range(0, max(len(text) - WINDOW, 0) + 1, STEP):
            windows.append((file, page, text[start:start + WINDOW]))
    return windows


def propose(quote, pages, windows, index):
    """Exact in-force pages for a quote, or the most similar windows when there are none."""
    q = normalize(quote)
    exact = [{"file": file, "page": page} for (file, page), text in pages.items() if q in text]
    if exact:
        return exact, []
    scores = index.get_scores(tokenize(q))
    order = sorted(range(len(windows)), key=lambda i: scores[i], reverse=True)
    picked = order[:TOP_N]
    seen = {windows[i][0] for i in picked}
    all_files = {file for file, _, _ in windows}
    for i in order[TOP_N:]:
        if seen == all_files:
            break
        if windows[i][0] not in seen and scores[i] > 0:
            picked.append(i)
            seen.add(windows[i][0])
    return [], [{"file": windows[i][0], "page": windows[i][1], "score": round(float(scores[i]), 2),
                 "text": windows[i][2]} for i in picked]


def main():
    """Write re-sourcing proposals and print a summary."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", default=str(config.ROOT / "tests" / "eval_cases.jsonl"))
    args = parser.parse_args()
    cases_path = Path(args.cases)

    files = in_force_files()
    pages = {(name, page): normalize(text)
             for name in files for page, text in load_pages(config.RAW_DIR / name)}
    windows = text_windows(pages)
    index = BM25Okapi([tokenize(text) for _, _, text in windows])
    rescinded = {name for name, src in SOURCES.items() if src["status"] == "rescinded"}

    cases = [json.loads(line) for line in cases_path.read_text().splitlines() if line.strip()]
    proposals, by_status = [], {"exact": [], "partial": [], "none": []}
    exact_by_file = Counter()
    for case in cases:
        if not any(s["file"] in rescinded for s in case["sources"]):
            continue
        quotes = []
        for quote in case.get("evidence", []):
            exact, candidates = propose(quote, pages, windows, index)
            exact_by_file.update({hit["file"] for hit in exact})
            quotes.append({"quote": quote, "exact": exact, "candidates": candidates})
        found = sum(bool(q["exact"]) for q in quotes)
        status = "exact" if quotes and found == len(quotes) else ("partial" if found else "none")
        by_status[status].append(case["id"])
        proposals.append({"id": case["id"], "question": case["question"], "expected": case["expected"],
                          "old_sources": case["sources"], "status": status, "quotes": quotes})

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / f"{cases_path.stem}_proposals.jsonl"
    out.write_text("".join(json.dumps(p) + "\n" for p in proposals))

    print(f"Searched in-force PDFs: {files}")
    print(f"Cases citing a rescinded source: {len(proposals)} of {len(cases)}")
    for status, ids in by_status.items():
        print(f"  {status:<8} {len(ids):>3}  {ids}")
    print(f"Quotes with an exact match, by file: {dict(exact_by_file)}")
    print(f"Saved: {out.relative_to(config.ROOT)}")


if __name__ == "__main__":
    main()