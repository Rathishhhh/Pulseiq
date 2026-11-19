"""I compare published API values with two direct raw CSV calculations."""

from __future__ import annotations

import csv
from datetime import date
from decimal import Decimal
import json
from pathlib import Path

from fastapi.testclient import TestClient

from api.main import app


ROOT = Path(__file__).resolve().parents[1]
MONTH = "2026-09"
MONTH_END = date(2026, 9, 30)


def rows(filename: str) -> list[dict[str, str]]:
    with (ROOT / "03_Data" / "csv" / filename).open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def main() -> None:
    employees = rows("dim_employee.csv")
    active_ids = {
        row["employee_id"] for row in employees
        if row["hire_date"] and date.fromisoformat(row["hire_date"]) <= MONTH_END
        and (not row["exit_date"] or date.fromisoformat(row["exit_date"]) > MONTH_END)
        and date.fromisoformat(row["valid_from"]) <= MONTH_END <= date.fromisoformat(row["valid_to"])
    }
    payroll = rows("fact_payroll.csv")
    payroll_total = sum((Decimal(row["employer_cost"]) for row in payroll if row["period_end_date"].startswith(MONTH) and row["employer_cost"]), Decimal(0))
    records = []
    with TestClient(app) as client:
        for slug, expected in (("headcount", Decimal(len(active_ids))), ("employer-payroll-cost", payroll_total)):
            response = client.get(f"/metrics/{slug}?month={MONTH}")
            response.raise_for_status()
            actual = Decimal(response.json()["value"])
            records.append({"metric": slug, "period": MONTH, "raw_recomputed": str(expected), "api_value": str(actual), "matches": actual == expected})
    report = {"checks": len(records), "mismatches": sum(not row["matches"] for row in records), "records": records}
    target = ROOT / "docs" / "evidence" / "pq19" / "raw_independent_checks.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    if report["mismatches"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
