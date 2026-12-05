"""Retrieval metrics shared by the eval runner and the preflight checks."""


def normalize(text):
    """Collapse all whitespace so line breaks from PDF extraction do not affect matching."""
    return " ".join(text.split())


def retrieval_hit(case, sources):
    """Return True if an expected page lies in a retrieved chunk's page range (None if negative)."""
    if not case["sources"]:
        return None  # Negative cases have no expected source, so retrieval is not scored.
    got = [(s["source"], s["page"], s.get("page_end", s["page"])) for s in sources]
    return any(
        f == e["file"] and p0 <= e["page"] <= p1
        for e in case["sources"]
        for f, p0, p1 in got
    )


def evidence_hit(case, sources):
    """Return True if every evidence quote appears in the retrieved text, or None if there is none."""
    if not case.get("evidence"):
        return None
    retrieved = normalize(" ".join(s["text"] for s in sources))
    return all(normalize(e) in retrieved for e in case["evidence"])