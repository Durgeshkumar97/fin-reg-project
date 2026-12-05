# ADR-0003: Chunk across page boundaries

- Status: Accepted
- Date: 2026-12-05
- Reference run: `eval/results/run_20261205-1924.jsonl` (all columns correct)
- Earlier runs: `run_20261205-1827.jsonl`, `run_20261205-1840.jsonl` (hit@5 column wrong, see below)

## Context
ADR-0002 found that `ingest.py` chunked each page separately, so a table row that
continued onto the next page was split across chunks (#17, #23 WRONG in both baseline runs).

## Decision
Join each PDF's pages into one text, chunk it, and store `page` (start) and `page_end`
for every chunk. Citations show ranges such as `p.6-7`. Retrieval hit counts a chunk if
the expected page lies within its page range.

## Results
| | Baseline | Run A | Run B | Run C (reference) |
|---|---|---|---|---|
| Correct | 49/61 (80%) | 53/61 | 53/61 | **53/61 (87%)** |
| Partial / Wrong | 4 / 8 | 5 / 3 | 4 / 4 | 4 / 4 |
| hit@5 | 91% | 77%* | 77%* | **96%** |

*Runs A and B were scored before `run_eval.py` checked `page_end`, so they counted only
each chunk's start page. Their answer verdicts are valid; their hit@5 is not.

hit@5 = 54/56 was confirmed three ways: `scripts/preflight.py`, an independent
re-implementation, and run C. Misses: #40, #43.

- 74 chunks (was 90); 32 cross a page boundary.
- Fixed: #17, #23 (the target), plus #8, #25.
- Answer accuracy was identical in all three runs (53/61), so the +4 gain over
  baseline is consistent, not noise.

## Remaining failures (run C)
- #40, #43: retrieval misses. #40 answered "I don't know" (the safe failure).
- #4: page retrieved, but "I don't know". Cause not yet confirmed (wrong chunk vs.
  over-abstention).
- #27: page retrieved, answer wrong (generation error; possibly confused with the
  FoF 95% row in the same table).
- PARTIAL #36, #41, #52, #60: answers drop a second condition (see judge spot-check).

## Lessons
- A metric can be wrong in the opposite direction to reality. Check the measurement
  before changing the system.
- `scripts/preflight.py` now runs before every commit (compile, chunk ranges,
  citation labels, retrieval hit@5 without LLM calls).

## Next
1. Reranker over a larger candidate set (targets #40, #43).
2. Prompt change to keep all conditions in answers (targets the PARTIAL pattern).