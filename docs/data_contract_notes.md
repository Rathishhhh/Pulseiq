# PQ-01 Data Contract Notes

## Official Reference

Authority: `03_Data/PulseIQ_Dataset.xlsx`, worksheet `data_contracts`, checked against `03_Data/csv/data_contracts.csv` on every run.

CSV raw values are never overwritten.

The three contracts below describe implemented checks, not proposed business rules.

All listed physical columns must exist, including nullable columns.

A blank or whitespace-only value counts as null. Other string values are not silently trimmed or case-normalized.

Dates must be valid `YYYY-MM-DD`. Integers cannot be fractional. Decimals must fit their specified precision and scale without rounding.

---

## 1. Task Board - fact_task

### Processing Statistics

| Metric | Value |
|---|---:|
| Incoming records | 28,868 |
| Source columns | 16 |
| Contracted columns | 13 |
| Accepted records | 28,848 |
| Quarantined records | 20 |

Source record numbers are one-based after the CSV header.

### Data Contract

| Column | Type | Nullable | Contract and Implemented Behavior |
|---|---|---|---|
| task_id | string | No | Unique `TASK-` plus five digits. Reject every occurrence of a duplicate. |
| team_id | string | No | Must exist in `raw.dim_team.team_id`. |
| sprint_id | string | No | Must exist in `raw.dim_sprint.sprint_id`. |
| assignee_employee_id | string | No | Must exist in `raw.dim_employee.employee_id`. |
| task_type | string | No | Feature, Bug, Chore or Spike. |
| priority | string | No | P1, P2, P3 or P4. |
| story_points | int | No | One of 1, 2, 3, 5, 8, 13. |
| created_date | date | No | Must not exceed `started_date` when `started_date` is present and valid. |
| started_date | date | Yes | Blank allowed only for status To Do. |
| due_date | date | No | Must equal the referenced sprint `end_date`. |
| completed_date | date | Yes | Required for Done. When start and completion are present, completion must be on or after start. |
| status | string | No | Done, In Progress, Blocked, To Do or Cancelled. |
| reopened_count | int | No | Must be at least zero. |

### Uncontracted Source Fields

The following columns remain in raw and quarantine data but are excluded from the clean schema:

- `cycle_time_days`
- `is_overdue_at_cutoff`
- `completed_on_time`

These columns generate an unexpected-column warning.

No cycle-time recomputation or productivity metrics are implemented during PQ-01.

### Identified Validation Failures

The pipeline identified 20 invalid records:

| Validation Failure | Records |
|---|---:|
| Completion date earlier than start date | 12 |
| Done tasks missing completion date | 8 |
| **Total quarantined** | **20** |

Original source values and all applicable validation failure reasons remain available in quarantine.

---

## 2. Attrition Risk - fact_attrition_risk

### Processing Statistics

| Metric | Value |
|---|---:|
| Incoming records | 430 |
| Source columns | 13 |
| Contracted columns | 10 |
| Accepted records | 0 |
| Quarantined records | 430 |

All 430 records were quarantined because the input batch contains two different prediction dates.

### Data Contract

| Column | Type | Nullable | Contract and Implemented Behavior |
|---|---|---|---|
| prediction_id | string | No | Unique `AR-` plus four digits. |
| employee_id | string | No | Must exist in `dim_employee` and be active on `as_of_date`, according to `hire_date` and `exit_date`. |
| department_id | string | No | Must exist in `dim_department.department_id`. |
| as_of_date | date | No | Must be identical across the entire input batch. |
| risk_score_12m | decimal(4,3) | No | Must be between 0 and 1, inclusive. |
| risk_band | string | No | Low, Medium or High. |
| top_reason_1 | string | Yes | Plain-English source text. |
| top_reason_2 | string | Yes | Plain-English source text. |
| top_reason_3 | string | Yes | Plain-English source text. |
| model_version | string | No | Text. |

### Additional Validation Rules

The fields `top_reason_1`, `top_reason_2`, and `top_reason_3` are expanded explicitly rather than interpreted as one literal column.

"Plain English" has no published language classifier and is retained as text.

The risk-band description discusses ranking but does not provide a tie-breaking, rounding, or batch policy.

Therefore, the contract's published allowed labels are enforced without introducing additional quantile thresholds.

Department membership is validated. No undocumented department-assignment equality rule is introduced.

### Employee Activity Validation

An employee is considered active on `as_of_date` when:

```text
hire_date <= as_of_date
```

And either:

```text
exit_date is blank
```

Or:

```text
exit_date >= as_of_date
```

The employee's exit date is inclusive.

Historical dimension records are reduced to employee/date lookup sets for this contract check.

This does not build the PQ-02 warehouse.

The `is_current` field alone does not determine whether an employee was active on a historical prediction date.

### Identified Validation Failure

The dataset contains two prediction dates:

| Prediction Date | Records |
|---|---:|
| 2026-09-30 | 425 |
| 2026-03-31 | 5 |
| **Total** | **430** |

The official contract requires one prediction date for the entire batch.

No official batch parameter identifies which date should be treated as authoritative.

Therefore, all 430 records are quarantined with an explicit batch-consistency failure reason.

Automatically selecting the majority date would introduce an unsupported business rule.

### Uncontracted Source Fields

The following fields remain in raw and quarantine data:

- `as_of_date_key`
- `model_note`
- `employee_key`

They are excluded from the clean schema and generate unexpected-column warnings.

Original source values remain unchanged.

---

## 3. Forecast - fact_forecast

### Processing Statistics

| Metric | Value |
|---|---:|
| Incoming records | 72 |
| Source columns | 11 |
| Contracted columns | 9 |
| Accepted records | 72 |
| Quarantined records | 0 |

All 72 forecast records passed the implemented contract validations.

### Data Contract

| Column | Type | Nullable | Contract and Implemented Behavior |
|---|---|---|---|
| forecast_id | string | No | Unique `FC-` plus four digits. |
| metric | string | No | `headcount_end` or `attrition_rate_monthly_pct`. |
| department_id | string | No | Must exist in `dim_department.department_id` or equal `ALL`. |
| forecast_month | date | No | Must be the first day of the month. |
| forecast_value | decimal | No | Must be at least zero. |
| lower_80 | decimal | No | Must not exceed `forecast_value`. |
| upper_80 | decimal | No | Must not be below `forecast_value`. |
| method | string | No | Text. |
| trained_through | string | No | Valid `YYYY-MM`, with month from 01 through 12. |

### Decimal Validation

The official contract does not specify a precision or scale for bare decimal fields.

Values are parsed using Python `Decimal`.

They are stored in a lossless, per-column DuckDB `DECIMAL` representation, up to precision 38.

The required scale is determined from the accepted input values.

The implementation does not introduce unsupported rules such as:

- Arbitrary nonnegative lower-bound restrictions.
- Unspecified metric caps.
- Additional future-date requirements.
- Forecast accuracy requirements.

These checks are outside the documented PQ-01 contract.

### Uncontracted Source Fields

The following columns remain in raw data and generate warnings:

- `model_version`
- `forecast_month_key`

They are excluded from the clean schema.

---

## 4. Cross-Feed Validation Policies

The fourth contracted feed, `fact_anomaly`, is validated using the same ETL validation engine.

Reference and reason-code checks were implemented and verified on 20 October 2026 using the supplied facts and the assessment-approved working code list.

### 4.1 Anomaly Reference Validation

The anomaly contract references:

- `attendance_monthly_features`
- `payroll_monthly_features`

These feature datasets are not supplied. Independent inspection of `fact_anomaly`, `fact_attendance_monthly`, `fact_payroll`, and `data_contracts` in the official workbook and CSV exports verified the following relationships. All four inspected sheets agree with their exports.

| Source label | Supplied reference | Lookup transformation | Matched | Employee matched | Calendar month matched |
|---|---|---|---:|---:|---:|
| attendance_monthly_features | fact_attendance_monthly.attendance_fact_id | `AF-xxxxx` to `FA-xxxxx`, preserving the suffix | 221/221 | 221/221 | 221/221 |
| payroll_monthly_features | fact_payroll.payroll_item_id | `PI-` identifier unchanged | 184/184 | 184/184 | 184/184 |

All 7,343 attendance identifiers and 7,344 payroll identifiers are unique and nonblank. All 405 anomaly result IDs and source/record-ID pairs are unique. The anomaly `period_key` values also match the referenced `date_key` values for all 405 supplied records; these uncontracted keys remain raw source fields.

The implemented rules are:

- Select the reference table using the exact `source_dataset` value. Unknown source labels have no fallback mapping.
- Require the documented input prefix. Attendance accepts `AF-` for lookup as `FA-`; payroll matches `PI-` directly. No `PF-` mapping is assumed.
- Require exactly one referenced identifier. Missing references fail. All anomalies referencing a duplicated ID fail, including identical duplicates; employee and period fields never disambiguate an ID.
- Require the anomaly `employee_id` to equal the referenced employee ID, in addition to the existing dimension-membership check. A blank referenced employee ID fails.
- Require a valid anomaly `period` at month start or month end. Its year and month must equal the referenced `period_end_date` year and month. Month-start and month-end representations of the same month are compatible. Missing or invalid referenced dates fail.
- Preserve the original `record_id` in raw, clean, quarantine, and original-value audit JSON. Mapping applies only to the lookup key.
- Accumulate clear row rejection reasons. If a reference table or its required identifier, employee, or period column is unavailable, fail the run and retain the previous published snapshot.

These are verified links to the supplied facts. They do not certify the contents of the unavailable model feature datasets or add full business validation for the reference feeds.

### 4.2 Project-Approved Reason-Code List

The contract says "one of the published codes", but a separate official list is not supplied. The assessment approved the 11 codes observed in the supplied `fact_anomaly` dataset as the working allowed-value list. The following exact values and counts were independently verified in the workbook and CSV export:

| Allowed reason code | Supplied records |
|---|---:|
| FREQUENT_LATE | 3 |
| GROSS_ABOVE_NORM | 13 |
| GROSS_BELOW_EXPECTED | 4 |
| LONG_UNPAID_ABSENCE | 43 |
| NEGATIVE_NET_PAY | 8 |
| NO_ATTENDANCE | 50 |
| OVERTIME_ABOVE_CAP | 8 |
| PATTERN_SHIFT | 125 |
| PF_NOT_DEDUCTED | 1 |
| STATISTICAL_OUTLIER | 145 |
| ZERO_PAY | 5 |
| **Total** | **405** |

This is a project-specific approved validation assumption dated 20 October 2026, not an official amendment or a published company-wide list.

The code stores the list explicitly in `APPROVED_ANOMALY_REASON_CODES`; it is not derived from incoming data at runtime. Unknown values fail the membership rule. Blank values fail nullability. Case and surrounding whitespace are not normalized.

The anomaly feed now reports:

`VALIDATED`

All 405 supplied records passed the implemented checks, with zero anomaly quarantines. The audit warnings retain the verified mapping, approved code-list assumption, existing model-label exceptions, and unexpected `period_key` column. This status applies to these implemented rules and documented assumptions.

### 4.3 Model Version Exceptions

The anomaly dataset contains the following supplied model labels:

- `iforest-attendance-0.1`
- `iforest-payroll-0.1`

These two exact labels are handled as documented project-specific exceptions to the semantic-version format requirement, following the decision recorded on 19 October 2026.

Other model-version values must follow standard semantic-version formatting.

These exceptions should not be interpreted as an official amendment to the company data contract.

### 4.4 Timestamp Validation

Naive `scored_at` values are interpreted as UTC according to the implemented contract interpretation.

Explicit non-UTC offsets fail validation.

Validated timestamps are stored using DuckDB `TIMESTAMPTZ`.

---

## 5. General ETL Validation Policies

### 5.1 Row-Count Reconciliation

For every processed feed:

```text
Rows In = Rows Passed + Rows Quarantined
```

Counts are obtained from persisted raw, clean, and quarantine tables.

Uncontracted feeds are counted as successful raw ingestion, not full data-contract certification.

### 5.2 Schema-Level Failures

Schema-level failures are distinguished from individual row-level validation failures.

Missing contracted columns result in an explicit schema failure.

A file containing only headers reconciles at zero rows.

However, missing required columns still cause validation failure even when no records exist.

### 5.3 Multiple Validation Failures

When a record violates multiple validation rules, the applicable failure reasons are accumulated.

Original record values are preserved for investigation.

### 5.4 Quarantine Traceability

Quarantined records retain:

- Original source values.
- Source table.
- Source row reference.
- Pipeline run identifier.
- UTC processing timestamp.
- Validation failure reasons.

This makes rejected records traceable to their original source.

### 5.5 Pipeline Repeatability

Current raw, clean, and quarantine tables are replaced during repeated ETL executions.

Historical audit run and count records are appended separately.

The pipeline therefore maintains current-state consistency while preserving execution history.

---

## 6. PQ-01 Verification Results

### Overall Processing Statistics

| Metric | Records |
|---|---:|
| Total source records | 62,770 |
| Accepted records | 62,320 |
| Quarantined records | 450 |
| Unaccounted records | 0 |

### Quarantine Breakdown

| Source | Rejected Records | Reason |
|---|---:|---|
| fact_attrition_risk | 430 | Mixed prediction dates in the batch |
| fact_task | 12 | Completion earlier than start |
| fact_task | 8 | Done tasks missing completion date |
| **Total** | **450** | |

### Repeatability Verification

Two full ETL executions were completed against the supplied dataset.

Current-state content fingerprints were compared between the executions.

The verification results are stored in:

`data/logs/pq01_verification.json`

The current-state raw, clean, and quarantine outputs remained consistent across both executions.

Verification on 20 October 2026 matched content fingerprints across all 62 current tables, excluding run IDs and processing timestamps. Source workbook and CSV fingerprints remained unchanged, and every feed reconciled with zero discrepancy. The complete pytest suite passed all 126 tests, including reference failures, employee and period mismatches, duplicated references, reason-code membership, and persisted quarantine behavior.

### Final Processing Status

`SUCCESS_WITH_WARNINGS`

The ETL pipeline satisfies the implemented PQ-01 ingestion, validation, quarantine, reconciliation, and repeatability requirements.

Anomaly references now pass against the verified supplied facts, and reason-code membership passes under the approved working-list assumption. Remaining warnings cover that assumption, existing model-label exceptions, unexpected columns, and raw-only ingestion for the 25 uncontracted feeds. The 52 existing workbook/CSV value differences remain recorded in the verification evidence.

---

## 7. Conclusion

PQ-01 implements the official data contracts for the contracted source feeds while preserving original input values and documenting validation decisions.

The pipeline provides:

- Contract-based validation.
- Invalid-record quarantine.
- Rejection reason tracking.
- Row-count reconciliation.
- Schema-level failure reporting.
- Source traceability.
- Repeatable ETL execution.
- Historical audit records.

The three documented contracts cover `fact_task`, `fact_attrition_risk`, and `fact_forecast`.

Anomaly reference validation and explicit reason-code membership are implemented under the verified mappings and project-specific approval documented above.

The pipeline remains operational, with the feature-dataset scope limit and approved assumptions explicitly recorded.
