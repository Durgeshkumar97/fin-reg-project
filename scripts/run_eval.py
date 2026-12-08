"""Run every eval case through the RAG pipeline and score it.

Run: uv run python scripts/run_eval.py            (all cases)
     uv run python scripts/run_eval.py --limit 3  (quick smoke test)
     uv run python scripts/run_eval.py --ids 36,41,43,52  (only these cases)
     uv run python scripts/run_eval.py --cases tests/heldout_cases.jsonl  (another case file)

Metrics per case:
- retrieval_hit: does an expected page lie in a retrieved chunk's page range?
- evidence_hit: do all evidence quotes appear in the retrieved chunk text? (stricter)
- verdict: CORRECT / PARTIAL / WRONG, from an LLM judge (negative cases: rule-based).
"""
import argparse
import json
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import litellm
from litellm import ModelResponse

from fin_reg_copilot import config, rag
from fin_reg_copilot.metrics import evidence_hit, retrieval_hit

CASES = config.ROOT / "tests" / "eval_cases.jsonl"
OUT_DIR = config.ROOT / "eval" / "results"
SLEEP = 4.5  # Seconds between LLM calls; keeps usage under the free-tier limit of 15 requests/min.
VERDICTS = {"CORRECT", "PARTIAL", "WRONG"}

JUDGE_PROMPT = """You are grading an answer to a question about financial regulations.

Question: {question}
Reference answer (correct): {expected}
Answer to grade: {answer}

Does the answer contain all key facts of the reference answer without contradicting it?
Reply with exactly one word:
CORRECT = all key facts present
PARTIAL = some key facts missing, nothing contradicted
WRONG = key facts missing or contradicted"""


def call_llm(prompt):
    """Send a single prompt to the configured LLM and return the reply text."""
    time.sleep(SLEEP)
    resp = litellm.completion(
        model=config.LLM_MODEL,
        messages=[{"role": "user", "content": prompt}],
        temperature=0,
        allowed_openai_params=["temperature"],
        num_retries=3,
    )
    # completion() is typed as "response or stream"; without stream=True it is always a response.
    assert isinstance(resp, ModelResponse)
    return (resp.choices[0].message.content or "").strip()


def judge(case, answer):
    """Return CORRECT, PARTIAL, WRONG or UNPARSED for one answer."""
    if case["type"] == "negative":
        said_idk = "don't know" in answer.lower().replace("’", "'")
        return "CORRECT" if said_idk else "WRONG"
    prompt = JUDGE_PROMPT.format(
        question=case["question"],
        expected=case["expected"],
        answer=answer,
    )
    raw = call_llm(prompt)
    first = raw.split()[0].strip(".*:").upper() if raw else ""
    return first if first in VERDICTS else "UNPARSED"


def rate(values):
    """Share of True among non-None values, rounded; None if there are no values."""
    scored = [v for v in values if v is not None]
    return round(sum(scored) / len(scored), 3) if scored else None


def summarize(rows):
    """Aggregate results per case type and overall."""
    groups = defaultdict(list)
    for r in rows:
        groups[r["type"]].append(r)
        groups["ALL"].append(r)
    summary = {}
    for name, rs in groups.items():
        summary[name] = {
            "n": len(rs),
            "retrieval_hit_rate": rate(r["retrieval_hit"] for r in rs),
            "evidence_hit_rate": rate(r["evidence_hit"] for r in rs),
            "correct": sum(r["verdict"] == "CORRECT" for r in rs),
            "partial": sum(r["verdict"] == "PARTIAL" for r in rs),
            "wrong": sum(r["verdict"] == "WRONG" for r in rs),
            "other": sum(r["verdict"] not in VERDICTS for r in rs),
        }
    return summary


def print_table(summary):
    """Print the summary as a fixed-width table, with ALL as the last row."""
    header = ("type", "n", "hit@k", "evid@k", "correct", "partial", "wrong", "other")
    widths = (14, 4, 8, 8, 9, 9, 7, 7)
    print("\n" + f"{header[0]:<{widths[0]}}" + "".join(f"{h:>{w}}" for h, w in zip(header[1:], widths[1:])))
    for name in sorted(summary, key=lambda k: (k == "ALL", k)):
        s = summary[name]
        rates = (s["retrieval_hit_rate"], s["evidence_hit_rate"])
        hit, evid = (f"{v:.0%}" if v is not None else "-" for v in rates)
        print(
            f"{name:<14}{s['n']:>4}{hit:>8}{evid:>8}{s['correct']:>9}"
            f"{s['partial']:>9}{s['wrong']:>7}{s['other']:>7}"
        )


def main():
    """Run the eval set, print a summary and save per-case results."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=None, help="only run the first N cases")
    parser.add_argument("--ids", default="", help="comma-separated case ids to run, e.g. 36,41")
    parser.add_argument("--cases", default=str(CASES), help="path to a JSONL case file")
    args = parser.parse_args()

    cases_path = Path(args.cases)
    cases = [json.loads(line) for line in cases_path.read_text().splitlines() if line.strip()]
    if args.ids:
        wanted = {int(x) for x in args.ids.split(",")}
        cases = [c for c in cases if c["id"] in wanted]
    cases = cases[: args.limit] if args.limit else cases

    rows = []
    for i, case in enumerate(cases, 1):
        try:
            time.sleep(SLEEP)
            res = rag.answer(case["question"])
            verdict = judge(case, res["answer"])
            hit = retrieval_hit(case, res["sources"])
            evid = evidence_hit(case, res["sources"])
            answer = res["answer"]
        except Exception as e:  # noqa: BLE001 - record the failure, continue with remaining cases
            verdict, hit, evid, answer = "ERROR", None, None, f"{type(e).__name__}: {e}"
        rows.append({
            "id": case["id"],
            "type": case["type"],
            "question": case["question"],
            "expected": case["expected"],
            "answer": answer,
            "retrieval_hit": hit,
            "evidence_hit": evid,
            "verdict": verdict,
        })
        progress = f"[{i}/{len(cases)}] #{case['id']} {case['type']:<13}"
        print(f"{progress} hit={hit!s:<5} evid={evid!s:<5} {verdict}")

    summary = summarize(rows)
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    if cases_path.resolve() != CASES.resolve():
        stamp += f"-{cases_path.stem}"  # e.g. run_20261208-2230-heldout_cases.jsonl
    if args.ids or args.limit:
        stamp += "-subset"
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    run_lines = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    (OUT_DIR / f"run_{stamp}.jsonl").write_text(run_lines)
    meta = {
        "timestamp": stamp,
        "llm": config.LLM_MODEL,
        "embed": config.EMBED_MODEL,
        "chunk_size": config.CHUNK_SIZE,
        "overlap": config.CHUNK_OVERLAP,
        "top_k": config.TOP_K,
        "cases_file": str(cases_path),
        "n_cases": len(rows),
        "summary": summary,
    }
    (OUT_DIR / f"summary_{stamp}.json").write_text(json.dumps(meta, indent=2))

    print_table(summary)
    print(f"\nSaved: eval/results/run_{stamp}.jsonl and summary_{stamp}.json")


if __name__ == "__main__":
    main()