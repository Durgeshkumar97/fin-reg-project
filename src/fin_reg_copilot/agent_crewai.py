"""The same agent as agent.py, built with CrewAI (single agent, no crew).

Runs in its own environment (experiments/crewai): the current CrewAI needs openai<3, pydantic<2.13
and qdrant-client<1.15, which conflict with the main project. Reuses agent.py's prompt and tools.

Run: cd experiments/crewai && source env.sh && uv run python -m fin_reg_copilot.agent_crewai "..."
"""
import json
import os
import sys

from crewai import LLM, Agent
from crewai.tools import BaseTool
from pydantic import BaseModel, Field

from fin_reg_copilot import agent, config
from fin_reg_copilot.rules import RULES

# env.sh sets the CrewAI telemetry opt-out and a separate index path before Python starts,
# so import order does not matter. This env has an older qdrant-client (CrewAI requires <1.15):
# never open the main project's index with it.
if os.getenv("OTEL_SDK_DISABLED") != "true" or config.QDRANT_PATH == config.ROOT / "data" / "qdrant":
    raise RuntimeError("Run `source env.sh` in experiments/crewai first.")

_trace = []  # Tool calls of the current ask(); reset at the start of each call.


class SearchInput(BaseModel):
    query: str = Field(..., description="What to search for")


class AllocationInput(BaseModel):
    category: str = Field(..., json_schema_extra={"enum": sorted(RULES)})
    equity: float | None = Field(None, description="Equity and equity related instruments, %")
    debt: float | None = Field(None, description="Debt instruments, %")


def _run_and_record(name, args):
    """Run a shared tool, dropping unset optional arguments, and record the call."""
    args = {k: v for k, v in args.items() if v is not None}
    _trace.append({"tool": name, "args": args})
    output, _ = agent.run_tool(name, args)
    return output


class SearchCirculars(BaseTool):
    name: str = "search_circulars"
    description: str = agent.TOOLS[0]["function"]["description"]
    args_schema: type[BaseModel] = SearchInput

    def _run(self, query: str) -> str:
        return _run_and_record(self.name, {"query": query})


class CheckAllocation(BaseTool):
    name: str = "check_allocation"
    description: str = agent.TOOLS[1]["function"]["description"]
    args_schema: type[BaseModel] = AllocationInput

    def _run(self, category: str, equity: float | None = None, debt: float | None = None) -> str:
        return _run_and_record(self.name, {"category": category, "equity": equity, "debt": debt})


def _agent():
    """Build a fresh CrewAI agent (cheap; avoids state carried between questions)."""
    llm = LLM(
        model=config.LLM_MODEL,
        # Use the LiteLLM path like every other version, not CrewAI's native Gemini client.
        is_litellm=True,
        temperature=0,
        # Same LiteLLM workaround as rag.py: the model map wrongly rejects temperature.
        additional_params={"allowed_openai_params": ["temperature"], "num_retries": 3},
    )
    return Agent(
        role="SEBI mutual fund regulations assistant",
        goal="Answer questions about SEBI mutual fund regulations accurately from tool results.",
        backstory=agent.SYSTEM_PROMPT,
        tools=[SearchCirculars(), CheckAllocation()],
        llm=llm,
        max_iter=agent.MAX_STEPS,
        allow_delegation=False,
        verbose=False,
    )


def ask(question):
    """Answer a question with tools; return the answer, the tool trace and the number of LLM calls."""
    if not config.LLM_MODEL:
        raise RuntimeError("Set LLM_MODEL in .env")
    _trace.clear()
    output = _agent().kickoff(question)
    usage = output.usage_metrics or {}
    return {"answer": output.raw, "trace": list(_trace),
            "llm_calls": usage.get("successful_requests", 0)}


if __name__ == "__main__":
    result = ask(" ".join(sys.argv[1:]))
    print(result["answer"])
    print("\nTools:", json.dumps(result["trace"]))
    print("LLM calls:", result["llm_calls"])