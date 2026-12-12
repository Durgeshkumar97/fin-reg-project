# ADR-0010: Agent framework comparison

**Status:** Accepted
**Date:** 2026-12-11

## Context

The target role asks for AI agents and names LangGraph, LangChain, CrewAI and LlamaIndex.
ADR-0009 built a framework-free agent and a 20-case agent eval. This ADR builds the same agent in all
four frameworks and compares them on the same task, so the choice rests on measurements, not reputation.

## Method

- **Same everything except the orchestration:** model `gemini/gemini-3.5-flash-lite` through
  LiteLLM 1.110.2, the same `SYSTEM_PROMPT`, the same tool functions (`search_circulars`,
  `check_allocation`) and, where the framework allows, the same tool JSON schema. Max 5 model calls.
- Every version exposes `ask(question) -> {answer, trace, llm_calls}` and is scored by
  `scripts/run_agent_eval.py` on `tests/agent_cases.jsonl` (20 human-verified cases).
- Runner: 6 s per LLM call (about 10 requests per minute); on HTTP 429 or 503 it waits 60 s and retries
  (max 3 attempts); judge errors are caught. Latency is timed for the successful attempt only.
- CrewAI runs in its own environment (see below). Retrieval parity was verified: for all 61 main-set
  questions, the top-5 chunk texts are byte-identical in both environments.
- `scripts/compare_agents.py` builds the table from the latest full run of each agent; extra packages
  are counted from installed package metadata (beyond LiteLLM's own dependencies).

## Results (`eval/results/agents_comparison.md`)

| Agent          | Version      | Run          | Correct   | compliant_ok | tools_ok | Avg LLM calls | Median latency | Code lines | Extra packages |
| -------------- | ------------ | ------------ | --------- | ------------ | -------- | ------------- | -------------- | ---------- | -------------- |
| Framework-free | –            | 10 Dec 14:14 | 20/20     | 13/13        | 20/20    | 1.85          | 1.92 s         | 96\*       | 0              |
| LangGraph      | 1.3.0        | 10 Dec 14:34 | 20/20     | 13/13        | 20/20    | 1.90          | 1.83 s         | 77         | 19             |
| LangChain      | 1.5.3        | 11 Dec 21:57 | 20/20     | 13/13        | 20/20    | 1.90          | 7.76 s         | 63         | 20             |
| LlamaIndex     | core 0.14.26 | 11 Dec 22:07 | 18/20\*\* | 13/13        | 20/20    | 1.90          | 8.96 s         | 68         | 31             |
| CrewAI         | 1.15.51      | 10 Dec 14:41 | 20/20     | 13/13        | 20/20    | 2.00          | 1.75 s         | 72         | 71             |

\* Also defines the shared prompt, tool schemas and tool runner that the other versions import.
\*\* Two PARTIAL grades (#201, #205): the compliance verdicts were correct (compliant_ok 13/13), but the
answers left out facts in the expected answer (#201 omitted the 10-25% / 75-90% limits; #205 omitted that
equity met its minimum). Terse, not wrong. LlamaIndex's earlier run (10 Dec 13:52) scored 19/20.
`check_allocation` returns only violations, so a compliant answer depends on the model to state the limits;
returning the limits too is a follow-up.

**Latency is not comparable across these runs.** The same LangChain code had a median of 1.58 s on
10 Dec at 13:47 and 7.76 s on 11 Dec at 21:57 (about 5x), with a 503 "high demand" error in the
late runs. Free-tier load, not the framework, dominates latency, so latency is left out of the decision.
A fair latency comparison would run each question through all five agents back to back.

## Findings

**Quality is at the ceiling.** All versions score 19–20 of 20; a one-case difference is judge noise
(#220 was graded PARTIAL in some runs for a correct answer). The eval cannot separate the frameworks on
correctness, so the decision rests on integration cost, control and debuggability.

**Gemini 3 thought signatures** must be sent back with tool results or the next call fails with HTTP 400.

- Framework-free: works by appending the assistant message object unchanged.
- LlamaIndex: replays the raw tool calls, including `provider_specific_fields`, so the signature survives.
- LangChain, LangGraph (via langchain-litellm) and CrewAI drop the per-tool-call provider fields.
  They work only because LiteLLM 1.110 also embeds the signature in the tool call id (on by default).
  A LiteLLM change there would break these three.

**Per framework**

- **LangGraph:** explicit state graph (model node, tools node, conditional edge). Every step and the
  step limit are in our code, so the agent's path is easy to follow and test. Fewest extra packages.
- **LangChain:** `create_agent` hides the loop; the step limit needs `ModelCallLimitMiddleware`.
  Shortest code.
- **LlamaIndex:** `FunctionAgent` is an async workflow, wrapped with `asyncio.run`. `max_iterations`
  counts the final answer too, so it is set to MAX_STEPS + 1. Sends `tool_choice="auto"` and
  `parallel_tool_calls`.
- **CrewAI:**
  - The current release cannot share the main environment: it requires `openai<3`, `pydantic<2.13`,
    `qdrant-client~=1.14.3` and `mcp<2`. uv otherwise resolved an old release (1.6.1, Nov 2025).
    It runs in `experiments/crewai` with only the RAG core dependencies (pinned to the main project's
    versions), code imported via `PYTHONPATH`, and its own index copy (older qdrant-client).
  - With `is_litellm=True` it still imports `google-genai` and crashes if it is missing.
  - Wraps our prompt in its own role/goal/backstory template; adds `strict` and nullable optional
    fields to tool schemas.
  - Prints boxes containing the full system prompt even with `verbose=False`; telemetry is on by default
    (disabled in `env.sh`).
  - Searched before answering "I don't know" on out-of-scope questions (2.0 calls on average vs 1.85–1.90).

**Infrastructure lessons (apply to every framework)**

- LiteLLM's `num_retries` retries a 429 immediately, so retries hit the same per-minute limit and
  cascade (8 ERRORs in one run). The eval runner now waits 60 s on 429/503.
- One LangGraph run had a 503 (provider overload); it was rerun and both runs are kept.

## Decision

1. **LangGraph** for further agent work: least integration cost (19 packages, no conflicts), explicit and
   testable control flow, which matters for a compliance tool where every step must be explainable.
2. LangChain is the close alternative when a standard ReAct loop is enough.
3. CrewAI is not adopted: it does not fit the existing stack, and its multi-agent design adds nothing to a
   single agent with two tools.
   All five versions stay in the repo as reproducible comparison code.

## Limits

- 20 cases written by the developer; one full run per framework on the current runner.
- Latency could not be measured fairly (see Results); the decision does not use it.
- The judge is the same model as the agents.

## Follow-up (2026-12-12): check_allocation returns its limits

`check_allocation` now returns every limit for the category, compliant or not (previously only the
violations). The system prompt was not changed, so the tool change is the only variable.
LlamaIndex rerun on the two incomplete cases (`agent_agent_llamaindex_20261212-2117-subset`):

- #201: the answer now states both limits (10-25% equity, 75-90% debt), taken from the tool result.
- #205: content unchanged; it still omits that equity met its 65% minimum. The judge graded it CORRECT
  this time and PARTIAL before, which is judge variance, not an improvement.
  Two cases and one run: consistent with the hypothesis for #201 only. The results table above was
  produced with the previous tool output.
