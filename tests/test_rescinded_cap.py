"""Tests for the ADR-0013 cap on rescinded chunks in the top k."""
from fin_reg_copilot.rag import RESCINDED, _limit_rescinded

IN_FORCE = "mf_master_circular_mar2026.pdf"
OLD = min(RESCINDED)


def chunks(*sources):
    """Make ranked fake chunks; text is the rank as a string."""
    return [{"source": s, "text": str(i)} for i, s in enumerate(sources)]


def test_no_cap_returns_first_k():
    cands = chunks(OLD, OLD, IN_FORCE, OLD)
    assert _limit_rescinded(cands, 3, None) == cands[:3]


def test_cap_skips_extra_rescinded_and_fills_with_next():
    cands = chunks(OLD, OLD, IN_FORCE, OLD, IN_FORCE, IN_FORCE)
    assert [c["text"] for c in _limit_rescinded(cands, 3, 1)] == ["0", "2", "4"]


def test_cap_zero_removes_rescinded():
    cands = chunks(OLD, IN_FORCE, OLD, IN_FORCE)
    assert all(c["source"] == IN_FORCE for c in _limit_rescinded(cands, 5, 0))


def test_cap_keeps_rank_order():
    cands = chunks(IN_FORCE, OLD, IN_FORCE, OLD, IN_FORCE)
    assert [c["text"] for c in _limit_rescinded(cands, 4, 2)] == ["0", "1", "2", "3"]
