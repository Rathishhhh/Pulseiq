# Task 20 reconciliation summary

The current signed reporting generation was verified before preparing the board pack. It is generation `bc2db280760a4befbf9f04d3edbcb81c`, evaluated at `2026-11-19T13:41:56.014784+00:00`. Its signature and source hashes verified, and it was within the 24-hour freshness window during this session. The generation used by earlier evidence files (`5ef9d747e2894703ba4df20b21723a67`) was also valid at the time it was produced; both generations report identical check counts, gate status and figures.

| Area | Result | Evidence and scope |
|---|---|---|
| Reporting quality | PARTIAL — KNOWN LIMIT | 13 PASS, 0 FAIL, 0 ERROR, 1 NOT_EVALUATED. DQ-C11 lacks accepted current attrition-risk and anomaly inputs; the company AI gate remains BLOCK. HR was asked for a feed; no reply received. This is a documented source-limited known limit. |
| Payroll | PASS | 28,008 numerical comparisons; 0 mismatches. Covers 18 payroll-ledger monthly checks, 54 signed company monthly comparisons, 22,020 employee-month monetary comparisons, and department and role breakdowns. Evidence: `docs/evidence/pq20/payroll/independent.json`. |
| Budget vs actual | PASS | 5,055 comparisons; 0 mismatches. January–September 2026 actual is INR 454,911,413.80; budget is INR 456,396,000.00; variance is −INR 1,484,586.20 (−0.33%). Evidence: `docs/evidence/pq20/budget/independent.json`. |
| Receivables and cash movement | PASS | 9,509 comparisons; 0 mismatches. Receivables ageing ties to open balance; recorded cash bridge difference is zero. Totals: open INR 139,394,278; overdue INR 27,110,866 (19.45%). No client names or invoice identifiers appear in the evidence files. Evidence: `docs/evidence/pq20/cash_summary.json` and `docs/evidence/pq20/cash_independent.json`. |
| Team productivity sample | PARTIAL | 8,240 comparisons across the accepted sample. Twenty source rows were quarantined. The sample covers Platform Core and selected sprints; it is not a real-time operational measure. Evidence: `docs/evidence/pq20/pq08_team_independent.json`. |
| Cross-department reporting | PASS WITH LIMITS | January–September range: 90 monthly rows, 203 protected cells. Payroll difference is zero; PQ-09 status is MATCH. Default month: 10 released comparisons, 19 protected cells. Protected and unavailable values remain withheld. Evidence: `docs/evidence/pq20/cross_department_summary.json`. |
| Hand calculations | PASS | Raw employee, payroll and budget sources independently reproduce 441 active employees, 80 hires, 37 exits, INR 454,911,413.80 employer cost and INR 456,396,000 budget through the stated periods. Method and results: `docs/evidence/pq20/hand_checks.md` and `docs/evidence/pq20/hand_checks.json`. |
| AI gate | KNOWN LIMIT — BLOCK | DQ-C11 NOT_EVALUATED; no accepted current attrition-risk or anomaly rows. The six published headcount forecast ranges (source-supplied) have no paired actuals; accuracy is not established. M27 and M28 have no valid output. No retention or hiring recommendation is made from AI outputs. |

## Key numbers verified in this session

| Measure | Value | Source |
|---|---|---|
| Closing headcount, 2026-09-30 | 441 | `dim_employee.csv` effective-dated records |
| Opening headcount, 2026-01-01 | 398 | Derived: closing − hires + exits |
| Hires, January–September 2026 | 80 | `dim_employee.csv` |
| Exits, January–September 2026 | 37 | `dim_employee.csv` (Oct 2025–Sep 2026 PQ-07 view: 57 — different window) |
| Employer cost, January–September 2026 | INR 454,911,413.80 | `fact_payroll.csv` via independent reconciliation |
| Budget, January–September 2026 | INR 456,396,000.00 | Source budget records |
| Variance (actual − budget) | −INR 1,484,586.20 (−0.33%) | Computed from above |
| Open receivables, 2026-09-30 | INR 139,394,278 | Receivables reconciliation |
| Overdue receivables, 2026-09-30 | INR 27,110,866 (19.45%) | Receivables reconciliation |

## AI and forecast limits

The AI gate remains BLOCK. No forecast accuracy can be measured because no paired actuals exist for the six published headcount ranges. Company-level attrition rests on groups below the minimum size requirement. No retention or hiring recommendation is made from AI attrition risk or headcount forecasts. This position is documented on slide 8 of the board pack and in `docs/board_pack/findings.md`.

## Privacy note

The cash evidence files contain aggregate figures only. Raw invoice-level verification output is not included in this board evidence folder. The `cash_independent.json` and `cash_summary.json` files contain no `client_id`, `invoice_id` or individual employee identifiers.
