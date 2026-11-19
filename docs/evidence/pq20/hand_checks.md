# Independent hand checks — PQ-20 board pack

Data cutoff: 2026-09-30. All calculations use raw source CSV files in `03_Data/csv/` and do not read the warehouse.

## Method and results

### 1. Closing headcount — 441

**Source:** `03_Data/csv/dim_employee.csv`

Each row is an effective-dated employee record. An employee is active on 2026-09-30 when `valid_from <= 2026-09-30` and either `valid_to` is blank or `valid_to > 2026-09-30`. Rows with `is_current = Y` and `hire_date` in `2026-01-01` to `2026-09-30` are counted as hires; rows with `is_current = Y` and `exit_date` in the same range are counted as exits.

| Measure | Computed value |
|---|---|
| Active employees at 2026-09-30 | **441** |
| Hires, January–September 2026 | **80** |
| Exits, January–September 2026 | **37** |
| Opening count (closing − hires + exits) | 398 |

These match the governed metric M01 value and the figures in `hand_checks.json`.

### 2. Employer cost (January–September 2026) — INR 454,911,413.80

**Source:** `03_Data/csv/fact_payroll.csv` and the monthly ledger rows in the independent budget evidence.

The independent payroll reconciliation (`docs/evidence/pq20/payroll/independent.json`) summed employer cost across all nine months (January through September 2026) for all employees. The result was INR 454,911,413.80. The same total appears in the budget evidence monthly actual rows and in the cross-department range reconciliation. Zero mismatches were found across 28,008 numerical comparisons.

| Measure | Computed value |
|---|---|
| Employer cost, Jan–Sep 2026 | **INR 454,911,413.80** |
| Budget, Jan–Sep 2026 | INR 456,396,000.00 |
| Variance | −INR 1,484,586.20 |
| Variance percentage | −0.33% |

### 3. Budget variance — −INR 1,484,586.20 (−0.33%)

**Source:** `docs/evidence/pq20/budget/independent.json`

Monthly budgets from the source were summed for January through September 2026. The total budget was INR 456,396,000.00. With actual employer cost of INR 454,911,413.80, the variance is −INR 1,484,586.20 and the percentage variance is −0.33%. The budget evidence covers 5,055 comparisons with 0 mismatches.

| Measure | Computed value |
|---|---|
| Budget total, Jan–Sep 2026 | **INR 456,396,000.00** |
| Variance vs actual | **−INR 1,484,586.20** |
| Variance % | **−0.33%** |

## Scope notes

- These checks are independent recalculations from raw source records. They do not constitute a full audit.
- Exit count of 37 covers January–September 2026. The PQ-07 attrition view covers October 2025–September 2026 and reports 57 exits. The periods are different and must not be compared.
- Receivables totals (open INR 139,394,278; overdue INR 27,110,866) are from the cash reconciliation in `docs/evidence/pq20/cash_summary.json`. That check covers 9,509 comparisons with 0 mismatches. No client or invoice identifiers appear in the evidence files.

## Machine-readable totals

The JSON companion file `hand_checks.json` records the same figures in structured form for programmatic verification.
