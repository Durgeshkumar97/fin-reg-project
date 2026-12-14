"""In-force status of every source document (ADR-0011, ADR-0012).

status is "in_force" or "rescinded". A document in force can still have clauses replaced by a later
circular; those are listed under "amended_by" (clause -> later document). Statuses were checked
against SEBI publications on CHECKED_ON; a later SEBI circular can change them.
"""

CHECKED_ON = "2026-12-14"

SOURCES = {
    "mf_master_circular_mar2026.pdf": {
        "title": "Master Circular for Mutual Funds",
        "date": "2026-03-20",
        "status": "in_force",
        "in_force_from": "2026-04-01",
        "amended_by": {
            "clause 5.9.1 (borrowing)": "mf_intraday_borrowing_jul2026.pdf",
            "paragraph 21.10 (SIF distributor certification)": "mf_distributor_certification_jul2026.pdf",
        },
    },
    "mf_intraday_borrowing_jul2026.pdf": {
        "title": "Intraday borrowings by mutual funds",
        "date": "2026-07",
        "status": "in_force",
    },
    "mf_distributor_certification_jul2026.pdf": {
        "title": "Certification for distributors of SIF products",
        "date": "2026-07",
        "status": "in_force",
    },
    "mf_categorization_feb2026.pdf": {
        "title": "Categorization and Rationalization of Mutual Fund Schemes",
        "date": "2026-02-26",
        "status": "rescinded",
        "rescinded_by": "mf_master_circular_mar2026.pdf",
        "rescinded_from": "2026-04-01",
    },
    "mf_gold_silver_valuation_feb2026.pdf": {
        "title": "Valuation of physical Gold and Silver held by mutual fund schemes",
        "date": "2026-02-26",
        "status": "rescinded",
        "rescinded_by": "mf_master_circular_mar2026.pdf",
        "rescinded_from": "2026-04-01",
    },
    "mf_borrowing_mar2026.pdf": {
        "title": "Borrowing by Mutual Funds",
        "date": "2026-03-13",
        "status": "rescinded",
        "rescinded_by": "mf_master_circular_mar2026.pdf",
        "rescinded_from": "2026-04-01",
    },
}


def status_label(filename):
    """Short status text for a source, shown to the LLM next to each retrieved chunk."""
    src = SOURCES.get(filename)
    if src is None:
        return "status unknown"
    if src["status"] == "rescinded":
        return f"RESCINDED from {src['rescinded_from']} by {src['rescinded_by']}"
    amended = src.get("amended_by", {})
    if amended:
        parts = "; ".join(f"{clause} replaced by {doc}" for clause, doc in amended.items())
        return f"in force; {parts}"
    return "in force"