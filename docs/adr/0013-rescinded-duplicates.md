# ADR-0013: Rescinded duplicates in retrieval

**Status:** Accepted (2026-12-17)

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

## Results (main set)
Retrieval (`scripts/compare_rescinded_cap.py`, no LLM; 54 cases with sources):

| Cap | Page hit@5 | Evidence hit@5 | Rescinded chunks per question | #26, #46, #61 evidence |
|---|---|---|---|---|
| none | 51/54 | 51/54 | 1.66 | all found |
| 2 | 53/54 | 51/54 | 1.44 | all found |
| 1 | 54/54 | 52/54 | 0.81 | all found |
| 0 (like option A) | 52/54 | 49/54 | 0.00 | none found |

Full eval with cap 1 (`run_20261217-1657`): 57 correct / 0 partial / 2 wrong, against 56 / 1 / 2
without a cap (`run_20261216-1514`). #37 moved from PARTIAL to CORRECT because its evidence chunk now
reaches the top 5; #36 (table parsing) and #59 (negative) are unchanged. The score change is within
run-to-run noise; the retrieval change is not.

Answers citing a rescinded PDF: 37 of 59 without a cap, 32 of 59 with cap 1; #26, #46 and #61 still
cite the rescinded source they need. The cap frees retrieval slots but does not stop the model citing
the one rescinded duplicate it still sees.

## Decision
Option E with cap 1, now the default (`RESCINDED_CAP`; set it empty for no cap). Options C and D are
not adopted: text matching cannot separate changed rules from facts only the rescinded circulars state.
Option A (cap 0) loses the cases that need a rescinded source and lowers evidence hit.

## Held-out (run once, `run_20261217-1718-heldout_cases`)
18 correct / 0 partial / 2 wrong, the same total as without a cap (`run_20261217-1256`), but different cases:
- #119 now correct: it was relabelled to a fact case after the earlier run (not an effect of the cap).
- #115 still wrong: the short distributor circular is not retrieved (ADR-0012).
- #116 newly wrong: it needs the rescinded gold/silver circular's reason for the change. Without a cap
  three gold/silver chunks reach the top 5; with cap 1 only the highest-ranked one stays (p.1-2,
  valuation norms) and the chunk with the reason (p.1, consultation text, containment 0.25) is dropped.
- A risk for #118 (two rescinded chunks needed) was expected; it occurred on #116 instead; #118 passed.

Process note: this decision and the config change were committed after the held-out run, not before;
the #118 risk was stated in the working session but not in git history first.

Consequence: cap 1 keeps the highest-ranked rescinded chunk, which can be a near-duplicate rather than
the chunk with the unique fact. Cap 1 stays the default for now. Any change (cap 2, or keeping the
least-duplicated rescinded chunk under the cap) must be chosen on new main-set cases of this kind;
#116 is no longer a clean held-out test for it.

## Follow-ups
- Add main-set cases about past rules and reasons stated only in the rescinded circulars; compare cap 1,
  cap 2 and "least-duplicated rescinded chunk first" on them.
- Prompt: when an in-force source states the same thing, cite only the in-force source. Evaluate on
  the main set; target fewer rescinded citations with #26, #46, #61 unchanged.
- Agent eval with the cap (the agent uses the same `retrieve()`).

## Agent eval with cap 1 (2026-12-17)
- Without a cap (`agent_agent_20261217-1359`): 18/1/0, tools 19/19, answers citing a rescinded PDF 1 [209].
- With cap 1 (`agent_agent_20261217-1758`): 19/0/0, tools 19/19, answers citing a rescinded PDF 3 [209, 211, 212].
- #220 moved from PARTIAL to CORRECT; it uses only `check_allocation`, not retrieval, so this is judge
  variation, not an effect of the cap. The agent's retrieval cases (#208, #209) stay correct.

## Main-set history cases (2026-12-17)
Added #62-#65 to the main set (not based on held-out content): questions about rules as stated in the
rescinded circulars. Evidence found in the top 5 (`scripts/compare_rescinded_cap.py`):

| Case | none | cap 2 | cap 1 | cap 0 |
|---|---|---|---|---|
| #62 old InvIT exclusions (categorization p.9) | yes | yes | yes | no |
| #63 old 6-month compliance period (categorization p.12) | no | no | no | no |
| #64 cost of intraday borrowing, para 10.9 (borrowing p.2) | no | no | no | no |
| #65 sectoral overlap, 3 years then merger (categorization p.4) | yes | yes | yes | yes |

- No case passes without a cap or with cap 2 and fails with cap 1, so the held-out #116 pattern did not
  recur on the main set; cap 1 stays the default. Four cases are a small sample.
- #65 does not need the rescinded source: the Master Circular carries the same sentence.
- #63 and #64 miss retrieval with or without a cap: questions phrased against a rescinded circular
  retrieve poorly. Separate follow-up.
- Eval of the four (`run_20261217-2137-subset.jsonl`): #62 and #65 correct, #63 and #64 wrong (evidence not retrieved).
- Main set with the new cases, cap 1: page hit 56/58, evidence hit 54/58.
