"""Write a Markdown review sheet for re-sourcing proposals that have no decision yet.

Run: uv run python scripts/review_sheet.py [--proposals PATH]
For each undecided case: question, expected answer, old sources, each evidence quote with its
exact matches or most similar windows, and the most similar in-force windows to the question
itself (reworded text often matches the question better than the old quote).
Writes eval/resourcing/<cases>_review_sheet.md. No LLM calls; changes no case file.
"""
import argparse
import json
from pathlib import Path

from rank_bm25 import BM25Okapi
from resource_cases import OUT_DIR, in_force_files, text_windows

from fin_reg_copilot import config
from fin_reg_copilot.ingest import load_pages
from fin_reg_copilot.metrics import normalize
from fin_reg_copilot.rag import tokenize

TOP_N = 4


def short(name):
    """Short label for a source file name, e.g. master or intraday."""
    return name.split("_")[1]


def main():
    """Write the review sheet for undecided proposals."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--proposals", default=str(OUT_DIR / "eval_cases_proposals.jsonl"))
    args = parser.parse_args()

    path = Path(args.proposals).resolve()
    proposals = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    decisions = path.with_name(path.name.replace("_proposals", "_decisions"))
    done = set()
    if decisions.exists():
        done = {json.loads(line)["id"] for line in decisions.read_text().splitlines() if line.strip()}
    todo = [p for p in proposals if p["id"] not in done]

    files = in_force_files()
    pages = {(name, page): normalize(text)
             for name in files for page, text in load_pages(config.RAW_DIR / name)}
    windows = text_windows(pages)
    index = BM25Okapi([tokenize(text) for _, _, text in windows])

    lines = [f"# Re-sourcing review sheet: {len(todo)} undecided cases", ""]
    for p in todo:
        lines += [f"## #{p['id']} [{p['status']}]", "",
                  f"- **Q:** {p['question']}",
                  f"- **Expected:** {p['expected']}",
                  "- **Old sources:** " + ", ".join(f"{s['file']} p.{s['page']}" for s in p["old_sources"]),
                  ""]
        for k, q in enumerate(p["quotes"], 1):
            lines.append(f"**Quote {k}:** \"{q['quote']}\"")
            if q["exact"]:
                lines.append("- exact: " + ", ".join(f"{short(h['file'])} p.{h['page']}" for h in q["exact"]))
            for c in q["candidates"]:
                lines.append(f"- similar: {short(c['file'])} p.{c['page']} ({c['score']}): {c['text']}")
            lines.append("")
        scores = index.get_scores(tokenize(normalize(p["question"])))
        top = sorted(range(len(windows)), key=lambda i: scores[i], reverse=True)[:TOP_N]
        lines.append("**Similar to the question:**")
        for i in top:
            name, page, text = windows[i]
            lines.append(f"- {short(name)} p.{page} ({scores[i]:.2f}): {text}")
        lines += ["", "---", ""]

    out = path.with_name(path.name.replace("_proposals.jsonl", "_review_sheet.md"))
    out.write_text("\n".join(lines))
    print(f"{len(todo)} undecided cases written to {out.relative_to(config.ROOT)}")

if __name__ == "__main__":
    main()