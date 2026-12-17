"""Apply re-sourcing decisions to an eval case file.

Run: uv run python scripts/apply_resourcing.py [--cases tests/eval_cases.jsonl]
The first run copies the case file to eval/resourcing/<stem>_before_resourcing.jsonl; every run
reads that copy, so running again gives the same result instead of applying twice.
  accept, edit: new sources, evidence and expected answer; the old sources go to
                "sources_history" and a changed expected answer to "expected_history".
  keep:         the case is unchanged (the old source is the right one).
  drop:         the case is removed and written, with the reason, to <stem>_dropped.jsonl.
Stops without writing if a case cites a rescinded source and has no decision, or if a decision
has no case. No LLM calls.
"""
import argparse
import json
import shutil
from pathlib import Path

from fin_reg_copilot import config
from fin_reg_copilot.sources import SOURCES

OUT_DIR = config.ROOT / "eval" / "resourcing"
STANDARD_KEYS = {"id", "question", "expected", "sources", "evidence"}


def read_jsonl(path):
    """Read a JSON Lines file into a list of dicts."""
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def write_jsonl(path, rows):
    """Write a list of dicts as JSON Lines."""
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))


def main():
    """Apply decisions to the case file and print a summary."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", default=str(config.ROOT / "tests" / "eval_cases.jsonl"))
    args = parser.parse_args()

    cases_path = Path(args.cases).resolve()
    stem = cases_path.stem
    backup = OUT_DIR / f"{stem}_before_resourcing.jsonl"
    decisions_path = OUT_DIR / f"{stem}_decisions.jsonl"
    if not backup.exists():
        shutil.copy(cases_path, backup)
        print(f"Original saved to {backup.relative_to(config.ROOT)}")
    cases = read_jsonl(backup)
    decisions = {d["id"]: d for d in read_jsonl(decisions_path)}

    rescinded = {name for name, src in SOURCES.items() if src["status"] == "rescinded"}
    case_ids = {c["id"] for c in cases}
    undecided = [c["id"] for c in cases
                 if c["id"] not in decisions and any(s["file"] in rescinded for s in c["sources"])]
    orphans = sorted(set(decisions) - case_ids)
    if undecided or orphans:
        raise SystemExit(f"Not written. Cases citing a rescinded source with no decision: {undecided}; "
                         f"decisions with no case: {orphans}")

    kept, dropped, counts = [], [], {"accept": 0, "edit": 0, "keep": 0, "drop": 0}
    for case in cases:
        d = decisions.get(case["id"])
        if d is None:
            kept.append(case)
            continue
        counts[d["action"]] += 1
        if d["action"] == "drop":
            dropped.append({**case, "drop_reason": d["note"]})
            continue
        if d["action"] in ("accept", "edit"):
            case = dict(case)
            case["sources_history"] = [*case.get("sources_history", []), case["sources"]]
            case["sources"] = d["sources"]
            case["evidence"] = d["evidence"]
            if d.get("expected_changed"):
                case["expected_history"] = [*case.get("expected_history", []), case["expected"]]
                case["expected"] = d["expected"]
                extra = {k: v for k, v in case.items()
                         if k not in STANDARD_KEYS | {"sources_history", "expected_history"}}
                if extra:
                    print(f"  check #{case['id']}: expected changed and the case has other fields {extra}")
        kept.append(case)

    write_jsonl(cases_path, kept)
    write_jsonl(OUT_DIR / f"{stem}_dropped.jsonl", dropped)
    still = [c["id"] for c in kept if any(s["file"] in rescinded for s in c["sources"])]
    print(f"Applied: {counts}")
    print(f"Cases: {len(cases)} before, {len(kept)} after; dropped {[c['id'] for c in dropped]}")
    print(f"Cases still citing a rescinded source (keep or mixed sources): {still}")
    print(f"Wrote {cases_path.relative_to(config.ROOT)}")


if __name__ == "__main__":
    main()