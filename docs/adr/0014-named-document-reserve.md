# ADR-0014: Reserve a top-k place for a document the question names; reranker re-check

**Status:** Accepted (2026-12-21)

## Context
- History questions that name a rescinded circular (#63, #64) missed retrieval: the right chunk was in
  the 20 candidates (ranks 10 and 13), but the reranker preferred chunks that match the question's
  wording about rescission (the Master Circular's rescission list, circular cover pages).
- Held-out #115 names "the July 2026 circular" and misses in a similar way (noted, not used for tuning).

## Decision
- `named_docs(question)`: a question names a document (other than the Master Circular) when it contains a
  topic word from the file name and the document's month and year (e.g. "February 2026 categorization").
- `NAMED_RESERVE` (default 1): that many top-k places go to the best-ranked chunks of the named document,
  exempt from the rescinded cap (ADR-0013). Reserve 1 and 2 gave the same retrieval results; 1 is kept
  (commit `c14ee8c`).
- The reranker stays jina-reranker-v1-tiny-en. Re-check on the current corpus with the rule fixed before
  running (most evidence hits at k=5, page hit not below 57/58, tie goes to the faster model),
  `eval/results/rerankers_20261221.txt`:

| Reranker | Page hit@5 | Evidence hit@5 | s/query | Evidence misses |
|---|---|---|---|---|
| jina-reranker-v1-tiny-en | 57/58 | 55/58 | 1.12 | 28, 36, 63 |
| ms-marco-MiniLM-L-12-v2 | 56/58 | 55/58 | 3.27 | 28, 36, 37 |
| jina-reranker-v1-turbo-en | 56/58 | 53/58 | 1.85 | 19, 28, 36, 40, 53 |
| bge-reranker-base | 54/58 | 53/58 | 8.16 | 1, 28, 36, 37, 53 |

  ADR-0005's choice holds. The remaining misses (#28, #36, #63) occur with every reranker.

## Results
- Main set (`run_20261221-1342`, 63 cases): 60 correct / 0 partial / 3 wrong (#36, #59, #63). The 59
  earlier cases: 57 / 0 / 2, the same as `run_20261217-1657`. #64 moved from wrong to correct.
- Held-out (`run_20261221-1400-heldout_cases`, run once): 17 / 1 / 2 against 18 / 0 / 2
  (`run_20261217-1718-heldout_cases`). #115 and #116 stay wrong. #107 moved from CORRECT to PARTIAL: its
  question names no document, so the reserve does not act and its retrieval is the same in both runs
  (evidence not retrieved); the change is answer or judge variation (ADR-0012 noted the earlier CORRECT
  as lenient).

## Limitation
The reserve takes the named document's highest-ranked chunk, which can be a cover page: #63 gets p.1
instead of p.12, and held-out #115 likely gets p.1 instead of p.2 (not checked). Finding the right page
inside a named document is a ranking problem left open.

## Follow-ups
- Ranking within a named document (main set only), e.g. skip cover pages when reserving, or score the
  named document's chunks against the question without the document reference.
- Housekeeping in this period: `EMBED_MODEL` default fixed to the model the index was built with
  (`91dc978`).

## Follow-up checks (2026-12-21)
- Rescinded chunks in the top k over the 63 main questions: 51 without the reserve, 53 with it (#64 and
  #65 only). The reserve explains little of the rise in rescinded citations from 32 to 39 (ADR-0015).
- Skipping page-1 (cover) chunks when choosing the reserved chunk changes nothing (page 57/58, evidence
  55/58 either way). #63's miss is not a cover-page problem.
