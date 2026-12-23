# ADR-0016: Choose the named-document chunk by question content

**Status:** Accepted (2026-12-22; follow-up to ADR-0014)

## Context

ADR-0014 reserves one top-k place for a document the question names by topic and month-year, but
takes that document's chunk in candidate order. For #63 the best candidate from the named
document was its cover page (p.1): the question's month, year, "rescinded" and "circular" words
match the cover, so the answer on p.12 never reached the top k. Skipping p.1 changed nothing.

## Decision

When a question names a document, rank every chunk of that document with the same reranker against
the question with its document reference removed (`content_query()`: month names, years,
"rescinded", "circular", "under the", and the document's topic words by 6-character prefix). The
best chunk goes first in the candidates, so the ADR-0014 reserve takes it.

- `NAMED_RERANK` (default 1); `NAMED_RERANK=0` restores ADR-0014 behaviour.
- The named document's chunks come from the in-memory BM25 records; no new index.
- Also: the cached Qdrant client is closed at exit (removes the `__del__` warning).

## Results

Retrieval only (no LLM), pages of the named-document chunks in the top 5:

| Case | off | on |
|---|---|---|
| #40 | 1, 1, 2 | 2, 1, 1 |
| #62 | 8 | 8 |
| #63 | 1 | 12 |
| #64 | 2 | 2 |
| #65 | 4, 1 | 4, 1 |

Main set, `run_20261222-1612` vs `run_20261221-1458` (58 scored):

- page hit 57 -> 58/58, evidence hit 55 -> 56/58 (misses #28, #36, both known)
- judge 60/0/3 -> 61/0/2; the only case that changed is #63 (WRONG -> CORRECT)

Held-out set, `run_20261222-1712` vs `run_20261222-1506` (run once):

- judge 17/1/2 -> 18/0/2. The only change is #107, PARTIAL -> CORRECT with the same retrieval
  result, so it is judge variation, not this change. #115 and #116 stay WRONG, as before.

## Consequences

- Known weakness: removing topic words can remove the subject of the question when it shares the
  document's topic word. #40 becomes "From what date does the take effect?" and #64 loses
  "intraday". Both still hit, but they are ranked by a thin query. If a case fails for this
  reason, remove only the phrase that names the document instead of every topic word.
- Cost: one extra rerank over the named document's chunks, only for questions that name one.
- Agent eval after this change: 19/0/0 (`agent_agent_20261223-1726`). Case #212 used all
  5 steps, so `MAX_STEPS` was raised from 5 to 6 to leave one step of margin.
