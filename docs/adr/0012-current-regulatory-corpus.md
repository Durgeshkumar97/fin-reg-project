# ADR-0012: Toward a current regulatory corpus

**Status:** Accepted (plan; results are added as each step lands)
**Date:** 2026-12-14

## Context

ADR-0011 found that 3 of the 5 source circulars were rescinded on 1 April 2026 by the SEBI Master
Circular for Mutual Funds (20 March 2026). The Master Circular is itself partly amended: a July 2026
circular replaces its clause 5.9.1 (borrowing) and another July 2026 circular amends paragraph 21.10
(SIF distributor certification). A compliance assistant must not present rescinded text as current,
and must say so when the only support it has is a rescinded document.

## Decision

1. **Keep rescinded documents, label them.** `src/fin_reg_copilot/sources.py` is the single record of
   each document's status (in force or rescinded, by what, from when) and of amended clauses, with
   the date it was checked. Supersession becomes visible, not hidden.
2. **Show the status to the model.** Each retrieved chunk is sent as `[file p.N | status]`. The prompt
   says to answer from the context first, never to refuse because a source is rescinded, to follow the
   in-force source when sources disagree, and to end with one sentence when a claim rests on a
   rescinded source. The agent's `search_circulars` tool uses the same labels and rule.
3. **Preflight** fails if a PDF in `data/raw` has no entry in `SOURCES`.
4. **Add the Master Circular** (748 pages, about 1.4 million characters, no image-only pages) to the
   corpus. Expected size: about 1,650 chunks, up from 74 (estimate from chunk size and overlap).
5. **Re-source the eval cases.** A script searches the Master Circular text for each evidence quote and
   proposes the new page; quotes that are not found word for word are checked by hand. The old source
   is kept on each case as history.
6. **Measure one change at a time:** (a) labels on the current corpus, full RAG eval;
   (b) Master Circular added, full RAG eval; (c) held-out set once at the end.

## Risks

- A 20x larger corpus may lower retrieval hit rates (more near-duplicate passages). That drop is a
  result to report, not hide.
- Amendments are recorded per document, not per chunk: a Master Circular chunk from clause 5.9.1 is
  labelled with the whole amendment list, not marked as replaced itself.
- Statuses are as of the checked date; later SEBI circulars can change them.

## Results

- (a) Labels on the current corpus (main set, 61 cases):
  - First prompt ("Rely on sources that are in force"): 56 correct / 1 partial / 4 wrong
    (`run_20261214-1434`). The model refused #29 ("I don't know ... because the source ... has been
    RESCINDED") and turned #60 into a list of rescinded provisions. Wording fault, not a label fault.
  - Revised prompt (answer first; do not refuse because a source is rescinded; one closing sentence):
    57 / 2 / 2 (`run_20261214-1540`), vs 58 / 3 / 0 before labels (`run_20261207-2240`). #29 fixed.
    The two WRONG (#28 retrieval miss, #36 table parsing) were PARTIAL before; in the 1434 run their
    answers were substantively wrong (not read for 1540), so this looks like stricter grading of
    already-failing cases. Within the ±4 run-to-run noise.
  - Retrieval unchanged: page hit@5 98%, evidence hit@5 96%.
  - The agent prompt got the same rule; the agent eval was not rerun.
- (b) Master Circular added: 56 correct / 1 partial / 2 wrong on 59 re-sourced cases; see Result (b) below.
- (c) Held-out: 18 correct / 0 partial / 2 wrong on 20 re-sourced cases; see Result (c) below.

## Result (b): main set on the current corpus (2026-12-16)

**Setup**
- Corpus: 6 PDFs (Master Circular and two July 2026 circulars in force; three rescinded), 1,718 chunks, status labels as in ADR-0011.
- Cases: 46 of 61 main cases cited a rescinded source. Each was reviewed against the in-force PDFs
  (`resource_cases.py`, `review_proposals.py`, `save_decisions.py`, `apply_resourcing.py`):
  28 accepted as proposed, 14 edited by hand, 2 kept on the rescinded source (#26, #46: the only
  or the historically correct source), 2 dropped (#43, #60; reasons in `eval/resourcing/eval_cases_dropped.jsonl`).
  #61 cites the Master Circular plus the rescinded borrowing circular (notification date).
- Expected answers changed for 5 cases: #1 (renamed debt categories), #24 (debt detail removed),
  #25 ("net long" equity exposure), #29 (fixed date August 26, 2026), #56 (MC 3.9.1 now defines the ranks).
  Old sources and answers are kept in `sources_history` and `expected_history`.
- Run: `eval/results/run_20261216-1514.jsonl`, 59 cases.

**Results**

| Run | Cases | Correct | Partial | Wrong |
|---|---|---|---|---|
| 7 Dec, old corpus, no labels | 61 | 58 | 3 | 0 |
| Labels, revised prompt | 61 | 57 | 2 | 2 |
| 16 Dec, current corpus, re-sourced cases | 59 | 56 | 1 | 2 |

Not like-for-like: the case set, 44 sources and 5 expected answers changed, and the corpus grew.
The result is within the run-to-run noise (about ±4 cases) of the earlier runs.

Retrieval (no LLM): page hit@5 51/54 (misses #35, #37, #45); evidence hit@5 51/54 (misses #28, #36, #37).
#35 and #45 retrieve the evidence text from a different page: the Master Circular repeats some
passages and the review picked one page, so the page metric counts a miss.

**Failures**
- #36 WRONG: "I don't know"; the evidence chunk is not retrieved (table parsing, known).
- #37 PARTIAL: refers to Annexure 1C(i) instead of listing the regions; evidence not retrieved (known).
- #59 WRONG (negative): answers with an unrelated SIP figure (upfront trail commission for SIPs up to
  Rs 3,000) instead of saying the documents do not state a minimum SIP. New in this run.

**Finding: rescinded duplicates**
- 37 of 59 answers cite at least one rescinded PDF, and 30 cite both a rescinded PDF and the Master
  Circular. Only 3 cases (#26, #46, #61) need a rescinded source. The Master Circular carries over the
  rescinded circulars' text almost word for word (30 evidence quotes matched exactly), so retrieval
  returns both copies.
- Label behaviour: of the 37 answers citing a rescinded PDF, 34 end with the rescinded note; 3 do not
  (#21, #27, #47). 3 answers add the note without citing a rescinded PDF (#20, #24, #30).
- Risk: where the Master Circular changed a rule (e.g. #1), a retrieved rescinded chunk can put the old
  rule into the answer. #1 gave the new rule in this run.

**Follow-ups (not decided here)**
- Rescinded duplicates: remove rescinded PDFs from the index, down-rank them unless the question asks
  about the past, or de-duplicate near-identical chunks in favour of the in-force one. To be decided in a
  new ADR, with an eval run per option.
- #59: negative questions answered with related but non-answering context.
- Result (c): held-out set.

## Result (c): held-out set on the current corpus (2026-12-17)

**Setup**
- 15 of 21 held-out cases cited a rescinded source. They were re-sourced from the PDFs only, without
  looking at model answers, and committed (`accf9d1`) before the run: 12 edit, 2 keep (#116: the reason
  for the valuation change is stated only in the rescinded gold/silver circular; #118: asks for the issue
  date of two documents in the set), 1 drop (#117, same reason as main #43). No expected answer changed.
- Run: `eval/results/run_20261217-1256-heldout_cases.jsonl`, 20 cases, run once.

| Run | Cases | Page hit@5 | Correct | Partial | Wrong |
|---|---|---|---|---|---|
| 8 Dec, old corpus (ADR-0008) | 21 | 18/18 | 21 | 0 | 0 |
| 17 Dec, current corpus | 20 | 15/17 | 18 | 0 | 2 |

**Cases**
- #115 WRONG: retrieval miss. The answer page (distributor circular p.2, "with immediate effect") is not
  in the top 5: four of the five chunks come from the Master Circular (p.251-257, p.310-311, p.668-669)
  and one from the distributor circular p.1. The model correctly said "I don't know". Correct on 8 Dec
  with the smaller corpus: the first observed case of the Master Circular crowding out a short circular.
- #119 WRONG (negative): the expected answer is "I don't know", but the Master Circular (p.79, para 5.6.5) states
  the liquid fund exit load rule and the answer cites it. The ground truth is stale: the larger corpus
  answers a question the old corpus did not. To be relabelled in a separate commit before the next
  held-out run; this run's score stays as recorded.
- #107 CORRECT by the judge, but the answer says the Conservative Hybrid Fund ranges are not specified and
  gives the Conservative Hybrid FoF ranges, which happen to be the same numbers. The answer page (MC p.36)
  was not retrieved. Judge leniency: the score stays as recorded.

**Conclusion**
- Main set 56/1/2 (within noise); held-out 18/0/2 against 21/0/0. Of the three held-out problems, two
  come from the larger corpus: more pages compete for the top 5 (#115, #107), and a negative case went
  stale because the corpus now contains the answer (#119).
- The current corpus stays: the Master Circular is the in-force source, and the old corpus gave wrong
  rules with full confidence.
- Follow-ups: rescinded duplicates (new ADR); retrieval of short in-force circulars next to the Master
  Circular (e.g. per-document diversity in the top k), tuned on the main set only; re-check negative cases
  whenever the corpus changes; judge strictness (#107).

## Follow-up (2026-12-17): agent set and check_allocation

- Agent cases: 17 of 20 cited the rescinded categorization circular. 16 moved to the Master Circular
  (p.36-38, p.183, p.3); #210 dropped (same reason as main #43). No expected answer changed.
- `rules.py` now cites Master Circular para 3.8.3 (p.36-38; Balanced Hybrid p.36-37) instead of the
  rescinded circular. The limits are unchanged; the Aggressive Hybrid quote now matches the Master
  Circular text ("between 20% and 35%"). Preflight checks rule quotes across all cited pages.
- Agent eval `eval/results/agent_agent_20261217-1359.jsonl` (baseline agent, 19 cases): 18 correct,
  1 partial, 0 wrong; tool use 19/19; compliance 13/13. No answer cites the rescinded circular; 16 of 19
  cite the Master Circular (the 3 out-of-scope cases cite nothing).
- #220 PARTIAL is a judge miss: the answer states both violations with the right limits and citation.
  With held-out #107 (judged CORRECT on a wrong answer), the judge errs in both directions.
