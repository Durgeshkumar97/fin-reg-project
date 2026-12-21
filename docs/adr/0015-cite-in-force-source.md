# ADR-0015: Cite only the in-force source when a rescinded source says the same

**Status:** Accepted on the main set (2026-12-21); held-out and agent eval pending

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

## Pending
- Held-out once with this prompt (quota used up on 2026-12-21).
- Agent eval with the new system prompt.
