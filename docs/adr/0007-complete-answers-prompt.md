# ADR-0007: Prompt for complete answers

- Status: Accepted (1 full run; repeat to confirm)
- Date: 2026-12-07
- Runs: `run_20261207-2205` (before), `run_20261207-2214-subset`, `run_20261207-2240` (after)

## Context

With hybrid search + reranker, 4 PARTIAL answers had their evidence retrieved but
dropped a condition (#36, #41, #43, #52). Two baseline runs: 55 and 56 correct, 0-1 wrong.

## Decision

Add to the answer prompt: "Answer completely: include every condition, exception, limit,
number and date from the context that applies to the question. If the context lists
several items, list all of them."
Added `--ids` to `scripts/run_eval.py` to test a few cases before a full run
(subset result files are suffixed `-subset`).

## Eval change

#41's question asked only "when" intraday borrowings must be repaid, but its expected
answer also required the overnight-conversion rule. The question was reworded to ask for
both; the expected answer is unchanged.

## Results

|                 | Before (2 runs) | After (1 run)   |
| --------------- | --------------- | --------------- |
| Correct         | 55, 56          | **58/61 (95%)** |
| Partial / Wrong | 6/0, 4/1        | 3/0             |

- #43: PARTIAL in both earlier runs -> CORRECT (prompt effect).
- #52: CORRECT, but it was already CORRECT in one earlier run (not attributable).
- #41: CORRECT after the question rewording (eval fix, not a system gain).
- Firm gain from the prompt: +1 to +2 cases.

## Remaining (none are generation failures)

- #28: evidence chunk at rank 7 after reranking (TOP_K experiment, needs a held-out set).
- #60: multi-document question; evidence from one circular is not retrieved.
- #36: table column headers lost by pypdf (needs table-aware parsing).

## Limitations

- One full run after the change.
- Same 61 cases used for every decision so far (selection bias); a held-out set is next.
