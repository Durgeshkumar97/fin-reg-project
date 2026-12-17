"""Prototype: reserve top-k places for chunks of a document the question names (main set, no LLM).

Run: uv run python scripts/compare_named_docs.py [--reserve 2]
A question names a document when it contains one of the document's topic words (from its file name,
e.g. "categorization", "borrowing") and its month and year (e.g. "February 2026" or "Feb 2026"). The
Master Circular is not matched: it already dominates retrieval. For such questions, up to --reserve
places in the top k go to the best-ranked chunks of the named document (exempt from the rescinded cap);
the other places are filled as retrieve() does today. Compares page hit and evidence hit with today's
selection. Main set only; the held-out set is not used for tuning. Changes no code.
"""
import argparse
import json
import re

from fin_reg_copilot import config
from fin_reg_copilot.metrics import evidence_hit, retrieval_hit
from fin_reg_copilot.rag import RESCINDED, _limit_rescinded, retrieve
from fin_reg_copilot.sources import SOURCES

MONTHS = {"jan": "january", "feb": "february", "mar": "march", "apr": "april", "may": "may",
          "jun": "june", "jul": "july", "aug": "august", "sep": "september", "oct": "october",
          "nov": "november", "dec": "december"}


def doc_terms(name):
    """Split 'mf_categorization_feb2026.pdf' into (['categorization'], 'feb', '2026')."""
    parts = name.removesuffix(".pdf").split("_")[1:]
    match = re.fullmatch(r"([a-z]{3})(\d{4})", parts[-1])
    if not match:
        return [], None, None
    return parts[:-1], match.group(1), match.group(2)


def named_docs(question):
    """Return the non-Master-Circular documents the question names by topic and month-year."""
    q = question.lower()
    found = []
    for name in SOURCES:
        if "master_circular" in name:
            continue
        topics, mon, year = doc_terms(name)
        if not mon:
            continue
        month_ok = year in q and (MONTHS[mon] in q or re.search(rf"\b{mon}\b", q))
        topic_ok = any(t[:6] in q for t in topics)
        if month_ok and topic_ok:
            found.append(name)
    return found


def select(ranked, k, cap, named, reserve):
    """Top k with up to `reserve` places for named-document chunks; the rest as retrieve() does."""
    if not named or reserve == 0:
        return _limit_rescinded(ranked, k, cap)
    reserved = [i for i, c in enumerate(ranked) if c["source"] in named][:reserve]
    picked, rescinded = list(reserved), 0
    for i, c in enumerate(ranked):
        if len(picked) == k:
            break
        if i in reserved:
            continue
        if c["source"] in RESCINDED and c["source"] not in named:
            if cap is not None and rescinded >= cap:
                continue
            rescinded += 1
        picked.append(i)
    return [ranked[i] for i in sorted(picked)]


def main():
    """Print overall hits for today's selection and for the reserve policy, and the cases that change."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--reserve", type=int, default=2)
    args = parser.parse_args()

    path = config.ROOT / "tests" / "eval_cases.jsonl"
    cases = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    scored = [c for c in cases if c["sources"]]
    n_cand = max(config.TOP_K, config.RERANK_CANDIDATES)
    cap = config.RESCINDED_CAP

    named = {c["id"]: named_docs(c["question"]) for c in cases}
    print("Questions naming a document:")
    for cid, docs in named.items():
        if docs:
            print(f"  #{cid}: {docs}")

    # named_reserve=0: rank without the reserve so select() compares today with the reserve policy.
    ranked = {c["id"]: retrieve(c["question"], k=n_cand, rescinded_cap=n_cand, named_reserve=0)
              for c in cases}
    rows = {}
    for label, reserve in (("today (cap only)", 0), (f"reserve {args.reserve}", args.reserve)):
        top = {c["id"]: select(ranked[c["id"]], config.TOP_K, cap, named[c["id"]], reserve) for c in cases}
        rows[label] = {c["id"]: (retrieval_hit(c, top[c["id"]]), evidence_hit(c, top[c["id"]]))
                       for c in scored}
        page = sum(h for h, _ in rows[label].values())
        evid = sum(e for _, e in rows[label].values())
        print(f"\n{label:<18} page hit {page}/{len(scored)}  evidence hit {evid}/{len(scored)}")

    before, after = rows.values()
    changed = {cid: (before[cid], after[cid]) for cid in before if before[cid] != after[cid]}
    print("\nCases that change (page, evidence) today -> reserve:")
    for cid, (b, a) in changed.items():
        print(f"  #{cid}: {b} -> {a}")
    if not changed:
        print("  none")


if __name__ == "__main__":
    main()