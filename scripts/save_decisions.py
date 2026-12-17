"""Check a batch of re-sourcing decisions and save them to the decisions file.

Run: uv run python scripts/save_decisions.py eval/resourcing/batch_1.json
The batch is a JSON list. Each item has "id", "action" (edit, keep or drop) and a "note";
edit and keep also need "sources" as "file:page" strings, where file is any unique part of a
PDF name in sources.py (e.g. "master:30"), and "evidence" quotes. "expected" is optional and
defaults to the proposal's expected answer. keep means the old (possibly rescinded) source stays
because the question is about a past rule or a fact only that document states.
Every quote must exist, word for word, on the listed pages taken together. Nothing is saved
unless every item passes. A saved item replaces any earlier decision for the same id.
"""
import argparse
import json
from pathlib import Path

from fin_reg_copilot import config
from fin_reg_copilot.ingest import load_pages
from fin_reg_copilot.metrics import normalize
from fin_reg_copilot.sources import SOURCES

OUT_DIR = config.ROOT / "eval" / "resourcing"
ACTIONS = {"edit", "keep", "drop"}


def resolve(part):
    """Return the one PDF in sources.py whose name contains part; raise ValueError otherwise."""
    matches = [name for name in SOURCES if part.lower() in name.lower()]
    if len(matches) != 1:
        raise ValueError(f"'{part}' matches {matches or 'no file'}")
    return matches[0]


def parse_source(token):
    """Turn 'master:30' into {'file': <full PDF name>, 'page': 30}."""
    part, _, page = token.rpartition(":")
    if not part or not page.isdigit():
        raise ValueError(f"bad source '{token}', expected file:page")
    return {"file": resolve(part), "page": int(page)}


def main():
    """Validate every item in the batch, then upsert all of them or none."""
    parser = argparse.ArgumentParser()
    parser.add_argument("batch")
    parser.add_argument("--proposals", default=str(OUT_DIR / "eval_cases_proposals.jsonl"))
    args = parser.parse_args()

    proposals_path = Path(args.proposals).resolve()
    proposals = {p["id"]: p for p in map(json.loads, proposals_path.read_text().splitlines()) if p}
    out = proposals_path.with_name(proposals_path.name.replace("_proposals", "_decisions"))
    batch = json.loads(Path(args.batch).read_text())

    page_cache = {}

    def page_text(source):
        name = source["file"]
        if name not in page_cache:
            page_cache[name] = {p: normalize(t) for p, t in load_pages(config.RAW_DIR / name)}
        return page_cache[name].get(source["page"])

    errors, decisions = [], []
    for item in batch:
        cid, action = item.get("id"), item.get("action")
        if cid not in proposals:
            errors.append(f"#{cid}: no proposal with this id")
            continue
        if action not in ACTIONS:
            errors.append(f"#{cid}: action must be one of {sorted(ACTIONS)}")
            continue
        if not item.get("note"):
            errors.append(f"#{cid}: a note is required")
            continue
        decision = {"id": cid, "action": action, "note": item["note"]}
        if action != "drop":
            try:
                sources = [parse_source(t) for t in item.get("sources", [])]
            except ValueError as e:
                errors.append(f"#{cid}: {e}")
                continue
            missing_pages = [s for s in sources if page_text(s) is None]
            evidence = item.get("evidence", [])
            if not sources or not evidence or missing_pages:
                errors.append(f"#{cid}: needs sources and evidence; pages not found: {missing_pages}")
                continue
            text = " ".join(page_text(s) for s in sources)
            missing = [q for q in evidence if normalize(q) not in text]
            if missing:
                errors.append(f"#{cid}: quotes not found on {item['sources']}: {missing}")
                continue
            expected = item.get("expected", proposals[cid]["expected"])
            decision.update(sources=sources, evidence=evidence, expected=expected,
                            expected_changed=expected != proposals[cid]["expected"])
        decisions.append(decision)
        print(f"  ok  #{cid} {action}" + (" (expected changed)" if decision.get("expected_changed") else ""))

    if errors:
        print("\nNOT saved. Fix these and run again:")
        for e in errors:
            print("  " + e)
        raise SystemExit(1)

    existing = []
    if out.exists():
        existing = [json.loads(line) for line in out.read_text().splitlines() if line.strip()]
    new_ids = {d["id"] for d in decisions}
    merged = [d for d in existing if d["id"] not in new_ids] + decisions
    out.write_text("".join(json.dumps(d) + "\n" for d in merged))
    print(f"\nSaved {len(decisions)} decisions; {len(merged)} in {out.relative_to(config.ROOT)}")


if __name__ == "__main__":
    main()