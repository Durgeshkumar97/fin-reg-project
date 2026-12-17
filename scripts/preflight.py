"""Pre-commit checks: run before committing changes to the pipeline.

Run: uv run python scripts/preflight.py [--quick]
--quick skips the full ingest check, which takes several minutes on the large corpus.
No LLM calls; uses only local embeddings and Qdrant.
"""
import argparse
import contextlib
import io
import json
import py_compile
import subprocess
import sys
import tempfile
from pathlib import Path

from qdrant_client import QdrantClient

from fin_reg_copilot import config
from fin_reg_copilot.ingest import build_records, load_pages
from fin_reg_copilot.ingest import main as ingest_main
from fin_reg_copilot.metrics import evidence_hit, normalize, retrieval_hit
from fin_reg_copilot.rag import _client, page_label, retrieve
from fin_reg_copilot.rules import RULES, SOURCE, rule_pages
from fin_reg_copilot.sources import SOURCES

ROOT = Path(__file__).resolve().parents[1]
results = []


def check(name, ok, detail=""):
    """Record and print one check result."""
    results.append(ok)
    print(("PASS" if ok else "FAIL"), "-", name, detail)


def ingest_into_temp_index():
    """Run the full ingest into a temporary index and return its chunk count.

    config.QDRANT_PATH is pointed at a temp folder only for this call, so the main index is
    never written. Ingest output is silenced.
    """
    main_path = config.QDRANT_PATH
    with tempfile.TemporaryDirectory() as tmp:
        config.QDRANT_PATH = Path(tmp)
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                ingest_main()
            client = QdrantClient(path=tmp)
            count = client.count(config.COLLECTION).count
            client.close()
        finally:
            config.QDRANT_PATH = main_path
    return count


def main():
    """Run all checks and exit with code 1 if any fail."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--quick", action="store_true",
                        help="skip the full ingest check (several minutes on the large corpus)")
    args = parser.parse_args()

    status = subprocess.run(
        ["git", "status", "--short"], capture_output=True, text=True, cwd=ROOT, check=True
    ).stdout
    # Compare exact paths so files like .env.example are not flagged as secrets.
    paths = [line[3:] for line in status.splitlines()]
    bad = [p for p in paths if p == ".env" or p.startswith(("data/", ".claude"))]
    check("no secrets/data in git status", not bad, str(bad) if bad else "")

    try:
        for f in ["src/fin_reg_copilot/ingest.py", "src/fin_reg_copilot/rag.py",
                  "src/fin_reg_copilot/metrics.py", "src/fin_reg_copilot/rules.py",
                  "scripts/run_eval.py"]:
            py_compile.compile(str(ROOT / f), doraise=True)
        check("compile", True)
    except py_compile.PyCompileError as e:
        check("compile", False, str(e))

    print("Checking chunks and retrieval (can take ~30 s)...")
    recs = build_records()
    cross = sum(r["page_end"] != r["page"] for r in recs)
    bad_ranges = sum(r["page_end"] < r["page"] for r in recs)
    check("chunking", bad_ranges == 0 and cross > 0,
          f"chunks={len(recs)} cross_page={cross} bad={bad_ranges}")

    labels = [page_label({"page": 6}), page_label({"page": 6, "page_end": 6}),
              page_label({"page": 6, "page_end": 7})]
    check("page_label", labels == ["p.6", "p.6", "p.6-7"], str(labels))

    def load(name):
        path = ROOT / "tests" / name
        if not path.exists():
            return []
        return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]

    cases = load("eval_cases.jsonl")
    heldout = load("heldout_cases.jsonl")
    agent = load("agent_cases.jsonl")
    scored = [c for c in cases if c["sources"]]

    # Every evidence quote (main, held-out and agent sets) must exist, word for word, on its source pages.
    page_text = {}
    for pdf in sorted(config.RAW_DIR.glob("*.pdf")):
        for page_no, text in load_pages(pdf):
            page_text[(pdf.name, page_no)] = normalize(text)
    all_scored = scored + [c for c in heldout + agent if c["sources"]]
    not_found = [
        c["id"] for c in all_scored
        for e in c.get("evidence", [])
        if normalize(e) not in " ".join(page_text.get((s["file"], s["page"]), "") for s in c["sources"])
    ]
    no_evidence = [c["id"] for c in all_scored if not c.get("evidence")]
    check("evidence quotes exist in source PDFs", not not_found and not no_evidence,
          f"cases={len(all_scored)} not_found={not_found} no_evidence={no_evidence}")

    # Every PDF in data/raw must have a status (in force or rescinded) in sources.py.
    pdfs = sorted(p.name for p in config.RAW_DIR.glob("*.pdf"))
    unlisted = [name for name in pdfs if name not in SOURCES]
    check("every source PDF has a status in sources.py", not unlisted,
          str(unlisted) if unlisted else f"pdfs={len(pdfs)}")

    # Every allocation rule quote must exist, word for word, on its cited page(s).
    rule_missing = [
        f"{key}: {q}" for key, rule in RULES.items() for q in rule["quotes"]
        if normalize(q) not in " ".join(page_text.get((SOURCE, p), "") for p in rule_pages(rule))
    ]
    check("allocation rule quotes exist in source PDF", not rule_missing,
          str(rule_missing) if rule_missing else f"rules={len(RULES)}")

    # Retrieval metrics are reported for the main set only; the held-out set is never used for tuning.
    page_misses, evid_misses = [], []
    for c in scored:
        chunks = retrieve(c["question"])
        if not retrieval_hit(c, chunks):
            page_misses.append(c["id"])
        if not evidence_hit(c, chunks):
            evid_misses.append(c["id"])
    n = len(scored)
    check("retrieval hit@5 >= 90%", (n - len(page_misses)) / n >= 0.9,
          f"{n - len(page_misses)}/{n} misses={page_misses}")
    print(f"INFO - evidence hit@5: {n - len(evid_misses)}/{n} misses={evid_misses}")

    # Run ingest end to end into a temp index. The checks above read the existing index, so they
    # miss a broken ingest (e.g. a truncated ingest.py) and a stale index (PDFs changed, not re-ingested).
    if args.quick:
        print("SKIP - ingest end to end (--quick)")
    else:
        live_count = _client().count(config.COLLECTION).count
        try:
            temp_count = ingest_into_temp_index()
            check("ingest end to end (temp index)", temp_count == len(recs) == live_count,
                  f"temp={temp_count} records={len(recs)} live_index={live_count}")
        except Exception as e:  # noqa: BLE001
            check("ingest end to end (temp index)", False, f"{type(e).__name__}: {e}")

    print(f"\n{sum(results)}/{len(results)} checks passed")
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    main()