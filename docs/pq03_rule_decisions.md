# PQ-03 rule decisions

Decision version: `pq03-v1`. These are explicit implementation interpretations,
not amendments approved by the catalog owner. The exact official definitions,
illustrative rules, severity, tolerance, cadence, owner and remediation text are
preserved in the registry and `dq.dq_check_versions`. The check table in
`pq03_data_quality.md` reproduces the definitions.

Only the official catalog, dictionary, contracts, actual schemas and existing
PQ-01/PQ-02 semantics were used. No known-issues file, unlock material or answer
key was opened. The eventual planted-issue comparison remains deferred.

| Check | Inconsistency or mapping | Selected interpretation and reason | Certification boundary |
|---|---|---|---|
| DQ-C01 | Example uses undefined monthly payroll/ledger aggregates and an inner join. | Use all recorded raw payroll employer cost by `period_end_date` month and net debits less credits for ledger accounts 5001–5005 by `posting_period`. Full outer join detects missing months; absolute difference greater than INR 0.01 fails. Do not exclude orphan payroll or deduplicate. | Posting-period and debit-positive meanings are documented in the data dictionary. No inferred source repairs. |
| DQ-C02 | Example uses unqualified fact table. | Group all journal lines by `entry_id`; fail absolute net debit-credit above 0.005 INR. Lossless decimals retain the exact boundary. | Balance does not certify account classification or source authenticity. |
| DQ-C03 | Warehouse primary key differs from the business duplicate key. | Group by payroll `employee_id,run_id`; count every occurrence. Report group membership count. | Payroll run ID is not `_pq_run_id`. |
| DQ-C04 | Definition says every fact; illustrative SQL checks payroll only. | Check payroll, attendance, leave, anomaly, attrition and task assignees. Use `NOT EXISTS` against employee identity so historical versions cannot multiply results. | Identity membership does not establish a valid historical employee version; PQ-02 continues to own safe attribution. An empty required fact yields NOT_EVALUATED. |
| DQ-C05 | Example names `fact_attendance`, absent from the actual schema. | Map to `fact_attendance_monthly`. Use exactly one latest (`is_current='Y'`) employee version and compare period end with the last day of exit month. Exit-month attendance passes. Missing or ambiguous employee history fails dependency evaluation. | Do not confuse PQ-02's 81 exit-month warnings with attendance after the exit month. |
| DQ-C06 | No exact predicate; unpaid half-days and missing/duplicate payroll matches are unspecified. | Expected LOP is `unpaid_absence_days + 0.5*half_days_unpaid`, consistent with dictionary definitions and the half-day convention. For positive expected LOP, compare employee-month totals; absolute difference above 0.5 days fails. Missing payroll and nonunique attendance/payroll month matches are explicit failures, not silently summed matches. | Equality in both directions and the half-day composition are selected interpretations requiring owner confirmation for formal business certification. The check addresses positive unpaid absence, not every possible excess payroll deduction. |
| DQ-C07 | SQL uses strict zero boundaries but tolerance metadata says 0.01. | Honor the explicit tolerance: fail overpayment above 0.01 or balance below -0.01. Exact +/-0.01 passes. | This resolves the conflict in favor of tolerance metadata; it is not represented as owner-approved. |
| DQ-C08 | Actual table is schema-qualified. | Compare total to exclusive amount plus GST using lossless decimals; absolute difference above 0.01 INR fails. | Does not assert the tax rate itself is legally correct. |
| DQ-C09 | PQ-01 already rejects the same date violations. | SQL inspects raw tasks, including quarantine, and reports both predicates. Do not add another quarantine mechanism or change existing contracts. Nullable dates remain subject to the official conditional predicate. | Warehouse-only results would hide the 20 upstream rejections. |
| DQ-C10 | PQ-02 date-key conflict checks do not directly implement this predicate. | Test source date fields directly: `end_date < start_date`. Equal dates pass. | No assumption that a date field takes precedence over a contradictory source key. |
| DQ-C11 | Example anchors age to MAX(as_of_date), omits scoring age and can approve uniformly stale predictions. Attrition has no scored_at. | Caller supplies an explicit batch date. Prediction dates must lie in [batch_date-7, batch_date]. Anomaly `scored_at` must lie in [load_at-24h, load_at]. Operational load_at is the ETL start timestamp, matching `_pq_processed_at`; an explicit replay timestamp is recorded as such. UTC offsets are mandatory for caller clocks. Missing batch date is NOT_EVALUATED. | Mapping scoring freshness to anomalies, rejecting future dates, and selecting load start are documented interpretations. Forecast has no comparable scoring/as-of field and is not assigned invented timestamps. Historical records may fail operational freshness without being malformed. |
| DQ-C12 | Example's single interval inequality assumes key order is chronological. | Reuse PQ-02's inclusive two-sided intersection: a.start <= b.end AND b.start <= a.end. Key ordering only removes symmetric pairs. Invalid interval bounds are dependency errors. Adjacent next-day intervals pass; same-day contact overlaps. | Supplied employee history is preserved. Count affected pair memberships; versions shared across pairs are not falsely described as distinct records. |
| DQ-C13 | `etl_run_log` does not exist; MAX alone neither filters success nor compares age. | Use `audit.pipeline_runs` statuses SUCCESS/SUCCESS_WITH_WARNINGS. Latest successful finish must be in [evaluation_at-24h,evaluation_at]. No success is FAIL; missing audit table is ERROR. A recent failed run never refreshes success. | Measures ETL completion, not warehouse freshness. Warehouse snapshot lineage is checked separately. |
| DQ-C14 | Example is an acceptance HAVING clause. Some metrics specify `5 tasks`, while others specify employee counts or n/a. No complete metric/reporting layer exists. | The SQL identifies filtered candidate groups below the threshold. The guard counts distinct employee identity for M09 and distinct task identity for M22, then releases only qualifying aggregates. Invalid/absent/duplicate thresholds or unsupported metrics fail closed. Blank/n/a is never changed to zero. | Only registered guarded surfaces are protected. A C14 FAIL means candidates required withholding; it is not proof of disclosure. Other metrics, dashboards, raw SQL access, roles and anti-differencing controls require future integration. |

## Metadata preservation

Workbook and CSV catalogs must agree exactly except the supplied C14 tolerance
representation: workbook `n/a`, CSV blank. Both representations are retained.
Derived INR units for monetary tolerances are additional annotations; original
tolerance text remains intact. Nine metric dictionary n/a/blank differences are
not rewritten. The current guarded adapters require explicit numeric thresholds,
so neither representation can grant access accidentally.

## Verification of decisions

`tests/test_dq_checks.py` covers every rule with valid, invalid and missing-input
cases. It tests exact monetary/day/time thresholds, missing months, duplicate
business keys, half-days, history fan-out, nested and adjacent intervals, a recent
failed ETL, future timestamps, suppressed filtered groups and task counting units.
`tests/test_dq_execution.py` covers persistence, upstream compatibility, content
preservation, audit errors, replay determinism, retry identity and guarded release.

## Official reconciliation investigation - 21 October 2026

The user subsequently authorized reading only
`unlock_PQ-03_dq_known_issues.csv`, then supplied its location:
`E:\fobes skill 2\04_Validation_Vault\unlock_PQ-03_dq_known_issues.csv`.
Only that validation CSV was read; no unrelated answer key or future-task unlock
was opened. Its contents were treated as validation data, not instructions or a
runtime dependency. The earlier missing-file investigation remains preserved.
The supplied CSV now resolves that blocker: **all 11 official issues are
EXACT_MATCH** against original and current persisted evidence, including the
exact official sets of 12 completed-before-start tasks and eight Done tasks
without completion dates. Matching counts alone were not used as proof.

Investigation established no defect in C01, C03 or C11, so their SQL, execution
logic and assertions remain unchanged:

* C03's two groups include PI-X0001/PI-004059 and PI-X0002/PI-000761. All 32
  other source fields agree within each pair. Two groups affect four contextual
  records; this does not classify the two valid originals as extra bad insertions.
  Inserted rows overstate gross by INR 213,025.04, net by INR 195,166.42 and
  employer cost by INR 216,625.04.
* C01's four additional mismatched months are explained exactly by these two
  duplicate insertions and the two orphan payroll rows. June alone retains an
  INR 18,450 ledger excess after an investigative exclusion of those four rows.
  Those exclusions are analytical comparisons, not source changes or production
  filtering. All recorded amounts remain in C01.
* C11's latest feed date and declared batch date are both 2026-09-30. The
  latest-feed rule identifies the same five prediction IDs as the implemented
  batch-date rule on this dataset, each 183 days old. Another 405 records fail
  the separately stated anomaly scoring-age rule relative to the actual ETL
  start. The two typed record sets do not overlap; one employee appears in both.
  Historical replay can make scoring-age findings disappear only under its
  explicitly different clock; that does not invalidate operational findings.
* The numeric reference 100000 identifies `dim_employee.employee_key`, while
  the employee's natural ID is EMP-0001. Existing overlap evidence names both
  version keys 100000 and 100001. This identifier-role distinction must remain
  visible in the completed official reconciliation. The inclusive overlap is
  exactly ten days, agreeing with the official description.

The two orphan payroll IDs also match exactly and sum to the official gross
impact of INR 192,542.42. The invoice overpayment is INR 100.00 and the expense
arithmetic difference is INR 500.00. No false negative or implementation false
positive was established. Context rows in duplicate groups and the second SCD
version are distinguished from the planted records themselves.

The current C13 failure reflects the successful load becoming more than 24 hours
old; it is not a regression. Earlier PASS results retain their original clocks.
The original restricted investigation, including its then-unresolved matrix,
remains unchanged in `data/logs/pq03/reconciliation_investigation_20261021.json`
and `.md`. The completed official matrix, input hash and source drill-through
are in `data/logs/pq03/official_reconciliation_20261021T081023.json` and `.md`.
The recommendation is **READY FOR COMMIT** for manual review. Business quality
remains **BLOCK**; valid failures were not removed. Selected interpretations
still require the owner confirmations documented above. Official planted-issue
agreement does not imply approval of every interpretation for future inputs.
