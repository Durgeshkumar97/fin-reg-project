"""Tests for content_query(): the question without its document reference (ADR-0014 follow-up)."""
from fin_reg_copilot.rag import content_query

CAT = "mf_categorization_feb2026.pdf"


def test_removes_status_month_year_topic_and_circular():
    q = ("Under the rescinded February 2026 categorization circular, "
         "within what period did existing schemes have to comply with it?")
    assert content_query(q, [CAT]) == "within what period did existing schemes have to comply with it?"


def test_short_month_and_british_spelling():
    q = "Under the Feb 2026 categorisation circular, what changed?"
    assert content_query(q, [CAT]) == "what changed?"


def test_question_without_a_reference_is_unchanged():
    q = "What is the exit load for a Liquid Fund?"
    assert content_query(q, [CAT]) == q
