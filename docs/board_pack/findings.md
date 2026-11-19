# Board findings through 2026-09-30

## Workforce

Headcount closed September at 441, up from 398 at the January opening. The source records 80 hires and 37 exits during January–September 2026. The counts use effective-dated employee records. I recommend reviewing capacity against approved plans and role demand at the next workforce close.

## Employer cost

January–September employer cost was INR 454,911,413.80 against an unchanged budget of INR 456,396,000.00. The INR 1,484,586.20 underspend is 0.33% of budget. The independent payroll and budget checks reconciled with no mismatches. Review monthly variance with budget owners before changing the next forecast.

## Receivables

Open receivables were INR 139,394,278 at the cutoff; INR 27,110,866 (19.45%) was overdue. The ageing check reconciled to the open balance. I recommend prioritizing collection review by age and amount through the authorized workflow. These totals do not identify clients or invoices.

## Team delivery sample

In the Platform Core task sample, 302 of 327 completed tasks were on time (92.35%); the comparable all-team result for the selected sprints was 92.40%. The sample also recorded 35 overdue tasks. This feed is a sample, not a real-time operating measure. Confirm its freshness with the team and review blockers before changing commitments.

## Data quality and AI use

The current signed generation records 13 PASS, 0 FAIL, 0 ERROR and 1 NOT_EVALUATED quality checks. DQ-C11 remains NOT_EVALUATED because current accepted attrition-risk and anomaly inputs are absent; the company AI gate remains BLOCK. The six published headcount forecast ranges are source-supplied scenarios with no paired actuals, so their accuracy is not established. No retention or hiring recommendation is made from AI attrition risk or headcount forecasts: forecast accuracy cannot be measured until actuals exist, DQ-C11 keeps the AI gate at BLOCK, and company-level attrition rests on groups below the minimum size required by the data privacy rules. No hiring, retention or named-person decision should rely on these outputs.

## Scope note

The September close shows 37 exits in January–September 2026. The PQ-07 attrition view covers October 2025–September 2026 and reports 57 exits. The periods differ, so these counts should not be compared as if they shared a scope.

## Sources

- Workforce: `03_Data/csv/dim_employee.csv`, effective-dated records through 2026-09-30; independent totals in `../evidence/pq20/hand_checks.json`.
- Employer cost and budget: `../evidence/pq20/payroll/independent.json` and `../evidence/pq20/budget/independent.json`.
- Receivables and ageing: `../evidence/pq20/cash_summary.json`.
- Team sample: `../evidence/pq20/pq08_team_independent.json`.
- Quality: `../evidence/pq20/data_quality_checks.json`.
- Cross-department release: `../evidence/pq20/cross_department_summary.json`; the January–September payroll total matches PQ-09. Restricted and unavailable cells remain withheld.
