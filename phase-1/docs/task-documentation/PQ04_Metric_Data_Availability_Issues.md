# PQ-04 metric data availability and unresolved inputs

Audit date: **24 October 2026**. Scope: the supplied training-company data in the
separate cleaned reporting generation, not synthetic test values or unrestricted
production reporting. The generation and executed queries are recorded in
`data/logs/phase1_acceptance_20261024/metric_availability.json`.

## Executive summary

All **28 official SQL views execute**, but **only 26 currently return at least one
numeric company-data result**. M27 returns no accepted prediction cohorts; M28
returns 60 `MISSING_ACTUAL` rows with no numeric result. Neither is counted as
meeting the Core requirement to return usable company data.

There are 16 metrics with numeric results in every supplied result cell, five
with partial period coverage (M05, M06, M17-M19), and five with explicitly
provisional sample/historical results (M22-M26). Availability is not production
certification or permission to disclose a small group.

The investigation found and fixed an implementation problem affecting **M26**:
current-feed freshness exclusions had also removed valid historical scored
events from a metric whose definition is by source and historical month.
The original formula is unchanged. It now uses a retained historical projection
of accepted, already-scored events; current-feed exclusions, scoring timestamps
and DQ-C11 remain unchanged. No prediction was fabricated or refreshed.

M20 and M21 are **available in the cleaned snapshot**, contrary to older reports
describing the original, uncorrected data. M20 is **47.9977278306 days** and M21
totals **INR 27,110,866 overdue**, both at **30 September 2026**. Earlier audit
reports remain historical evidence and have not been rewritten.

The current remediated quality gate remains **BLOCK: 12 PASS / 1 FAIL /
1 NOT_EVALUATED**. June's financial conflict and the absence of a fresh eligible
AI feed are not hidden by successful metric calculations.

## Authority and method

The acceptance authority is the supplied PQ-01-PQ-05 playbook, the workbook README
and join map, [metric_dictionary.csv](../../../03_Data/csv/metric_dictionary.csv),
[data_contracts.csv](../../../03_Data/csv/data_contracts.csv),
[dq_checks_catalog.csv](../../../03_Data/csv/dq_checks_catalog.csv), and the existing
official `sql/metrics/M01.sql` through `M28.sql` implementations. Dictionary text
is checked against the corresponding workbook sheet. No official definition,
grain, threshold or SQL formula was changed to obtain a value.

For every metric, the audit executes its reporting view, records its schema,
grain, source, statuses and numeric/non-numeric row counts, and compares it with
independent Python/Decimal calculations from eligible facts. It separately
examines raw, clean, quarantined, warehouse and reporting stages, relationships,
date ranges and denominator eligibility. Unavailable rows are not treated as
zeros, and a successful query with no business value is not counted as available.

## All 28 metrics: verified company-data availability

`Numeric / rows` counts privileged calculation cells, not approved disclosures.
The 28 dedicated calculation tests use controlled fixtures; their values never
become company results. All SQL views execute successfully.

| ID | Metric | Numeric / rows | Verified availability and limitation | Dictionary minimum |
| --- | --- | ---: | --- | --- |
| M01 | Headcount | 891 / 891 | Available; effective employee history | 5 employees |
| M02 | Hires | 891 / 891 | Available; event-effective department | 5 employees |
| M03 | Exits | 891 / 891 | Available; event-effective department | 5 employees |
| M04 | Monthly attrition | 891 / 891 | Available | 10 employees |
| M05 | Rolling 12-month attrition | 770 / 891 | Partial: first 11 supplied months lack complete windows | 10 employees |
| M06 | Voluntary attrition | 770 / 891 | Partial: same 12-month history requirement | 10 employees |
| M07 | Gross pay | 7,340 / 7,340 | Available for retained eligible payroll; exceptions preserved separately | 5 employees |
| M08 | Net pay | 7,340 / 7,340 | Available for retained eligible payroll | 5 employees |
| M09 | Employer payroll cost | 7,340 / 7,340 | Payroll values available; June ledger reconciliation remains unresolved | 5 employees |
| M10 | Cost per head | 198 / 198 | Available for verified attributed paid population | 5 employees |
| M11 | Overtime share | 198 / 198 | Available | 5 employees |
| M12 | Variable pay share | 198 / 198 | Available | 5 employees |
| M13 | Attendance rate | 198 / 198 | Available; official weighted components | 5 employees |
| M14 | Late arrival rate | 198 / 198 | Available; late arrivals / present days | 5 employees |
| M15 | Leave without pay days | 7,340 / 7,340 | Available from retained payroll LOP values | 5 employees |
| M16 | Revenue | 71 / 71 | Available recorded account-month cells | n/a |
| M17 | Net profit | 17 / 18 | Partial: June 2026 withheld for DQ-C01 | n/a |
| M18 | Operating margin | 17 / 18 | Partial: June 2026 withheld for DQ-C01 | n/a |
| M19 | Payroll / revenue | 17 / 18 | Partial: June 2026 withheld for DQ-C01 | n/a |
| M20 | Days sales outstanding | 1 / 1 | Available: 47.9977278306 days, supported 2026-09-30 snapshot only | n/a |
| M21 | Overdue receivables | 28 / 28 | Available: 28 clients, supported 2026-09-30 snapshot only | n/a |
| M22 | Task completion rate | 608 / 608 | Provisional: supplied sample board population | 5 tasks |
| M23 | On-time delivery rate | 608 / 608 | Provisional: supplied sample board population | 5 tasks |
| M24 | Velocity | 608 / 608 | Provisional: supplied sample board population | n/a |
| M25 | Average cycle time | 608 / 608 | Provisional: supplied sample board population | 5 tasks |
| M26 | Anomaly flag rate | 36 / 36 | Historical/provisional: supplied scored events only; current-feed freshness not certified | n/a |
| M27 | High-risk share | 0 / 0 | Unavailable: no accepted prediction batch; freshness also unsupported | 10 employees |
| M28 | Forecast error (MAPE) | 0 / 60 | Unavailable: all eligible forecast/actual pairs lack actuals | n/a |

The catalog still contains exactly 28 official IDs. The separate custom
Hiring-to-Exit Ratio is not counted as an official metric.

## M26: implementation defect fixed; coverage limits retained

**Required inputs:** `result_id`, `source_dataset`, `record_id`, `period`,
`flagged`, `model_version`, `scored_at`; accepted source-record identity and
month relationships. Formula: `COUNT(flagged = Y) / COUNT(*)`, represented as
percentage points at source x month grain.

**Observed source:** 405 raw records, 405 contract-accepted clean records, zero
quarantines, 405 warehouse records. All carry the actual scoring timestamp
`2026-10-01T02:00:00Z`. The current reporting feed excludes all 405 for age.
That exclusion is correct for freshness; applying it to every historical
source/month calculation was an unnecessary dependency.

**Correction:** `reporting_history.fact_anomaly` retains accepted events already
scored by the evaluation clock. M26 binds its unchanged official SQL to that
historical projection. The current `reporting.fact_anomaly` remains empty.
Original expiry exclusions and their audit records remain visible.

```sql
SELECT source_dataset, date_trunc('month', period)::DATE AS month,
       count(*) AS scored, count(*) FILTER (WHERE flagged='Y') AS flagged,
       min(scored_at), max(scored_at)
FROM reporting_history.fact_anomaly
GROUP BY 1,2 ORDER BY 1,2;
```

Result: **36 source/month groups, April 2025-September 2026**. Across the supplied
events, **405 / 405 are flagged**, hence each supplied group is **100%**. This is
not a claim that all company records were scored or flagged. The source does
not establish complete scoring coverage. A complete scored-event manifest,
including any unflagged events if they exist, and coverage confirmation would
be needed for a broader operational interpretation.

The audit joins retained and warehouse events by `result_id`: **405 matches,
zero changed flags or scoring timestamps**. Controlled tests include both Y/N
outcomes, duplicate scoring events, month/model separation and missing inputs;
the value is not hardcoded to 100. DQ-C11 and production authorization remain
unsatisfied independently of this historical calculation.

## M27: supplied records exist, but no eligible current batch

**Required inputs:** `prediction_id`, `employee_id`, employee-version/date
relationship (the supplied `employee_key` must agree), `department_id`,
`as_of_date`, `as_of_date_key`, `risk_band`,
`risk_score_12m`, `model_version`. The official contract requires a single
as-of date within a batch, valid active employee references and valid bands.
The ratio is High-band employees / employees in the accepted cohort. Disclosure
requires at least ten distinct employees and existing authorization controls.

```sql
SELECT as_of_date, as_of_date_key, count(*)
FROM raw.fact_attrition_risk GROUP BY 1,2 ORDER BY 1;
-- 2026-03-31 | 20260331 | 5
-- 2026-09-30 | 20260930 | 425

SELECT _pq_errors_json, count(*)
FROM quarantine.fact_attrition_risk GROUP BY 1;
-- 430: as_of_date differs within batch (all non-null dates quarantined)
```

Raw records: **430**; clean, warehouse and current reporting records: **0**;
quarantine: **430**. The source employee-key/id/department join yields **430
matches and zero broken references**. All required scalar columns exist.
The blocker is input eligibility, not an absent table, department filter or
unimplemented division. Grouping raw rows by their dates does not independently
authorize treating them as separate contract-valid batches or correcting either
date. The audit does not choose a majority date or rewrite quarantined records.

Neither source date is within seven days of the 24 October evaluation date.
Consequently, even resolving the old batch's provenance would not establish a
fresh current prediction result. Filtering departments cannot repair this.

**Classification:** a verified freshness/input-contract limitation, with the
intended historical batch/provenance unresolved. It is not accurate to say the
supplied file contains no predictions.

**Additional information needed:** a contract-valid batch with one confirmed
as-of date, original prediction IDs, model version, bands/scores, employee and
department/version references; corrected records or authoritative batch
provenance for the mixed historical export. For current reporting, supply actual
new scoring records within the freshness window. No synthetic predictions or
updated timestamps can replace these records.

M27's dedicated controlled test supplies valid accepted cohorts and independently
calculates the ratio. Other tests cover conflicting predictions, missing bands,
department/date/model separation and groups below ten. No named risk ranking or
employee-level risk output is authorized.

## M28: forecasts exist; the matching actuals do not

**Required inputs:** forecast `metric`, `department_id`, `forecast_month`,
`forecast_value`, `model_version`, `trained_through`, and matching observed
`fact_headcount_monthly.department_id`, `month_start_date`, `headcount_end`.
Use the same department/month and out-of-sample model/training vintage. Actuals
must be observed, non-missing and nonzero for percentage error.

The source contains **72 forecasts**, all contract accepted. **60** are eligible
department headcount forecasts across ten departments for **October 2026-March
2027**, trained through September 2026. Twelve company-ALL/other-metric forecasts
are excluded from this department headcount calculation for the documented grain.
Actual headcount covers **January 2020-September 2026**, 81 months and 891
department-month rows. There is no eligible month overlap.

```sql
SELECT count(*) AS eligible_forecasts,
       count(h.month_start_date) AS matching_actuals,
       count(*) FILTER (WHERE h.month_start_date IS NULL) AS missing_actuals
FROM reporting.fact_forecast f
LEFT JOIN reporting.fact_headcount_monthly h
  ON h.department_id=f.department_id AND h.month_start_date=f.forecast_month
WHERE f.metric='headcount_end' AND f.department_id<>'ALL';
-- 60 | 0 | 60
```

Each of the 60 view rows correctly reports `MISSING_ACTUAL` and NULL value.
Changing department filters cannot create a matching month. Joining by month
number alone, backdating a forecast, using the forecast as its own actual, or
substituting earlier headcount would create an invalid result.

**Classification:** verified source-data coverage limitation. These are future
forecast periods relative to the supplied actuals snapshot, not evidence that a
company failed to provide records that should already exist.

**Additional information needed:** observed month-end headcount by the same ten
departments for the forecast months requested. The first October comparison can
be evaluated when its corresponding actuals exist; later rows remain unavailable
until their own actuals arrive. Existing forecast ID, model and training-vintage
provenance must remain unchanged. Production certification of the rolling
evaluation policy is separate from the availability of an actual/forecast pair.

The dedicated fixture calculates numeric MAPE from matching observations. Other
tests cover missing/zero actuals, duplicate forecasts, bad dates, aggregation
grain and model/training separation. They prove implementation behavior without
representing fixture values as company results.

## Partial results and financial evidence

### M22-M25: sample coverage is explicit, calculations work

These four metrics require `task_id`, `team_id`, `sprint_id`, `status`, and
`dim_sprint.end_date`; M23 additionally checks completion/start/create/due dates
and its on-time flag, M24 uses Done-task `story_points`, and M25 uses calendar
days from `started_date` to `completed_date`. Their native grain is team x
sprint, not employee department history. No assignment date is inferred.

The source has **28,868 tasks**: **28,848 accepted**, **20 quarantined** with
reasons (12 completion-before-start, eight Done-without-date). Each metric
returns **608 numeric team/sprint cells**, labelled `AVAILABLE_PROVISIONAL`
and `SAMPLE_TASK_FEED`. The official M22 caveat describes a sample until the
live board is ready; the related metrics retain the same observed population.
Missing full operational coverage is not diagnosed as a SQL failure or as
proof that particular company records are absent.

The executed `SELECT * FROM reporting_metrics.m22`–`m25` audit records each
schema, formula, row count and calculation status. The generation's ETL counts,
quarantine reasons and reporting reconciliation account for all source tasks;
the independent oracles match every result. Further operational interpretation
requires the authoritative live-board export and its completeness/scope
confirmation, with the same task identifiers, team/sprint keys and applicable
dates/status/story-point fields. Company-wide completeness cannot be inferred
from the supplied sample. The existing sample calculations remain usable
within that stated limit and existing privacy/authorization rules.

### M05 and M06: valid warm-up behavior

Each has **121 `INCOMPLETE_WINDOW` cells** for January-November 2020 and **770
available cells** for December 2020-September 2026. Each calendar window needs
12 distinct months. The first supplied month cannot support a trailing 12-month
calculation. Missing earlier months are not filled with zero or with older
nonadjacent rows. The normal 2026 dashboard scope is unaffected.

To support the earliest January 2020 window, the required department-month
`headcount_end`, `exits` and `voluntary_exits` history would include February-
December 2019. Otherwise retain the warm-up statuses. Dedicated numeric tests
use a complete controlled 12-month history; gap/null-window tests fail closed.

### M09 and M17-M19: DQ-C01 remains unresolved

June 2026 employer cost from retained payroll is **INR 54,664,233.35**, versus
salary-related ledger expense **INR 54,682,683.35**, a **negative payroll-minus-
ledger difference of INR 18,450**. Payroll component arithmetic is internally
consistent and the payroll journal is balanced, but neither fact establishes
which conflicting financial amount is authoritative.

M09's payroll inputs remain numeric and explicitly unreconciled. M17, M18 and
M19 withhold June with `UNRESOLVED_PAYROLL_LEDGER`; their other 17 months have
numeric results. Valid totals cannot silently skip the withheld month.

**Classification:** unresolved financial conflict requiring further evidence.
Needed: the approved June payroll-to-journal mapping and correcting-posting or
settlement evidence for run `PR-2026-06` / journal `JE-002094`, including supported
account/department amounts. No balancing entry, liability adjustment or inferred
financial precedence has been manufactured. DQ-C01 remains FAIL.

Two exact duplicate payroll copies and two missing-employee-reference records
remain separately recorded as exclusions; originals are preserved. The 7,340
retained employee/month outputs must not be described as including unattributed
exceptions. Authoritative employee identity/version evidence is needed before
those exceptions can enter attributed employee/department totals.

### M20 and M21: supported snapshot, not arbitrary historical dates

At 30 September 2026, M20 uses **738 eligible invoices**, **51 carried-in
invoices**, closing receivables **INR 139,394,278**, and **111** evidenced
GST-inclusive credit-sales invoices totaling **INR 261,376,644** in
`(2026-07-02, 2026-09-30]`. Independent division gives
`139394278 / 261376644 * 90 = 47.9977278306 days`.

M21 has 28 valid client cells, totaling **INR 27,110,866** under the strict
`due_date < report_date` rule. The earlier invoice arithmetic problem was already
repaired in the cleaned layer from independent payment transactions; originals
and that earlier correction evidence remain unchanged. Credit-sale eligibility
is established by invoice/AR/revenue/GST journal evidence, not inferred solely
from payment status. Payment joins are preaggregated to prevent fan-out.

Other report dates correctly remain unsupported: an end-September balance
snapshot is not a historical balance series. To support another date, supply a
corresponding dated receivables snapshot or complete opening-balance, invoice,
payment-allocation and status-history evidence sufficient to reconstruct it.
Changing a report-date filter is not a substitute. These limitations do not
negate the valid September results.

## Privacy, authorization and tests ruling out implementation errors

Minimum group sizes remain those in the dictionary. Employee-grain payroll
candidate rows are privileged calculations, not manager-facing releases.
Suppressed groups, complementary differences, model-specific risk cohorts and
withheld totals are not classified as missing source records. The existing
full-quality/certification gate remains BLOCK, and the local workforce preview
remains authenticated and restricted to approved aggregate surfaces.

DQ-C14 is PASS with **81 detected candidate records** preserved and **806 small
cohorts successfully suppressed** at the guarded workforce boundary; there are
zero exposed violations. Detection is retained separately from disclosure.
These withheld values are correctly enforced privacy restrictions, not evidence
of absent company records. Minimum thresholds and authorization are unchanged.

The audit uses these independent and regression checks:

- `tests/test_metric_calculations_individual.py`: one numeric calculation test
  per M01-M28, with independent Python/Decimal source-based oracles.
- Existing B1-B4 metric suites: grains, dates, rolling gaps, missing/zero
  denominators, financial dependencies, join fan-out, model/vintage separation.
- `tests/test_reporting_remediation.py`: historical M26 recovery with unchanged
  score timestamps; current feeds remain excluded and C11 NOT_EVALUATED.
- Warehouse tests: source identities, SCD attribution, dates, keys and joins;
  cleaned reporting relationships have no unexplained orphans.
- B5/workforce tests: authorization, minimum contributors, complementary and
  retained-history suppression, tampering and freshness enforcement.
- Original DQ checks still detect all eleven planted issues. Their source facts
  and historical reports remain preserved; no answer-key values enter metrics.

The complete current run, counts, exit codes and preservation checks are recorded
in the evidence below. Five previous human calculator checks remain unchanged
and explicitly synthetic; this audit creates no new human sign-off.

Final automated result: **892 passed, zero failures/errors/skips**, exit **0**,
in **1,663.73 seconds**. The focused 57-test run and three-test fiscal
compatibility recheck also passed; they overlap the full suite. All **38,378**
result-cell comparisons across the 28 official metrics match independent
calculations. This validates implementation behavior, including unavailable
statuses, without certifying missing company results.

## Reproducible evidence

From the project root, using the supplied files and existing environment:

```powershell
.\.venv\Scripts\python.exe -m src.reporting_remediation
.\.venv\Scripts\python.exe -m src.verify_metric_availability --output data/logs/metric_availability_review
.\.venv\Scripts\python.exe -m pytest -q tests/test_metric_calculations_individual.py
.\.venv\Scripts\python.exe -m pytest -q
```

The first command creates a new private reporting generation and preserves older
ones. The verification command reads it without repairing data or granting
release approval. `metric_availability.json` contains the full executed SQL and
results, stage counts, all 28 schemas/status counts and independent comparisons.
`contract_coverage.csv` covers **29 feeds, 341 source columns and 44 expanded
contract columns**. Uncontracted nullability/allowed values are explicitly
`NOT_SPECIFIED`; dictionary null rates are not invented business contracts.
If additional nullability or allowed-value guarantees are required for those
columns, the missing input is an approved expanded contract specifying each
rule and its feed/column scope. The supplied dictionary's descriptive null
rates cannot authorize such rules. This governance coverage limit is separate
from the specific unavailable metric records established above.

Current audit evidence directory: `data/logs/phase1_acceptance_20261024/`:

- `metric_availability.json`, `contract_coverage.csv` and `availability.exit`.
- `focused_final_current.xml` and its log/exit file; `full_regression_completed.xml`
  and its log/exit file contain final execution results, not progress counts.
- `legacy_fiscal_verified.xml`: three passing checks for the optional fiscal
  extension, preserved-warehouse compatibility and detection of view removal.
- `planted_verification.json`, `manual_company_checks.json` and critical-gate
  logs; the gate's exit **1** is the expected result for a genuine critical FAIL.
- `incremental_evidence.json`, current browser assertions/screenshots and
  `preservation.json` provide integration and preservation evidence.

The complete requirement-by-requirement acceptance matrix is appended to the
existing [PQ-05 guide](pq05_workforce_dashboard.md). **Full Phase 1 acceptance
cannot be claimed while M27/M28 lack valid company results and the documented
financial/authorization limitations remain unresolved.**
