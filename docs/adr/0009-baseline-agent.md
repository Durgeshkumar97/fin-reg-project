# ADR-0009: Framework-free agent baseline

**Status:** Accepted
**Date:** 2026-12-09

## Context

The target role asks for AI agents. The plan is to build the same agent in LangGraph, LangChain,
LlamaIndex and CrewAI and compare them on one eval. A framework-free version comes first, so each
framework is compared against a known reference and the eval is debugged before frameworks add noise.

## Decision

- `src/fin_reg_copilot/agent.py`: a plain loop using LiteLLM tool calling (max 5 steps), two tools:
  - `search_circulars(query)`: the existing hybrid + rerank retrieval.
  - `check_allocation(category, equity, debt)`: deterministic limits from `rules.py`. Each limit keeps
    its exact quote and page; `preflight.py` checks the quotes exist in the PDF. The LLM never does the
    compliance arithmetic.
- The assistant message is appended to the history unchanged, because it carries Gemini 3's thought
  signatures; dropping them makes the next call fail with a 400 error.
- Every framework version will expose the same interface, `ask(question) -> {answer, trace, llm_calls}`,
  and reuse `SYSTEM_PROMPT` and the same tools and model.

## Eval (`tests/agent_cases.jsonl`, 20 human-verified cases)

7 allocation, 3 rag, 2 both, 3 out of scope, 5 hard (two funds in one question, fractions in words,
missing input, decimal boundary). Metrics per case:

- **tools_ok:** every required tool was called.
- **compliant_ok:** the agent's `check_allocation` arguments, re-run by the eval, give the expected
  verdict. Deterministic; the main metric for allocation questions.
- **verdict:** LLM judge (out-of-scope cases by rule: must say "don't know"; #214 by the LLM judge).
- **llm_calls, latency.**

## Results (run `agent_agent_20261209-1539`, #214 re-graded in `-1548-subset`)

| n   | tools_ok | compliant_ok | correct | partial  | wrong | avg LLM calls | avg latency |
| --- | -------- | ------------ | ------- | -------- | ----- | ------------- | ----------- |
| 20  | 20       | 13/13        | 19      | 1 (#220) | 0     | 1.9           | 2.2 s       |

The model used parallel tool calls for "both" questions (2 LLM calls instead of 3).

## Findings

1. **Silent default bug (#219).** `check_allocation` treated a missing asset as 0%, so the agent
   confidently said "not compliant" when the debt share was unknown. Fixed in the tool: a missing input
   now returns `compliant: null` with a `missing` list, unless a given value already breaks a limit.
2. **Judge is unreliable on allocation answers.** It graded a wrong answer (#219, before the fix) and a
   correct one (#220) both as PARTIAL. Kept unchanged so all frameworks are graded alike; `compliant_ok`
   is the trusted metric for allocation questions.
3. **#214 metric changed twice** after seeing results (phrase list, then LLM judge). Both times a correct
   refusal was scored WRONG; the expected answer and grading method were at fault, not the agent.
4. LiteLLM prints a Pydantic serializer warning on tool calls (it stores tool calls with
   `provider_specific_fields`, where the thought signature lives). Harmless; results are correct.

## Limits

- 20 cases, written by the developer; one run.
- The hard cases and the #214 fix came after the first baseline run, so the eval is partly shaped by the
  baseline. All frameworks are run on this frozen version.

## Comparison protocol (next)

Same model, prompt, tools and eval for every framework. Report: correctness, compliant_ok, tools_ok,
LLM calls, latency, lines of agent code, added dependencies, and how hard it was to debug.
Watch for lost thought signatures (400 errors) in each framework.
