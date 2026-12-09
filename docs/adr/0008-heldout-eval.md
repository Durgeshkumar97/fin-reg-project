# ADR-0008: Held-out evaluation set

**Status:** Accepted
**Date:** 2026-12-08

## Context

The 61-case main set (`tests/eval_cases.jsonl`) was used to choose every pipeline change
(chunking, reranker, hybrid search, prompt). A score on the data used for tuning overstates
real-world accuracy, so the main-set score of 58/61 (95%) cannot show whether the system
generalizes or was fitted to those 61 questions.

## Decision

- Add a separate 21-case held-out set (`tests/heldout_cases.jsonl`, ids 101–121) covering
  facts the main set does not test: 10 fact, 6 table, 3 negative, 1 distributor, 1 multi_doc.
- Every case is human-verified against the source PDF pages, and every evidence quote
  exists word for word in the PDF text (checked by `scripts/preflight.py`).
- Rules: the held-out set is never used for tuning. It is evaluated once per frozen
  pipeline version, and its results never drive a change. `preflight.py` reports retrieval
  metrics for the main set only.
- `run_eval.py --cases` evaluates any case file; held-out result files carry a
  `-heldout_cases` suffix.

## Results (single run, 2026-12-08, commit 994b805)

| Set      | n   | page hit@5 | evidence hit@5 | correct | partial | wrong |
| -------- | --- | ---------- | -------------- | ------- | ------- | ----- |
| Main     | 61  | 55/56      | 54/56          | 58      | 3       | 0     |
| Held-out | 21  | 18/18      | 18/18          | 21      | 0       | 0     |

Main-set figures are from run `20261207-2240`; held-out figures from run `20261208-2327-heldout_cases`.

Judge spot-check: 4 held-out judged answers (#108, #116, #117, #118) agree with a human
reviewer 4/4; combined with the main set, 8/8.

## Interpretation and limits

- The held-out score did not drop, so there is no sign of overfitting to the main set.
- It does **not** show 100% accuracy:
  1. Small sample: the 95% Wilson interval for 21/21 has a lower bound of about 85%.
  2. Easier questions: cases were written from the PDF text, so their wording overlaps the
     source (which favors BM25), and 18 of 21 are single-fact lookups. There is no hard table
     case (like #36) or cross-document retrieval case (like #60).
  3. The judge is the same model as the generator and may be lenient; 8 human checks is a
     small sample.

## Consequences

- Future pipeline changes are chosen on the main set and confirmed once on the held-out set.
- After a held-out run, the set is "used"; a significant redesign needs a fresh held-out set.
- Next held-out set should include questions written in users' own words (paraphrased,
  not copied from the circulars) and harder table and multi-document cases.
