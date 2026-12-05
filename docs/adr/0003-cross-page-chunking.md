# ADR-0003: Chunk across page boundaries

- Status: Accepted
- Date: 2026-12-05
- Runs: `eval/results/run_20261205-1827.jsonl`, `run_20261205-1840.jsonl`

## Context

ADR-0002 found that `ingest.py` chunked each page separately, so a table row that
continued onto the next page was split across chunks (#17, #23 WRONG in both baseline runs).

## Decision

Join each PDF's pages into one text, chunk it, and store `page` (start) and `page_end`
for every chunk. Citations show ranges such as `p.6-7`. Retrieval hit counts a chunk if
the expected page lies within its page range.

## Results

|                 | Baseline    | Run A       | Run B       |
| --------------- | ----------- | ----------- | ----------- |
| Correct         | 49/61 (80%) | 53/61 (87%) | 53/61 (87%) |
| Partial / Wrong | 4 / 8       | 5 / 3       | 4 / 4       |
| hit@5           | 91%         | 96%\*       | 96%\*       |

\*The hit@5 column inside the two result files (77%) is wrong: the eval script was still
checking only each chunk's start page. Re-measured offline with the corrected function
(`scripts/preflight.py`): 54/56 = 96%, misses #40 and #43.

- 74 chunks (was 90); 32 cross a page boundary.
- Fixed: #17, #23 (the target), plus #8, #25.
- The +4 gain equals the noise bound from ADR-0002 (±4), but both runs agree exactly.

## Regressions

- #40 (July circular effective date): retrieval miss; the system said "I don't know",
  which is the safe failure.
- #4 (Multi Cap split): page 2 retrieved but the system said "I don't know". Cause not
  yet confirmed (wrong chunk vs. over-abstention).

## Lessons

- A metric can be wrong in the opposite direction to reality. Check the measurement
  before changing the system.
- `scripts/preflight.py` now runs before every commit (compile, chunk ranges,
  citation labels, retrieval hit@5 without LLM calls).

## Next

Reranker over a larger candidate set (targets #40, #43), then prompt change to keep
all conditions in answers (PARTIAL pattern from the judge spot-check).
