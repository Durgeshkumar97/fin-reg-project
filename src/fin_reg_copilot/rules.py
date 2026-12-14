"""Allocation limits for mutual fund scheme categories, from the SEBI categorization circular.

Each rule keeps the exact quote and page it comes from, so preflight can verify it against the PDF.

Source status: the categorization circular (26 Feb 2026) was rescinded from 1 April 2026 by the
SEBI Master Circular for Mutual Funds dated 20 March 2026. The same limits appear in its
paragraph 3.8.3, so the numbers are current; the citations point to the older circular (ADR-0011).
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
        # Needs the hedged/unhedged split, which this tool does not take as input.
        "not_checked": ["net equity exposure must be 15-40% of total assets"],
    },
}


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
        "citation": f"[{SOURCE} p.{rule['page']}]",
    }
