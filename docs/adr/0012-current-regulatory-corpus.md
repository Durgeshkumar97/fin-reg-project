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
- (b) Master Circular added: pending.
- (c) Held-out: pending.
