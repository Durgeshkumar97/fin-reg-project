# ADR-0011: Corpus currency and check_allocation fixes

**Status:** Accepted
**Date:** 2026-12-14

## Context

An outside review (12 Dec) found two problems, both verified before this ADR:

1. **Three of the five source circulars are no longer in force.** The SEBI Master Circular for Mutual
   Funds dated 20 March 2026 (HO/24/13/11(1)2026-IMD-POD-1/I/7602/2026), in force from 1 April 2026,
   rescinds the circulars listed in its Appendix (Sr. Nos. 1 to 34). The Appendix lists:
   - Borrowing by Mutual Funds, 13 Mar 2026 (`mf_borrowing_mar2026.pdf`)
   - Valuation of physical gold and silver, 26 Feb 2026 (`mf_gold_silver_valuation_feb2026.pdf`)
   - Categorization and rationalization of MF schemes, 26 Feb 2026 (`mf_categorization_feb2026.pdf`)

   The hybrid limits used by `check_allocation` appear unchanged in the Master Circular,
   paragraph 3.8.3. A borrowing addendum dated 25 Mar 2026 is not in the corpus.
   Source: https://www.sebi.gov.in/sebi_data/attachdocs/mar-2026/1774024028162.pdf
   (checked from a stored copy of the PDF dated 27 Oct 2026).

2. **`check_allocation` could say "compliant" when it should not:**
   - Balanced Hybrid with 60% equity and 60% debt passed: each value was in range, but they add up
     to 120%. The total was never checked.
   - Equity Savings passed without checking the 15-40% net equity limit, and the result did not say so.

The corpus was chosen without checking whether each circular was still in force, although the eval
set tests supersession between documents. The same check was never applied to the corpus itself.

## Decision

- `check_allocation`:
  - Given values that add up to more than 100% are a violation. Less than 100% is allowed (the rest
    can be cash or other assets).
  - A rule can list `not_checked` items; the result returns them, so a "compliant" answer cannot
    silently cover a rule the tool does not test. Equity Savings lists the net equity limit, which needs
    a hedged/unhedged split the tool does not take.
- `rules.py` documents that its source circular is rescinded and that the numbers match Master
  Circular paragraph 3.8.3.
- The README lists the corpus status under Known limitations.

## Consequences

- RAG answers that cite the three circulars cite rescinded documents. The facts tested by the eval
  may still be correct, but every citation to them is out of date. Until the corpus is updated, the
  system must not be presented as giving current regulatory answers.
- Eval scores are unchanged by this ADR; they measure retrieval and answering over this fixed corpus,
  not regulatory currency.
- Next milestone: add the Master Circular (748 pages) to the corpus, re-source the eval cases to it,
  record the in-force status of every document, and add a preflight check that flags rescinded sources.
