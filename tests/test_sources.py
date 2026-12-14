"""Consistency checks for the source status table; no PDFs needed."""
from fin_reg_copilot.sources import SOURCES, status_label


def test_every_source_has_a_valid_status():
    for name, src in SOURCES.items():
        assert src["status"] in {"in_force", "rescinded"}, name
        assert src["title"] and src["date"], name


def test_rescinded_sources_point_to_a_known_in_force_document():
    for name, src in SOURCES.items():
        if src["status"] == "rescinded":
            assert SOURCES[src["rescinded_by"]]["status"] == "in_force", name
            assert src["rescinded_from"], name


def test_amendments_point_to_known_in_force_documents():
    for src in SOURCES.values():
        for doc in src.get("amended_by", {}).values():
            assert SOURCES[doc]["status"] == "in_force"


def test_status_labels():
    assert status_label("mf_borrowing_mar2026.pdf").startswith("RESCINDED from 2026-04-01")
    assert status_label("mf_intraday_borrowing_jul2026.pdf") == "in force"
    assert "clause 5.9.1 (borrowing) replaced by" in status_label("mf_master_circular_mar2026.pdf")
    assert status_label("unknown.pdf") == "status unknown"