"""Evaluate an agent on tests/agent_cases.jsonl: tool selection, compliance verdict and answer.

Run: uv run python scripts/run_agent_eval.py [--agent fin_reg_copilot.agent] [--ids 201,213]
The agent module must expose ask(question) returning {"answer", "trace", "llm_calls"},
where trace is a list of {"tool": name, "args": dict}.
"""
import argparse
import importlib
import json
import time
from collections import defaultdict
from datetime import datetime

import litellm
from litellm import ModelResponse

from fin_reg_copilot import config
from fin_reg_copilot.rules import check_allocation

CASES = config.ROOT / "tests" / "agent_cases.jsonl"
OUT_DIR = config.ROOT / "eval" / "results"
SLEEP = 6.0  # Seconds per LLM call: about 10 requests per minute, under the free-tier 15 RPM.
RATE_LIMIT_WAIT = 60  # The free-tier limit is per minute, so wait a full minute after a 429.
MAX_ATTEMPTS = 3  # Attempts per agent call and per judge call when rate limited.
VERDICTS = ("CORRECT", "PARTIAL", "WRONG")

JUDGE_PROMPT = """You grade an answer to a question about SEBI mutual fund regulations.

Question: {question}
Expected answer: {expected}
Answer to grade: {answer}

Reply with one word:
CORRECT if the answer contains the key facts of the expected answer and nothing that contradicts it,
PARTIAL if it contains some but not all key facts,
WRONG otherwise."""


def judge(case, answer):
    """Grade one answer. Cases without sources must say they don't know (scored by rule)."""
    text = (answer or "").replace("’", "'").lower()
    if not case["sources"] and case.get("judge") != "llm":
        # Out-of-scope cases pass by rule if the answer says it does not know.
        return "CORRECT" if "don't know" in text else "WRONG"
    resp = litellm.completion(
        model=config.LLM_MODEL,
        messages=[{"role": "user", "content": JUDGE_PROMPT.format(
            question=case["question"], expected=case["expected"], answer=answer)}],
        temperature=0,
        allowed_openai_params=["temperature"],
        num_retries=3,
    )
    assert isinstance(resp, ModelResponse)
    words = (resp.choices[0].message.content or "").strip().split()
    first = words[0].strip(".*").upper() if words else ""
    return first if first in VERDICTS else "UNPARSED"


def is_rate_limit(exc):
    """True for transient provider errors worth waiting for: rate limit (429) or overload (503)."""
    name, text = type(exc).__name__, str(exc)
    return ("RateLimit" in name or "ServiceUnavailable" in name
            or "429" in text or "503" in text)

def with_rate_limit_retry(fn, *args):
    """Call fn(*args); after a rate-limit error wait RATE_LIMIT_WAIT and retry.

    Returns (result, number of rate-limit retries). Other errors, and the last failed
    attempt, are raised. Rate limits are infrastructure noise, not agent quality, so a case
    is only scored as ERROR if it keeps failing.
    """
    for attempt in range(MAX_ATTEMPTS):
        try:
            return fn(*args), attempt
        except Exception as e:
            if not is_rate_limit(e) or attempt == MAX_ATTEMPTS - 1:
                raise
            print(f"  rate limited; waiting {RATE_LIMIT_WAIT}s before retrying")
            time.sleep(RATE_LIMIT_WAIT)
    raise RuntimeError("unreachable")


def timed_ask(agent, question):
    """Run agent.ask and return (result, seconds), timing only this attempt."""
    start = time.perf_counter()
    result = agent.ask(question)
    return result, round(time.perf_counter() - start, 2)


def tools_ok(case, trace):
    """True if every required tool was called at least once."""
    return set(case["required_tools"]) <= {t["tool"] for t in trace}


def compliance_ok(case, trace):
    """Re-run the agent's check_allocation calls and compare with the expected verdict(s).

    expected_compliant is a bool for one allocation, or a list of bools (any order)
    when the question contains several allocations.
    """
    expected = case["expected_compliant"]
    if expected is None:
        return None
    calls = [t["args"] for t in trace if t["tool"] == "check_allocation"]
    if not calls:
        return False
    results = [
        check_allocation(a.get("category", ""),
                         {k: a[k] for k in ("equity", "debt") if k in a}).get("compliant") is True
        for a in calls
    ]
    if isinstance(expected, list):
        return sorted(results[-len(expected):]) == sorted(expected)
    return results[-1] == expected


def summarize(rows):
    """Aggregate metrics per case type and overall."""
    groups = defaultdict(list)
    for r in rows:
        groups[r["type"]].append(r)
        groups["ALL"].append(r)
    out = {}
    for name in sorted(groups, key=lambda g: (g == "ALL", g)):
        rs = groups[name]
        comp = [r["compliant_ok"] for r in rs if r["compliant_ok"] is not None]
        out[name] = {
            "n": len(rs),
            "tools_ok": sum(r["tools_ok"] for r in rs),
            "compliant_ok": f"{sum(comp)}/{len(comp)}" if comp else "-",
            **{v.lower(): sum(r["verdict"] == v for r in rs) for v in VERDICTS},
            "other": sum(r["verdict"] not in VERDICTS for r in rs),
            "avg_llm_calls": round(sum(r["llm_calls"] for r in rs) / len(rs), 2),
            "avg_latency_s": round(sum(r["latency_s"] for r in rs) / len(rs), 2),
        }
    return out


def print_table(summary):
    """Print the summary as a fixed-width table."""
    cols = ("n", "tools_ok", "compliant_ok", "correct", "partial", "wrong", "other",
            "avg_llm_calls", "avg_latency_s")
    print(f"\n{'type':<14}" + "".join(f"{c:>14}" for c in cols))
    for name, s in summary.items():
        print(f"{name:<14}" + "".join(f"{s[c]!s:>14}" for c in cols))


def main():
    """Run every case through the agent, score it and save results."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--agent", default="fin_reg_copilot.agent", help="module exposing ask(question)")
    parser.add_argument("--ids", default="", help="comma-separated case ids, e.g. 201,213")
    args = parser.parse_args()

    agent = importlib.import_module(args.agent)
    cases = [json.loads(line) for line in CASES.read_text().splitlines() if line.strip()]
    if args.ids:
        wanted = {int(i) for i in args.ids.split(",")}
        cases = [c for c in cases if c["id"] in wanted]

    rows = []
    for i, case in enumerate(cases, 1):
        error, retries = "", 0
        try:
            (result, latency), retries = with_rate_limit_retry(timed_ask, agent, case["question"])
        except Exception as e:  # noqa: BLE001
            result, latency = {"answer": "", "trace": [], "llm_calls": 0}, 0.0
            error = f"agent {type(e).__name__}: {str(e)[:300]}"
        if error:
            verdict = "ERROR"
        else:
            try:
                verdict, judge_retries = with_rate_limit_retry(judge, case, result["answer"])
                retries += judge_retries
            except Exception as e:  # noqa: BLE001
                verdict, error = "ERROR", f"judge {type(e).__name__}: {str(e)[:300]}"
        row = {
            "id": case["id"],
            "type": case["type"],
            "question": case["question"],
            "expected": case["expected"],
            "answer": result["answer"],
            "trace": result["trace"],
            "tools_ok": tools_ok(case, result["trace"]),
            "compliant_ok": compliance_ok(case, result["trace"]),
            "verdict": verdict,
            "llm_calls": result["llm_calls"],
            "latency_s": latency,
            "rate_limit_retries": retries,
            "error": error,
        }
        rows.append(row)
        print(f"[{i}/{len(cases)}] #{case['id']} {case['type']:<13} tools={row['tools_ok']!s:<5} "
              f"compliant={row['compliant_ok']!s:<5} {verdict:<9} calls={row['llm_calls']} {latency}s"
              + (f" rate_limit_retries={retries}" if retries else ""))
        # Pace by the LLM calls this case used (agent calls plus one judge call).
        time.sleep(SLEEP * (row["llm_calls"] + (1 if case["sources"] else 0)))

    summary = summarize(rows)
    print_table(summary)

    name = args.agent.rsplit(".", 1)[-1]
    stamp = datetime.now().strftime("%Y%m%d-%H%M") + ("-subset" if args.ids else "")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    run_path = OUT_DIR / f"agent_{name}_{stamp}.jsonl"
    run_path.write_text("".join(json.dumps(r) + "\n" for r in rows))
    meta = {"timestamp": stamp, "agent": args.agent, "llm": config.LLM_MODEL,
            "n_cases": len(rows), "summary": summary}
    (OUT_DIR / f"agent_summary_{name}_{stamp}.json").write_text(json.dumps(meta, indent=2))
    print(f"\nSaved: {run_path.relative_to(config.ROOT)}")


if __name__ == "__main__":
    main()