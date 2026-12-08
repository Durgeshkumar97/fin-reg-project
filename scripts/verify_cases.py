"""Check eval cases against the source PDF pages, one by one.

Run: uv run python scripts/verify_cases.py [start_id] [end_id] [--cases PATH]
Keys: y = expected answer is correct, n = wrong (marks NEEDS FIX), s = skip, q = quit.
Progress is saved after every answer.
"""
import argparse
import json
from pathlib import Path

from pypdf import PdfReader

from fin_reg_copilot import config

DEFAULT_CASES = config.ROOT / "tests" / "eval_cases.jsonl"
_readers = {}


def page_text(file, page):
    """Return the extracted text of one PDF page (readers are cached per file)."""
    if file not in _readers:
        _readers[file] = PdfReader(config.RAW_DIR / file)
    return _readers[file].pages[page - 1].extract_text() or ""


def save(path, cases):
    """Write all cases back to the JSONL file."""
    path.write_text("".join(json.dumps(c, ensure_ascii=False) + "\n" for c in cases))


def main():
    """Show each unverified case with its source pages and record the reviewer's decision."""
    parser = argparse.ArgumentParser()
    parser.add_argument("start", nargs="?", type=int, default=1)
    parser.add_argument("end", nargs="?", type=int, default=10**9)
    parser.add_argument("--cases", default=str(DEFAULT_CASES), help="path to a JSONL case file")
    args = parser.parse_args()

    path = Path(args.cases)
    cases = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]

    for c in cases:
        if not (args.start <= c["id"] <= args.end) or c["verified"] or "NEEDS FIX" in c["note"]:
            continue
        print("\n" + "=" * 80)
        print(f"#{c['id']} [{c['type']}] {c['question']}")
        print(f"EXPECTED: {c['expected']}")
        if c["note"]:
            print(f"NOTE: {c['note']}")
        if c.get("evidence"):
            print("EVIDENCE: " + " | ".join(c["evidence"]))
        if not c["sources"]:
            print("\n(negative case: confirm this answer is NOT in any of the PDFs)")
        for s in c["sources"]:
            print(f"\n--- {s['file']} p.{s['page']} ---\n{page_text(s['file'], s['page'])}")

        ans = input("\n[y] correct  [n] wrong  [s] skip  [q] quit > ").strip().lower()
        if ans == "q":
            break
        if ans == "y":
            c["verified"] = True
        elif ans == "n":
            c["note"] = f"{c['note']} | NEEDS FIX" if c["note"] else "NEEDS FIX"
        save(path, cases)

    done = sum(c["verified"] for c in cases)
    fix = sum("NEEDS FIX" in c["note"] for c in cases)
    print(f"\nVerified: {done}/{len(cases)}  |  Needs fix: {fix}")


if __name__ == "__main__":
    main()