# ADR-0013: Rescinded duplicates in retrieval

**Status:** Proposed (2026-12-17)

## Context
- The corpus keeps three rescinded circulars so that questions about past rules and document facts
  can be answered (main #26, #46, #61; held-out #116, #118).
- `retrieve()` ignores source status; the status is only a label in the prompt (ADR-0011).
- Main set (59 questions): rescinded chunks are 98 of 295 retrieved chunks (33%); 48 questions get at
  least one. The index holds only 64 rescinded chunks, so the same few chunks crowd many questions.
  In run `20261216-1514`, 37 of 59 answers cite a rescinded PDF; 3 cases need one (ADR-0012).
- Text duplication (`scripts/rescinded_overlap.py`, share of each rescinded chunk's 4-token shingles
  found anywhere in the in-force PDFs): 58 of 64 chunks score 0.6 or more, 6 score below.
- The measure cannot separate the two kinds of rescinded text that are not in the Master Circular:
  rules it changed (old debt category names, categorization p.8: 0.80; "Net equity exposure", p.9:
  0.67 and p.10: 0.59) and facts only the rescinded circulars state ("London Bullion" 0.35,
  "January 14, 2026" 0.25-0.47, "Solutions oriented" 0.59). The "Solutions oriented" sentence and the
  old "Net equity exposure" rule are in the same chunk.

## Options
- **A. Remove rescinded PDFs from the index.** Simplest; loses the 5 cases that need them.
- **B. Down-rank rescinded chunks unless the question asks about the past.** Needs a rule for "asks
  about the past"; brittle.
- **C. At query time, drop a rescinded chunk when an in-force chunk in the same top k has similar
  text.** Measured: only 24 of 98 retrieved rescinded chunks have such a twin in the same top k
  (Jaccard >= 0.6); the twin is often missing because the rescinded chunk took its place.
- **D. At ingest, hide rescinded chunks whose text is mostly in the in-force PDFs** (containment
  >= 0.6, 4-token shingles). Keeps 6 of 64 chunks. No margin: the cut falls on a chunk that mixes a
  unique fact with a changed rule.
- **E. Cap rescinded chunks in the top k** (1 or 2) and fill the rest with the next in-force chunks.
  No text matching; questions about the past keep a slot; does not stop a changed-rule chunk from
  taking that slot.

## Plan
- Implement E (cap 1, cap 2) and D (0.6) behind a config setting; the default keeps current behaviour.
- Compare on the main set only: retrieval metrics first (no LLM), then the full eval for the best one
  or two: correct / partial / wrong, answers citing a rescinded PDF, and the 3 cases that need one.
- Run the held-out set once at the end with the chosen option.

## Decision
Pending.
