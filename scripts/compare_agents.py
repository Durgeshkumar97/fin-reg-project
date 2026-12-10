"""Compare agent implementations from their latest full eval runs. No LLM calls.

Run: uv run python scripts/compare_agents.py
Reads eval/results/agent_<module>_<timestamp>.jsonl (subset runs are skipped) and writes
eval/results/agents_comparison.md.
"""
import json
import statistics
from importlib.metadata import PackageNotFoundError, requires, version

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

from fin_reg_copilot import config

RESULTS = config.ROOT / "eval" / "results"
SRC = config.ROOT / "src" / "fin_reg_copilot"

# Agent module -> framework packages it adds on top of the shared stack (LiteLLM, RAG, tools).
AGENTS = {
    "agent": [],
    "agent_langgraph": ["langgraph", "langchain-litellm"],
    "agent_langchain": ["langchain", "langchain-litellm"],
    "agent_llamaindex": ["llama-index-core", "llama-index-llms-litellm"],
    "agent_crewai": ["crewai" ,"google-genai"],
}
BASE_PACKAGES = ["litellm"]

def installed(packages):
    """True if every package is installed in this environment."""
    try:
        for p in packages:
            version(p)
    except PackageNotFoundError:
        return False
    return True

def dependency_closure(packages):
    """Return the names of the given installed packages and everything they require (no extras)."""
    seen, stack = set(), [canonicalize_name(p) for p in packages]
    while stack:
        name = stack.pop()
        if name in seen:
            continue
        seen.add(name)
        try:
            reqs = requires(name) or []
        except PackageNotFoundError:
            continue
        for line in reqs:
            req = Requirement(line)
            if req.marker is None or req.marker.evaluate({"extra": ""}):
                stack.append(canonicalize_name(req.name))
    return seen


def code_lines(module):
    """Count non-blank lines that are not comments in an agent module."""
    path = SRC / f"{module}.py"
    if not path.exists():
        return None
    lines = path.read_text().splitlines()
    return sum(1 for line in lines if line.strip() and not line.strip().startswith("#"))


def latest_run(module):
    """Return the rows of the newest full (non-subset) eval run for a module, or None."""
    runs = sorted(p for p in RESULTS.glob(f"agent_{module}_2*.jsonl") if "subset" not in p.name)
    if not runs:
        return None, None
    path = runs[-1]
    return path.name, [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def main():
    """Build the comparison table from the latest run of each agent."""
    base = dependency_closure(BASE_PACKAGES)
    header = ("| agent | run | correct | compliant_ok | tools_ok | avg LLM calls | "
              "median latency (s) | max latency (s) | code lines | extra packages |")
    table = [header, "|" + "---|" * 10]
    for module, frameworks in AGENTS.items():
        run, rows = latest_run(module)
        if run is None or rows is None:
            continue
        comp = [r["compliant_ok"] for r in rows if r["compliant_ok"] is not None]
        latencies = [r["latency_s"] for r in rows]
        
        if not frameworks:
            extra = 0
        elif installed(frameworks):
            extra = len(dependency_closure(frameworks) - base)
        else:
            extra = "n/a (other env)"  
            
        # Counted by running this script in that framework's env.
        table.append(
            f"| {module} | {run.removeprefix(f'agent_{module}_').removesuffix('.jsonl')} "
            f"| {sum(r['verdict'] == 'CORRECT' for r in rows)}/{len(rows)} "
            f"| {sum(comp)}/{len(comp)} "
            f"| {sum(r['tools_ok'] for r in rows)}/{len(rows)} "
            f"| {statistics.mean(r['llm_calls'] for r in rows):.2f} "
            f"| {statistics.median(latencies):.2f} | {max(latencies):.2f} "
            f"| {code_lines(module)} | {extra} |"
        )

    notes = [
        "",
        "- code lines: non-blank, non-comment lines of the agent module. `agent` also defines the shared",
        "  prompt, tool schemas and tool runner that every other version imports.",
        "- extra packages: installed packages the framework pulls in beyond LiteLLM's own dependencies.",
        "- Latency depends on free-tier API load; compare medians, and only between runs on the same day.",
    ]
    text = "\n".join(table + notes) + "\n"
    print(text)
    out = RESULTS / "agents_comparison.md"
    out.write_text(text)
    print(f"Saved: {out.relative_to(config.ROOT)}")


if __name__ == "__main__":
    main()