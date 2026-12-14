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
2. **Show the status to the model.** Each retrieved chunk is sent as
   `[file p.N | status]`, and the prompt says to rely on in-force sources and to state when a claim is
   supported only by a rescinded one. The agent's `search_circulars` tool uses the same labels.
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

- (a) Labels on the current corpus: pending.
- (b) Master Circular added: pending.
- (c) Held-out: pending.
