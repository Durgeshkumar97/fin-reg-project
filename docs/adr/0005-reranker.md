# ADR-0005: Cross-encoder reranker (jina-reranker-v1-tiny-en)

- Status: Accepted
- Date: 2026-12-05
- Results: `eval/results/rerankers_20261205.txt`

## Context

ADR-0004: evidence hit@5 = 51/56. #27's evidence chunk was at dense rank 9, so a
reranker over a larger candidate set could recover it.

## Decision

Retrieve 20 candidates by vector search, re-score them with a cross-encoder, keep the
top 5. Model is set by `RERANK_MODEL` in `.env`; empty disables reranking.
Chosen model: `jinaai/jina-reranker-v1-tiny-en`.

## Comparison (56 scored cases, no LLM calls, reproduced twice)

| Reranker                     | Evidence hit@5 | Page hit@5 | s/query | Evidence misses   |
| ---------------------------- | -------------- | ---------- | ------- | ----------------- |
| none                         | 51/56          | 54/56      | 0.01    | 4, 27, 40, 43, 60 |
| ms-marco-MiniLM-L-6-v2       | 52/56          | 54/56      | 0.84    | 4, 28, 36, 60     |
| ms-marco-MiniLM-L-12-v2      | 52/56          | 53/56      | 1.54    | 4, 28, 36, 40     |
| **jina-reranker-v1-tiny-en** | **53/56**      | 54/56      | 0.64    | 4, 28, 60         |
| bge-reranker-base            | 51/56          | 54/56      | 4.35    | 4, 28, 30, 36, 37 |

## Findings

- jina-tiny fixes #27, #40, #43 but breaks #28 (net +2). Every reranker broke #28:
  its evidence chunk moved from dense rank 4 to rank 7 (a near-miss at the top-5 cutoff).
- The largest model (bge-reranker-base, ~1 GB) was the slowest and the worst here.
- #4 is not fixed by any reranker: its chunk is not in the dense top-20, so the
  reranker never sees it. Needs hybrid search.
- Retrieval latency rises from ~0.01 s to ~0.6 s per query.

## Limitations

- Selection bias: the model was chosen on the same 56 cases it is reported on.
  A held-out eval set is needed for an unbiased number.
- The gain is 2 cases out of 56; it may not hold on new questions.
- Model license not yet checked (matters before any commercial use, e.g. RiskSignal).

License: Apache-2.0 (checked on the Hugging Face model card, 2026-12-09) — commercial use permitted.

## Next

1. Full answer eval with the reranker (pending free-tier quota).
2. Hybrid search (BM25 + dense) for #4.
3. Future experiment: TOP_K = 7 with reranking (would recover #28), only with a
   held-out set to avoid overfitting.

## Full answer eval (with reranker)

Runs: `run_20261206-1915`, `run_20261206-1927` (identical results).

|                 | Chunking only (ADR-0003) | + Reranker      |
| --------------- | ------------------------ | --------------- |
| Correct         | 53/61 (87%)              | **55/61 (90%)** |
| Partial / Wrong | 4 / 4                    | 4 / 2           |
| Evidence hit@5  | 51/56                    | 53/56           |

- Fixed: #27, #40 (WRONG -> CORRECT); #43 WRONG -> PARTIAL.
- Broken: #28 (CORRECT -> WRONG), as predicted by the offline evidence check.
- Every case with an evidence miss (#4, #28, #60) is non-correct, so offline
  evidence hit@5 predicted the answer-level change.
