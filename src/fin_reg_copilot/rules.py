"""Allocation limits for mutual fund scheme categories, from the SEBI categorization circular.

Each rule keeps the exact quote and page it comes from, so preflight can verify it against the PDF.
"""

SOURCE = "mf_categorization_feb2026.pdf"

RULES = {
    "conservative_hybrid": {
        "name": "Conservative Hybrid Fund",
        "page": 9,
        "limits": {"equity": (10, 25), "debt": (75, 90)},
        "quotes": ["between 10% and 25% of total assets", "between 75% and 90% of total assets"],
    },
    "balanced_hybrid": {
        "name": "Balanced Hybrid Fund",
        "page": 9,
        "limits": {"equity": (40, 60), "debt": (40, 60)},
        "quotes": ["between 40% and 60% of total assets"],
    },
    "aggressive_hybrid": {
        "name": "Aggressive Hybrid Fund",
        "page": 9,
        "limits": {"equity": (65, 80), "debt": (20, 35)},
        # The circular omits "and" in the debt range; the quote matches the PDF text as printed.
        "quotes": ["between 65% and 80% of total assets", "between 20% 35% of total assets"],
    },
    "arbitrage": {
        "name": "Arbitrage Fund",
        "page": 10,
        "limits": {"equity": (65, 100)},
        "quotes": ["Minimum investment in equity & equity related instruments - 65% of total assets."],
    },
    "equity_savings": {
        "name": "Equity Savings Fund",
        "page": 10,
        "limits": {"equity": (65, 100), "debt": (10, 100)},
        "quotes": [
            "Minimum investment in equity & equity related instruments- 65% of total assets.",
            "Minimum Investment in debt- 10% of total assets.",
        ],
    },
}


def check_allocation(category, allocation):
    """Check an allocation (asset class -> % of total assets) against a category's limits.

    The result also lists every limit for the category, compliant or not.
    A limit that is broken makes the result non-compliant. If every given value is within its
    limits but a limited asset class is missing, the result is undetermined (compliant=None)
    instead of treating the missing value as 0%. Returns a dict instead of raising, so an agent
    can read the result as a tool response.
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
        "citation": f"[{SOURCE} p.{rule['page']}]",
    }