"""Unit tests for the allocation rule checker."""
from fin_reg_copilot.rules import RULES, check_allocation


def test_compliant_allocation():
    result = check_allocation("conservative_hybrid", {"equity": 20, "debt": 80})
    assert result["compliant"] is True
    assert result["violations"] == []
    assert result["citation"] == "[mf_master_circular_mar2026.pdf p.36]"


def test_violations_are_listed_per_asset():
    result = check_allocation("conservative_hybrid", {"equity": 30, "debt": 70})
    assert result["compliant"] is False
    assert len(result["violations"]) == 2


def test_boundaries_are_inclusive():
    assert check_allocation("aggressive_hybrid", {"equity": 65, "debt": 35})["compliant"] is True
    assert check_allocation("aggressive_hybrid", {"equity": 80, "debt": 20})["compliant"] is True

def test_missing_asset_makes_result_undetermined():
    result = check_allocation("equity_savings", {"equity": 72})
    assert result["compliant"] is None
    assert result["missing"] == ["debt"]
    assert result["violations"] == []


def test_violation_is_final_even_with_missing_asset():
    result = check_allocation("equity_savings", {"equity": 60})
    assert result["compliant"] is False
    assert result["missing"] == ["debt"]
    
def test_unknown_category_returns_error():
    assert "error" in check_allocation("liquid", {"debt": 100})


def test_every_rule_has_limits_quotes_and_page():
    for rule in RULES.values():
        assert rule["limits"] and rule["quotes"] and rule["page"] > 0

def test_result_includes_limits_even_when_compliant():
    result = check_allocation("conservative_hybrid", {"equity": 20, "debt": 80})
    assert result["compliant"] is True
    assert result["limits"] == {"equity": {"min": 10, "max": 25}, "debt": {"min": 75, "max": 90}}


def test_total_over_100_is_a_violation():
    result = check_allocation("balanced_hybrid", {"equity": 60, "debt": 60})
    assert result["compliant"] is False
    assert any("120" in v for v in result["violations"])


def test_equity_savings_reports_unchecked_net_equity():
    result = check_allocation("equity_savings", {"equity": 70, "debt": 20})
    assert result["compliant"] is True
    assert result["not_checked"] == ["net long equity exposure must be 15-40% of total assets"]
    assert check_allocation("conservative_hybrid", {"equity": 20, "debt": 80})["not_checked"] == []


def test_citation_covers_both_pages_of_balanced_hybrid():
    """The Balanced Hybrid row spans two pages, so its citation gives a page range."""
    result = check_allocation("balanced_hybrid", {"equity": 50, "debt": 50})
    assert result["citation"] == "[mf_master_circular_mar2026.pdf p.36-37]"
