"""Review re-sourcing proposals one case at a time and record a decision for each.

Run: uv run python scripts/review_proposals.py [--status exact] [--proposals PATH]
Decisions are appended to eval/resourcing/<cases>_decisions.jsonl after every case, so a review
can stop and resume; cases that already have a decision are skipped. Every decision is checked
before it is saved: each evidence quote must exist, word for word, on the chosen pages.
No case file is changed. No LLM calls.

Commands
  a                 accept the proposal (every quote must have an exact match)
  p <file> <page>   show a page; <file> is any unique part of an in-force file name, e.g. master
  s <phrase>        search all in-force PDFs for a phrase (word for word, case-insensitive)
  e                 enter new sources, evidence quotes and, if needed, a new expected answer
  d                 drop the case (no in-force source supports it); asks for a reason
  n                 skip this case for now
  q                 quit (decisions so far are already saved)
"""
import argparse
import json
from pathlib import Path

from fin_reg_copilot import config
from fin_reg_copilot.ingest import load_pages
from fin_reg_copilot.metrics import normalize
from fin_reg_copilot.sources import SOURCES, status_label

OUT_DIR = config.ROOT / "eval" / "resourcing"
SNIPPET = 220  # characters shown per candidate or search hit
MAX_HITS = 20


class Corpus:
    """Raw and normalized page text of every in-force PDF."""

    def __init__(self):
        self.files = sorted(name for name, src in SOURCES.items() if src["status"] == "in_force")
        self.raw, self.norm = {}, {}
        for name in self.files:
            for page, text in load_pages(config.RAW_DIR / name):
                self.raw[(name, page)] = text
                self.norm[(name, page)] = normalize(text)

    def resolve(self, part):
        """Return the one in-force file whose name contains part, or None with a message."""
        matches = [name for name in self.files if part.lower() in name.lower()]
        if len(matches) != 1:
            print(f"  '{part}' matches {matches or 'no file'}; use a unique part of: {self.files}")
            return None
        return matches[0]

    def show(self, part, page):
        """Print one page of raw text."""
        name = self.resolve(part)
        if name is None:
            return
        if (name, page) not in self.raw:
            print(f"  {name} has no page {page}")
            return
        print(f"\n===== {name} p.{page} =====\n{self.raw[(name, page)]}\n===== end p.{page} =====")

    def search(self, phrase):
        """Print in-force pages that contain the phrase word for word, with context."""
        q = normalize(phrase)
        hits = [(key, text.find(q)) for key, text in self.norm.items() if q in text]
        for (name, page), i in hits[:MAX_HITS]:
            start = max(i - SNIPPET // 2, 0)
            print(f"  {name} p.{page}: ...{self.norm[(name, page)][start:i + len(q) + SNIPPET // 2]}...")
        print(f"  {len(hits)} page(s) found" + (f", first {MAX_HITS} shown" if len(hits) > MAX_HITS else ""))

    def missing_quotes(self, sources, quotes):
        """Return the quotes not found word for word on the given pages taken together."""
        text = " ".join(self.norm.get((s["file"], s["page"]), "") for s in sources)
        return [q for q in quotes if normalize(q) not in text]


def show_case(p, n, total):
    """Print a proposal: question, expected answer, old sources and each quote's matches."""
    print("\n" + "=" * 100)
    print(f"#{p['id']}  [{p['status']}]  ({n}/{total})")
    print(f"Q: {p['question']}")
    print(f"Expected: {p['expected']}")
    for s in p["old_sources"]:
        print(f"Old source: {s['file']} p.{s['page']}  ({status_label(s['file'])})")
    for k, q in enumerate(p["quotes"], 1):
        print(f"\nQuote {k}: \"{q['quote']}\"")
        if q["exact"]:
            for hit in q["exact"]:
                print(f"   exact: {hit['file']} p.{hit['page']}  ({status_label(hit['file'])})")
        else:
            print("   no exact match; most similar text (check by hand, may be unrelated):")
            for c in q["candidates"]:
                print(f"   - {c['file']} p.{c['page']} (score {c['score']}): {c['text'][:SNIPPET]}")


def ask(prompt):
    """Read one line; treat end of input as quit."""
    try:
        return input(prompt).strip()
    except EOFError:
        return "q"


def ask_expected(current):
    """Ask whether the expected answer still holds under the new source; return (expected, changed)."""
    while True:
        ans = ask("Is the expected answer still correct under the new source? [y/n] ").lower()
        if ans == "y":
            return current, False
        if ans == "n":
            new = ask("New expected answer (q to cancel): ")
            if new == "q":
                return None, False
            if new:
                return new, True
        if ans == "q":
            return None, False


def accept(p, corpus):
    """Build a decision from the proposal's exact matches; ask when a quote is on several pages."""
    if not p["quotes"] or not all(q["exact"] for q in p["quotes"]):
        print("  Not every quote has an exact match; use 'e' to enter sources by hand.")
        return None
    sources = []
    for k, q in enumerate(p["quotes"], 1):
        hits = q["exact"]
        already = [h for h in hits if h in sources]
        if already:
            continue  # this quote is already covered by a page chosen for an earlier quote
        if len(hits) == 1:
            sources.append(hits[0])
            continue
        print(f"  Quote {k} is on {len(hits)} pages:")
        for j, h in enumerate(hits, 1):
            print(f"    {j}) {h['file']} p.{h['page']}")
        choice = ask("  Choose a number (check with 'p' first if unsure; Enter to cancel): ")
        if not choice.isdigit() or not 1 <= int(choice) <= len(hits):
            return None
        sources.append(hits[int(choice) - 1])
    evidence = [q["quote"] for q in p["quotes"]]
    missing = corpus.missing_quotes(sources, evidence)
    if missing:
        print(f"  Check failed, not found on chosen pages: {missing}")
        return None
    expected, changed = ask_expected(p["expected"])
    if expected is None:
        return None
    return {"action": "accept", "sources": sources, "evidence": evidence,
            "expected": expected, "expected_changed": changed}


def edit(p, corpus):
    """Ask for new sources, quotes and expected answer; return a checked decision or None."""
    raw = ask("Sources as file:page, space separated (e.g. master:36 master:37): ")
    sources = []
    for token in raw.split():
        part, _, page = token.rpartition(":")
        name = corpus.resolve(part) if part else None
        if name is None or not page.isdigit() or (name, int(page)) not in corpus.raw:
            print(f"  Bad source '{token}'")
            return None
        sources.append({"file": name, "page": int(page)})
    if not sources:
        return None
    print("Evidence quotes, one per line; empty line to finish. Empty first line keeps the current quotes.")
    evidence = []
    while True:
        line = ask("  > ")
        if not line or line == "q":
            break
        evidence.append(line)
    evidence = evidence or [q["quote"] for q in p["quotes"]]
    missing = corpus.missing_quotes(sources, evidence)
    if missing:
        print(f"  Check failed, not found on chosen pages: {missing}")
        return None
    expected, changed = ask_expected(p["expected"])
    if expected is None:
        return None
    note = ask("Note (optional): ")
    return {"action": "edit", "sources": sources, "evidence": evidence,
            "expected": expected, "expected_changed": changed, "note": note}


def main():
    """Walk through undecided proposals and append each decision to the decisions file."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--proposals", default=str(OUT_DIR / "eval_cases_proposals.jsonl"))
    parser.add_argument("--status", choices=["exact", "partial", "none"],
                        help="review only proposals with this status")
    args = parser.parse_args()

    path = Path(args.proposals)
    proposals = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    if proposals and proposals[0]["quotes"] and "exact" not in proposals[0]["quotes"][0]:
        raise SystemExit("Old proposal format; rerun scripts/resource_cases.py first.")
    out = path.with_name(path.name.replace("_proposals", "_decisions"))
    done = set()
    if out.exists():
        done = {json.loads(line)["id"] for line in out.read_text().splitlines() if line.strip()}

    todo = [p for p in proposals
            if p["id"] not in done and (args.status is None or p["status"] == args.status)]
    print(f"{len(done)} decided, {len(todo)} to review. Decisions file: {out}")
    print("Loading in-force PDFs...")
    corpus = Corpus()

    for n, p in enumerate(todo, 1):
        show_case(p, n, len(todo))
        while True:
            cmd = ask("\n[a]ccept  [p]age file page  [s]earch phrase  [e]dit  [d]rop  [n]ext  [q]uit > ")
            op, _, rest = cmd.partition(" ")
            decision = None
            if op == "q":
                print(f"Stopped. Decisions so far are in {out}")
                return
            if op == "n":
                break
            if op == "p":
                part, _, page = rest.strip().rpartition(" ")
                if part and page.isdigit():
                    corpus.show(part, int(page))
                else:
                    print("  Usage: p master 36")
            elif op == "s" and rest.strip():
                corpus.search(rest)
            elif op == "a":
                decision = accept(p, corpus)
            elif op == "e":
                decision = edit(p, corpus)
            elif op == "d":
                reason = ask("Reason for dropping: ")
                if reason:
                    decision = {"action": "drop", "note": reason}
            elif op == "":
                show_case(p, n, len(todo))
            else:
                print(__doc__.split("Commands", 1)[1])
            if decision:
                decision = {"id": p["id"], **decision}
                with out.open("a") as f:
                    f.write(json.dumps(decision) + "\n")
                print(f"  Saved decision for #{p['id']}: {decision['action']}")
                break
    print(f"\nReview finished for this run. Decisions are in {out}")


if __name__ == "__main__":
    main()