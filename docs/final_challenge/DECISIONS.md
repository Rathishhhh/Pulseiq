# Task 20 Final Challenge: company budget variance

## Decision

The API publishes a company-level budget variance as M29 at `/metrics/budget-variance`. The chosen period is January through September 2026, matching the approved reporting cutoff and the reconciled payroll and budget coverage. The response value is actual employer cost minus budget. Negative values mean underspend; positive values mean overspend. Variance percentage is variance divided by budget, multiplied by 100.

The API returns the variance as `value` and includes `actual`, `budget`, and `variance_pct` in the same response. The response period is September 2026 and the definition identifies the January-September rollup.

## Why the total is suitable for publication

The calculation sums the company-month outputs already returned by the authorized `CompanyBudgetService`. That service obtains actual cost through the governed M09 payroll service, reads the validated budget warehouse table, and checks that its company total matches the authorized payroll total. The new rollup publishes one company total. No department, team, employee, or pay-row values are added to the API payload. Summing the company total across all contributing groups does not release a smaller group that could breach the minimum-group-size rule.

## Source results

The raw payroll CSV is independently reconciled using the existing PQ-09 duplicate and employee-reference rules. The raw budget CSV is summed by department and month for the same nine months. The result is:

| Measure | January-September 2026 |
| --- | ---: |
| Actual employer cost | INR 454,911,413.80 |
| Budget | INR 456,396,000.00 |
| Variance | INR -1,484,586.20 |
| Variance percentage | -0.3253% unrounded to four decimal places; -0.33% rounded to two |

## Scope

The change does not add department or team API endpoints, change M09 or PQ-10 calculation rules, change DQ-C11, certify the reporting generation, or revise the board deck. Signed reporting and integrity files remain unchanged. The aggregate uses the source budget as supplied; it does not change the baseline or assign a cause to the variance.

## Verification

The independent raw CSV calculation applies the existing PQ-09 duplicate, employee-key and historical-date checks and the raw budget table's January-September period. It returned INR 454,911,413.80 actual and INR 456,396,000.00 budget. The focused tests are intended to recompute these values, check the API fields and company-only payload, check the raw-column, table, service, and lineage links, and compare the existing five API values with their pre-change published values. Their requested command is:

```powershell
python -m pytest tests/test_final_challenge_budget_variance.py tests/test_pq19_api.py tests/test_pq19_app.py tests/test_pq20_board_pack.py tests/test_public_deploy.py tests/test_public_data.py
```

The public snapshot must be rebuilt only with `python -m src.public_data --output public_data/public_workforce.json`. Its existing rows must be compared before and after the rebuild. A stale reporting verification blocks publication; no timestamp or quality check should be bypassed. The focused tests and snapshot rebuild have not yet been verified for this change.
