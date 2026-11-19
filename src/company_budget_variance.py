"""Company-only budget variance derived from authorized PQ-10 service output."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any, Iterable, Mapping


START_MONTH = date(2026, 1, 1)
END_MONTH = date(2026, 9, 1)
EXPECTED_MONTHS = tuple(
    date(2026, month, 1) for month in range(1, 10)
)


def company_budget_variance(trend: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """Roll up the already-authorized company month rows for Jan-Sep 2026."""
    selected = {
        row["month"]: row
        for row in trend
        if START_MONTH <= row["month"] <= END_MONTH
    }
    if set(selected) != set(EXPECTED_MONTHS):
        raise ValueError("Company budget variance requires all nine Jan-Sep 2026 months")

    actual = Decimal(0)
    budget = Decimal(0)
    for month in EXPECTED_MONTHS:
        row = selected[month]
        row_actual = row.get("actual")
        row_budget = row.get("budget")
        row_variance = row.get("variance")
        if any(value is None for value in (row_actual, row_budget, row_variance)):
            raise ValueError(f"Company budget variance has missing inputs for {month:%Y-%m}")
        row_actual = Decimal(str(row_actual))
        row_budget = Decimal(str(row_budget))
        row_variance = Decimal(str(row_variance))
        if row_actual - row_budget != row_variance:
            raise ValueError(f"Company budget variance does not reconcile for {month:%Y-%m}")
        actual += row_actual
        budget += row_budget

    if budget == 0:
        raise ValueError("Company budget variance percentage is undefined for a zero budget")
    variance = actual - budget
    return {
        "start_month": START_MONTH,
        "end_month": END_MONTH,
        "actual": actual,
        "budget": budget,
        "variance": variance,
        "variance_pct": Decimal(100) * variance / budget,
    }
