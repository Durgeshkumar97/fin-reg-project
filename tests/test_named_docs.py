"""Tests for named_docs(): which document a question names (ADR-0014)."""
from fin_reg_copilot.rag import named_docs

CAT = "mf_categorization_feb2026.pdf"
BORROW = "mf_borrowing_mar2026.pdf"
INTRADAY = "mf_intraday_borrowing_jul2026.pdf"
DISTRIBUTOR = "mf_distributor_certification_jul2026.pdf"


def test_topic_and_month_year_name_a_document():
    q = "Under the rescinded February 2026 categorization circular, within what period did schemes comply?"
    assert set(named_docs(q)) == {CAT}


def test_month_tells_apart_documents_with_the_same_topic():
    assert set(named_docs("Under the March 2026 borrowing circular, who bore the cost?")) == {BORROW}
    assert set(named_docs("What does the July 2026 intraday borrowing circular allow?")) == {INTRADAY}


def test_short_month_and_british_spelling():
    assert set(named_docs("Under the Feb 2026 categorisation circular, what changed?")) == {CAT}


def test_distributor_circular():
    q = "From when do the SIF distributor certification rules in the July 2026 circular apply?"
    assert set(named_docs(q)) == {DISTRIBUTOR}


def test_no_named_document():
    assert not named_docs("What is the minimum investment for a Mid Cap Fund?")


def test_master_circular_is_never_named():
    assert not named_docs("What does the March 2026 Master Circular say about Mid Cap Funds?")
