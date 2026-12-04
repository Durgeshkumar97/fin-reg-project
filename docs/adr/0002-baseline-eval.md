# ADR-0002: Baseline evaluation and Week 3 priorities

- Status: Accepted
- Date: 2026-12-04
- Applies to: v0.1-baseline + `tenacity` dependency fix
- Baseline run: `eval/results/run_20261204-2259.jsonl`, `summary_20261204-2259.json`

## Eval set

61 cases in `tests/eval_cases.jsonl`, LLM-drafted from the source text and
human-verified against the PDFs (61/61).

| Type         | n   | Tests                                                         |
| ------------ | --- | ------------------------------------------------------------- |
| table        | 22  | Reading table rows (pypdf loses table structure)              |
| fact         | 22  | Single rules stated in text                                   |
| distributor  | 6   | NISM certification rules (IFA-relevant)                       |
| negative     | 5   | Saying "I don't know" when the answer is not in the documents |
| supersession | 3   | Returning the newer rule                                      |
| multi_doc    | 3   | Combining two circulars                                       |

## Method

- **Retrieval hit@5**: an expected (file, page) appears in the top-5 retrieved chunks.
- **Answer verdict**: LLM-as-judge (same model, gemini-3.5-flash-lite) grades
  CORRECT / PARTIAL / WRONG against the reference. Negative cases are scored by rule
  ("don't know" in the answer).
- Calls are spaced 4.5 s apart to stay under the free-tier limit of 15 requests/min.

## Results (baseline)

| Type         | n      | hit@5   | correct      | partial | wrong |
| ------------ | ------ | ------- | ------------ | ------- | ----- |
| distributor  | 6      | 100%    | 5            | 1       | 0     |
| fact         | 22     | 96%     | 18           | 2       | 2     |
| multi_doc    | 3      | 67%     | 2            | 0       | 1     |
| negative     | 5      | -       | 5            | 0       | 0     |
| supersession | 3      | 100%    | 3            | 0       | 0     |
| table        | 22     | 86%     | 16           | 1       | 5     |
| **ALL**      | **61** | **91%** | **49 (80%)** | **4**   | **8** |

## Run history

1. `run_20261204-2202` (invalid): 4 ERRORs. LiteLLM's `num_retries` needs `tenacity`,
   which was not installed. Retries had never worked; the gap only showed when the
   provider returned a transient error. Fixed by adding `tenacity`.
2. Eval case #56 was re-typed from `negative` to `fact`: the documents point to clause 2.7
   of the Master Circular, and a redirect is the faithful answer, not "I don't know".
3. `run_20261204-2259`: baseline above.

## Run-to-run noise

Between runs 1 and 2, verdicts changed on #4, #8, #20 and #52 despite `temperature=0`.
Noise is therefore about ±4 cases (~6%). Changes smaller than this are not treated as
improvements; promising changes are re-run 2-3 times.

## Failure analysis (WRONG in both runs)

1. **Retrieval misses (main bottleneck):** #25, #27, #43, #60, plus #37 (PARTIAL).
   The correct page was not in the top 5.
2. **Page-boundary splits:** #17, #23. `ingest.py` chunks each page separately, so a
   table row that continues onto the next page is split across chunks.
3. **Broken table extraction:** #36 (Annexure IV).

## Known limitations of this eval

- Judge and answerer are the same model (possible self-preference bias). Judge
  agreement with a human has not been measured yet.

## Decisions: Week 3 priorities (in order)

1. Chunk
