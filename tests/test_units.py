"""Unit tests for pure functions; no PDFs, models or API calls needed."""
from fin_reg_copilot.ingest import chunk_text
from fin_reg_copilot.metrics import evidence_hit, normalize, retrieval_hit
from fin_reg_copilot.rag import page_label, rrf_merge, tokenize


def test_chunk_text_overlap_and_coverage():
    text = "a" * 2500
    chunks = chunk_text(text, size=1000, overlap=150)
    assert [start for start, _ in chunks] == [0, 850, 1700]
    assert all(len(chunk) <= 1000 for _, chunk in chunks)
    assert chunks[-1][0] + len(chunks[-1][1]) == len(text)


def test_page_label():
    assert page_label({"page": 6}) == "p.6"
    assert page_label({"page": 6, "page_end": 6}) == "p.6"
    assert page_label({"page": 6, "page_end": 7}) == "p.6-7"


def test_retrieval_hit_uses_page_range():
    case = {"sources": [{"file": "a.pdf", "page": 7}]}
    assert retrieval_hit(case, [{"source": "a.pdf", "page": 6, "page_end": 7}]) is True
    assert retrieval_hit(case, [{"source": "a.pdf", "page": 8, "page_end": 9}]) is False
    assert retrieval_hit({"sources": []}, []) is None


def test_evidence_hit_ignores_line_breaks():
    case = {"evidence": ["foo bar"]}
    assert evidence_hit(case, [{"text": "x foo\nbar y"}]) is True
    assert evidence_hit(case, [{"text": "foo baz"}]) is False
    assert evidence_hit({"sources": []}, []) is None


def test_normalize():
    assert normalize("a \n  b\t c") == "a b c"


def test_tokenize():
    assert tokenize("Reg 42(1), 20%") == ["reg", "42", "1", "20"]


def test_rrf_merge_rewards_items_in_both_lists():
    merged = rrf_merge([[{"id": 1}, {"id": 2}], [{"id": 2}, {"id": 3}]])
    assert [c["id"] for c in merged] == [2, 1, 3]