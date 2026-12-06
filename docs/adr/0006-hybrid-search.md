# ADR-0006: Hybrid search (BM25 + vector) before reranking

- Status: Accepted
- Date: 2026-12-06
- Results: `eval/results/retrieval_20261206.txt`, `run_20261206-2110.jsonl`

## Context

#4's evidence chunk existed (p.2) but was not in the vector top-20, so the reranker
(ADR-0005) never saw it. Keyword search matches exact names such as "Multi Cap".

## Decision

Retrieve 20 candidates by vector search and 20 by BM25 (`rank-bm25`, lowercase word
tokens), merge with Reciprocal Rank Fusion (score = sum of 1/(60 + rank)), then rerank
with jina-tiny and keep the top 5. Enabled with `HYBRID=1` in `.env`.

## Retrieval comparison (56 scored cases, no LLM calls, reproduced twice)

| Setup               | Evidence hit@5 | Page hit@5 | s/query | Evidence misses   |
| ------------------- | -------------- | ---------- | ------- | ----------------- |
| vector              | 51/56          | 54/56      | 0.01    | 4, 27, 40, 43, 60 |
| vector + rerank     | 53/56          | 54/56      | 0.70    | 4, 28, 60         |
| hybrid              | 51/56          | 54/56      | 0.01    | 4, 28, 36, 37, 60 |
| **hybrid + rerank** | **54/56**      | **55/56**  | 1.05    | 28, 60            |

Hybrid alone does not help: RRF favours chunks found by both searches, so a chunk found
only by BM25 stays low. It helps only together with the reranker.

## Answer eval (1 run)

|                 | Vector + rerank | Hybrid + rerank |
| --------------- | --------------- | --------------- |
| Correct         | 55              | 55              |
| Partial / Wrong | 4 / 2           | 6 / 0           |

- #4 fixed (WRONG -> CORRECT), as predicted. #28 WRONG -> PARTIAL.
- #52 CORRECT -> PARTIAL: evidence retrieved in both runs; the answer dropped a
  condition again with a different context. Generation issue.
- No WRONG answers remain. All 6 PARTIALs have a known cause:
  #28, #60 retrieval; #36, #41, #43, #52 dropped conditions in the answer.

## Limitations

- One answer-eval run; repeat to confirm.
- Selection bias, as in ADR-0005: set-up chosen on the reported cases.
- `pypdf` glued words (e.g. "LiquidFund") are not fixed and can hurt BM25.

## Next

Prompt change so answers keep every condition (targets #36, #41, #43, #52).
