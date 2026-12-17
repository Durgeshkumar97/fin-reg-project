"""Allocation limits for mutual fund scheme categories, from the SEBI Master Circular for MFs.

Each rule keeps the exact quotes and the pages they come from, so preflight can verify them against
the PDF.

Source: Master Circular for Mutual Funds dated 20 March 2026, in force from 1 April 2026,
paragraph 3.8.3 (hybrid schemes). Until 2026-12-17 the rules cited the categorization circular of
26 February 2026, which the Master Circular rescinded; the limits are the same (ADR-0011, ADR-0012).
"""

SOURCE = "mf_master_circular_mar2026.pdf"

RULES = {
    "conservative_hybrid": {
        "name": "Conservative Hybrid Fund",
        "page": 36,
        "limits": {"equity": (10, 25), "debt": (75, 90)},
        "quotes": [
            ("Conservative Hybrid Fund Investment in equity & equity related instruments- "
            "between 10% and 25% of total assets"),
            "Investment in Debt instruments- between 75% and 90% of total assets",
        ],
    },
    "balanced_hybrid": {
        "name": "Balanced Hybrid Fund",
        # The table row starts on p.36 (equity) and continues on p.37 (debt).
        "page": 36,
        "page_end": 37,
        "limits": {"equity": (40, 60), "debt": (40, 60)},
        "quotes": [
            ("Balanced Hybrid Fund Equity & Equity related instruments- "
            "between 40% and 60% of total assets"),
            ("Debt instruments- between 40% and 60% of total assets "
            "No Arbitrage would be permitted in this scheme"),
        ],
    },
    "aggressive_hybrid": {
        "name": "Aggressive Hybrid Fund",
        "page": 37,
        "limits": {"equity": (65, 80), "debt": (20, 35)},
        "quotes": [
            ("Aggressive Hybrid Fund Equity & Equity related instruments- "
            "between 65% and 80% of total assets; "
            "Debt instruments- between 20% and 35% of total assets"),
        ],
    },
    "arbitrage": {
        "name": "Arbitrage Fund",
        "page": 37,
        "limits": {"equity": (65, 100)},
        "quotes": [
            ("Arbitrage Fund Scheme following arbitrage strategy. "
            "Minimum investment in equity & equity related instruments- 65% of total assets."),
        ],
    },
    "equity_savings": {
        "name": "Equity Savings Fund",
        "page": 38,
        "limits": {"equity": (65, 100), "debt": (10, 100)},
        "quotes": [
            ("Equity Savings Fund Minimum investment in equity & equity related instruments- "
            "65% of total assets."),
            "Minimum investment in debt- 10% of total assets.",
            "Net Long Equity Exposure- 15%- 40% of total assets.",
        ],
        # Needs the hedged/unhedged split, which this tool does not take as input.
        "not_checked": ["net long equity exposure must be 15-40% of total assets"],
    },
}


def rule_pages(rule):
    """Return the pages a rule's quotes come from, first to last."""
    return range(rule["page"], rule.get("page_end", rule["page"]) + 1)


def page_ref(rule):
    """Return the page reference used in citations, e.g. 'p.36' or 'p.36-37'."""
    end = rule.get("page_end", rule["page"])
    return f"p.{rule['page']}" if end == rule["page"] else f"p.{rule['page']}-{end}"


def check_allocation(category, allocation):
    """Check an allocation (asset class -> % of total assets) against a category's limits.

    The result also lists every limit for the category, compliant or not, and any rule of the
    category that this tool does not check. A broken limit, or given values that add up to more
    than 100%, makes the result non-compliant. If every given value is within its limits but a
    limited asset class is missing, the result is undetermined (compliant=None) instead of
    treating the missing value as 0%. Returns a dict instead of raising, so an agent can read the
    result as a tool response.
    """
    rule = RULES.get(category)
    if rule is None:
        return {"error": f"Unknown category '{category}'. Known categories: {sorted(RULES)}"}
    violations, missing = [], []
    for asset, (low, high) in rule["limits"].items():
        if asset not in allocation:
            missing.append(asset)
            continue
        value = allocation[asset]
        if not low <= value <= high:
            violations.append(f"{asset} {value}% is outside the allowed {low}-{high}%")
    total = sum(allocation.values())
    if total > 100:
        violations.append(f"the given values add up to {total}%, more than 100% of total assets")
    if violations:
        compliant = False
    elif missing:
        compliant = None
    else:
        compliant = True
    return {
        "category": rule["name"],
        "compliant": compliant,
        "violations": violations,
        "missing": missing,
        # Limits are returned even when the allocation is compliant, so an answer can state them
        # from the tool result instead of relying on the model to recall them.
        "limits": {asset: {"min": low, "max": high} for asset, (low, high) in rule["limits"].items()},
        # Rules of this category the tool cannot check; a "compliant" result does not cover them.
        "not_checked": rule.get("not_checked", []),
        "citation": f"[{SOURCE} {page_ref(rule)}]",
    }