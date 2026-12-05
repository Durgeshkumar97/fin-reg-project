# ADR-0004: Evidence hit@k as the main retrieval metric

- Status: Accepted
- Date: 2026-12-05

## Context

Page-level hit@5 (96%) hid real retrieval misses three times (#4, #8, #27): a chunk
from the right page was retrieved, but not the chunk containing the answer.

## Decision

Each scored eval case now has `evidence`: 1-2 exact quotes from the source PDF
(73 quotes for 56 cases). Evidence hit@k = all quotes appear in the top-k retrieved
text (whitespace-normalized). `scripts/preflight.py` checks that every quote exists
on its source pages, so the quotes are verified automatically against the PDFs.
Shared metric code lives in `src/fin_reg_copilot/metrics.py`.

## Results (current pipeline, ADR-0003)

| Metric         | Value       | Misses                 |
| -------------- | ----------- | ---------------------- |
| Page hit@5     | 54/56 (96%) | #40, #43               |
| Evidence hit@5 | 51/56 (91%) | #4, #27, #40, #43, #60 |

All 5 evidence misses are non-correct answers in run C (4 WRONG, #60 PARTIAL).
The other 3 non-correct answers (#36, #41, #52) had evidence retrieved, so they are
generation failures (the answer drops a second condition).

Diagnosis of the two hidden misses:

- #27: correct chunk at dense rank 9 -> reranker candidate.
- #4: correct chunk exists (p.2) but is not in the dense top-20 -> hybrid search (BM25).

## Decision for next steps

Evidence hit@5 is the primary retrieval metric from now on; page hit@5 stays as a
secondary check.

1. Reranker (targets #27, #40, #43).
2. Hybrid search (targets #4).
3. Prompt change for complete conditions (targets #36, #41, #52).
