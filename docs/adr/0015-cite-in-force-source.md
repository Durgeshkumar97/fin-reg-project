# ADR-0015: Cite only the in-force source when a rescinded source says the same

**Status:** Accepted (2026-12-22)

## Context
- With the rescinded cap (ADR-0013) and the named-document reserve (ADR-0014), 39 of 63 main-set answers
  still cited a rescinded PDF (`run_20261221-1342`), although only #26, #46, #61, #62 and #64 need one.
  The Master Circular repeats most rescinded text, so the model cited both copies.
- 39 is higher than the 32 of 59 seen with the cap alone (`run_20261217-1657`). The reserve, which exempts
  a named document from the cap, may explain part of it; not checked.

## Decision
Add one rule to the RAG prompt (`rag.py`) and the agent system prompt (`agent.py`):
"If an in-force source says the same thing as a rescinded source, cite only the in-force source; if only a
rescinded source has the answer, answer from it and cite it."

## Results (main set, 63 cases)

| Run | Correct / partial / wrong | Answers citing a rescinded PDF | Needed cases still citing it |
|---|---|---|---|
| No rule (`run_20261221-1342`) | 60 / 0 / 3 | 39 | 26, 46, 61, 62, 64 |
| Rule v1 (`run_20261221-1420`) | 59 / 0 / 4 | 19 | 46, 61, 62, 64 |
| Rule v2 (`run_20261221-1458`) | 60 / 0 / 3 | 20 | 26, 46, 61, 62, 64 |

- v1 had only the first sentence. #26, whose answer exists only in a rescinded circular, became "I don't
  know": the model read the rule as "avoid rescinded sources". v2 adds the second sentence; a 5-case check
  of the needed cases passed before the full run.
- The wrong cases (#36, #59, #63) are the same in all three runs.

## Held-out (run once, `run_20261222-1506-heldout_cases`)
17 / 1 / 2, the same as `run_20261221-1400-heldout_cases`; no verdict changed. Answers citing a rescinded
PDF: 12 -> 3 (#109, #111, #118); #118 needs one and keeps it.

## Agent eval (`agent_agent_20261222-1515`)
17 / 1 / 1 against 19 / 0 / 0 (`agent_agent_20261217-1758`); answers citing a rescinded PDF 3 -> 1.
- #205 PARTIAL: the answer has the same content as before (the debt violation and limits); judge variation.
- #212 WRONG: stopped at the step limit (`MAX_STEPS = 5`) after five searches. Re-run three times: correct
  each time, each with 5 LLM calls, against 4 before the rule. One failure in four runs; the question now
  has no margin under the limit. The search queries do not mention in-force sources, so the rule is not
  shown to cause the extra search, only that it now happens.
- Average LLM calls per case: 2.05 -> 2.11.

## Decision
Keep the rule in both prompts: it cuts rescinded citations on every set, and the scores move only within
known judge variation. Risk: agent questions that combine a tool call with several searches run close to
the step limit (#212).
