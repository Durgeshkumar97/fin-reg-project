"""Pre-commit checks: run before committing changes to the pipeline.

Run: uv run python scripts/preflight.py
No LLM calls; uses only local embeddings and Qdrant.
"""
import json
import py_compile
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
results = []


def check(name, ok, detail=""):
    """Record and print one check result."""
    results.append(ok)
    print(("PASS" if ok else "FAIL"), "-", name, detail)


def main():
    """Run all checks and exit with code 1 if any fail."""
    status = subprocess.run(["git", "status", "--short"], capture_output=True, text=True, cwd=ROOT).stdout
    bad = [line for line in status.splitlines() if any(x in line for x in (".env", "data/", ".claude"))]
    check("no secrets/data in git status", not bad, str(bad) if bad else "")

    try:
        for f in ["src/fin_reg_copilot/ingest.py", "src/fin_reg_copilot/rag.py", "scripts/run_eval.py"]:
            py_compile.compile(str(ROOT / f), doraise=True)
        check("compile", True)
    except py_compile.PyCompileError as e:
        check("compile", False, str(e))

    print("Loading libraries and the vector index (can take ~30 s)...")
    from fin_reg_copilot.ingest import build_records
    from fin_reg_copilot.rag import page_label, retrieve
    from run_eval import retrieval_hit

    recs = build_records()
    cross = sum(r["page_end"] != r["page"] for r in recs)
    bad_ranges = sum(r["page_end"] < r["page"] for r in recs)
    check("chunking", bad_ranges == 0 and cross > 0,
          f"chunks={len(recs)} cross_page={cross} bad={bad_ranges}")

    labels = [page_label({"page": 6}), page_label({"page": 6, "page_end": 6}),
              page_label({"page": 6, "page_end": 7})]
    check("page_label", labels == ["p.6", "p.6", "p.6-7"], str(labels))

    cases = [json.loads(line) for line in (ROOT / "tests" / "eval_cases.jsonl").read_text().splitlines()
             if line.strip()]
    scored = [c for c in cases if c["sources"]]
    misses = [c["id"] for c in scored if not retrieval_hit(c, retrieve(c["question"]))]
    n_hit = len(scored) - len(misses)
    check("retrieval hit@5 >= 90%", n_hit / len(scored) >= 0.9, f"{n_hit}/{len(scored)} misses={misses}")

    print(f"\n{sum(results)}/{len(results)} checks passed")
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    main()