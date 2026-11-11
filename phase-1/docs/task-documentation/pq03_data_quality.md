# PQ-03 Data Quality Gatekeeper

PQ-03 executes the 14 official catalog checks as SQL and persists their outcomes
without changing PQ-01/PQ-02 business data or acceptance behavior. Existing
`python -m src.etl` and `python -m src.warehouse` interfaces are unchanged.

## Architecture

### Source checks and remediated reporting

Original-source checks deliberately include rejected records, so planted defects
remain detectable after downstream remediation. The historical **1 PASS / 13
FAIL, BLOCK** snapshot and its evidence are unchanged. A fresh ingestion of the
same sources yields **2 PASS / 12 FAIL** because ingestion freshness genuinely
passes; no prediction timestamp or historical result is rewritten.

The separate remediated layer currently evaluates to **11 PASS / 2 FAIL / 1
NOT_EVALUATED**, with the global gate still BLOCK. C01 retains the unresolved
June payroll/ledger discrepancy. C14 retains small-group candidate findings;
the release interface protects those candidates, so this is not a disclosure
incident. C11 remains NOT_EVALUATED without accepted current AI inputs.
C04 now correctly runs its unchanged orphan SQL across accepted facts: a present
but empty accepted AI table does not prevent evaluation of the populated facts.
All relationships and primary keys are independently verified as well.

Quality applies to the calculation's actual dependencies. The authenticated
internal workforce product can use its independently validated reporting scope;
it does not claim a full-gate approval or production certification. See
[company-data remediation](../../../docs/company_data_remediation.md) for the eleven treatments,
counts, downstream availability and current verification evidence.

```text
Official CSVs and workbook contract metadata
  -> existing PQ-01 raw/clean/quarantine/audit load
  -> existing PQ-02 warehouse build and engineering validation
  -> source SQL checks (including upstream rejected records)
     + successful-ETL freshness
     + guarded reporting candidate audit
  -> dq history committed
  -> general JSON/Markdown summaries
  -> explicit downstream gate decision
```

The coordinated entry point is `src.pipeline`. PQ-03 source checks use raw
records through temporary typed adapters that reuse PQ-01 parsing and decimal
typing. This avoids hiding problems behind upstream quarantine. Null required
inputs and unparseable values are dependency errors, not silent casts to NULL.
Source/warehouse consistency reuses PQ-02 accepted-identity and original-field validation, checks
all 29 source audit counts/run markers, and compares the current warehouse to
its parent's stored cryptographic snapshot. A stale/modified warehouse cannot
be labeled the current reporting surface.

The runner uses one DuckDB connection and a snapshot transaction for evaluation
and persistence, serially. Use one external writer/scheduler at a time. DuckDB
process lock errors must be resolved by stopping or rescheduling the other
writer; this implementation does not install a scheduler or background service.

## Official checks

| Check | Official definition | Severity | Tolerance | Frequency | Owner |
|---|---|---|---|---|---|
| [DQ-C01 - Payroll equals ledger](../../../sql/dq/DQ-C01.sql) | Monthly payroll employer cost must equal ledger salary-related expense (5001-5005). | Critical | 0.01 INR | Every load | Finance Analytics |
| [DQ-C02 - Ledger balanced](../../../sql/dq/DQ-C02.sql) | Total debits equal total credits per journal entry. | Critical | 0.005 | Every load | Finance Analytics |
| [DQ-C03 - Unique payroll rows](../../../sql/dq/DQ-C03.sql) | One payroll row per employee per run. | Critical | 0 | Every load | Payroll Analytics |
| [DQ-C04 - No orphan employees](../../../sql/dq/DQ-C04.sql) | Every fact employee_id exists in dim_employee. | Critical | 0 | Every load | Data Engineering |
| [DQ-C05 - No attendance after exit](../../../sql/dq/DQ-C05.sql) | Attendance month must not be after the employee exit month. | Warning | 0 | Every load | HR Analytics |
| [DQ-C06 - Unpaid leave deducted](../../../sql/dq/DQ-C06.sql) | Employees with unpaid absence days in attendance must show lop_days in payroll for the month. | Warning | 0.5 days | Every load | Payroll Analytics |
| [DQ-C07 - Invoice arithmetic](../../../sql/dq/DQ-C07.sql) | Invoice paid must not exceed total; balance must not be negative. | Warning | 0.01 | Daily | Finance Analytics |
| [DQ-C08 - Expense arithmetic](../../../sql/dq/DQ-C08.sql) | Total must equal amount plus GST. | Warning | 0.01 | Daily | Finance Analytics |
| [DQ-C09 - Task dates sensible](../../../sql/dq/DQ-C09.sql) | Completed date not before started date; Done tasks have a completed date. | Warning | 0 | Daily | Engineering Ops |
| [DQ-C10 - Leave dates sensible](../../../sql/dq/DQ-C10.sql) | Leave end date not before start date. | Warning | 0 | Daily | HR Analytics |
| [DQ-C11 - AI feeds are fresh](../../../sql/dq/DQ-C11.sql) | Prediction as-of dates within 7 days of the batch date; scored_at within 24 hours of load. | Warning | 7 days | Every load | AI/ML |
| [DQ-C12 - Dimension history does not overlap](../../../sql/dq/DQ-C12.sql) | Employee versions must not overlap in time. | Critical | 0 | Every load | Data Engineering |
| [DQ-C13 - Pipeline freshness](../../../sql/dq/DQ-C13.sql) | Latest successful load within 24 hours. | Critical | 24 hours | Hourly | Data Engineering |
| [DQ-C14 - Minimum group size](../../../sql/dq/DQ-C14.sql) | Aggregates shown to managers must cover at least the minimum group size in the metric dictionary. | Critical | n/a | On every query | Security / Analytics |

Each corresponding `sql/dq/DQ-Cxx.sql` is a single violation SELECT. Metadata is
loaded from the official workbook and checked against its CSV export. The
versioned interpretation details are in [pq03_rule_decisions.md](pq03_rule_decisions.md).
No catalog, original source, or earlier implementation was altered.

## Outcomes and gate policy

* PASS: the selected rule completed against available input and returned no violations.
* FAIL: completed and identified violations.
* ERROR: dependency, parsing or SQL execution failed; detailed exception evidence is privileged.
* NOT_EVALUATED: required data/surface is empty/unavailable, a clock is unspecified, or the rule is outside this execution mode.

Load and daily modes select all 14. Hourly selects C13; query selects C14.
All 14 IDs remain in every summary, and nonselected checks explicitly record
NOT_EVALUATED. A mode's gate applies only to its selected checks; an hourly or
query-mode ALLOW is not an approval of all business data.

The default `critical` policy blocks when a selected Critical check is anything
other than PASS. Warnings remain visible without automatically blocking. Policy
`all` requires every selected check to pass. Load/daily/query additionally require
consistent warehouse engineering. A coordinated upstream failure always prevents
quality approval. Failed gates return CLI exit code 1 after audit persistence;
source rows are neither removed nor repaired to achieve PASS.

`quality_outcome` summarizes selected rule outcomes, `execution_status` separately
records execution errors, and `engineering` describes warehouse validity. A
successful warehouse build can coexist with business-quality FAIL.

## Persistent history and reporting

* `dq.dq_runs`: execution/request identity, ETL/warehouse parents, clocks, mode,
  policy, complete general report and gate decision.
* `dq.dq_results`: per-check metadata/version reference, status, counts, quarantine
  context, timings, input fingerprint and evidence reference.
* `dq.dq_violations`: restricted row/group identities, diagnostic values or detailed
  execution errors. Access requires privileged access to the database file.
* `dq.dq_check_versions`: exact original catalog metadata, SQL text/hash and
  interpretation version. Engine/adapter code hashes are included in check versions
  and the run report.

Protected raw, clean, quarantine, warehouse and upstream audit content is hashed
in deterministic order with SHA-256, excluding only the new dq schema. Existing
source SHA-256 values are attached to each run. Repeated executions append history.
An explicit safe `request_id` retries the same execution idempotently; changed
inputs, clocks, SQL, metadata or policy cannot reuse that ID. An omitted evaluation
clock is recovered from the prior run on such retries.

General files are `data/logs/pq03/run_<id>.json` and `.md`. They contain check
metadata, counts, timings and guidance, without violation identifiers, salaries,
group keys or raw SQL exception payloads. Affected counts use source-record memberships, reporting cells or a freshness singleton; overlapping pairs can share an employee version. Quarantine counts
are dependency context and must not be summed across checks as distinct rows.
Existing PQ-01/PQ-02 evidence is preserved. Generated logs remain ignored by Git
under the existing policy; review/export the selected summaries explicitly.

## Clocks and historical training data

The batch date is mandatory for C11 and coordinated loads; it is not inferred from
MAX(as_of_date). Default evaluation time is current UTC. Default load time is the
successful parent ETL start, consistent with raw provenance timestamps. Operational
freshness therefore remains reproducible relative to its stored clocks.

For an explicitly labeled historical replay, supply `--evaluation-at` and
`--load-at` with UTC offsets. This does not alter source timestamps or certify
them as current. All checks use the same stored context. Static training scoring
timestamps may fail freshness after a later ETL, even when their format is valid.

## Privacy boundary and PQ-04 integration

`src.dq_privacy.private_metric(connection, metric_id, group_by, filters)` is the
low-level trusted component. It accepts only registered metrics/dimensions and
parameterized scalar filters. Thresholds must also match the official workbook; altered raw metadata cannot lower them. It counts subjects after filtering, suppresses
undersized groups, and never returns suppressed keys, counts, employee identities
or candidate values. Invalid metadata and unregistered metrics fail closed.

`query_private(database, metric_id, group_by, filters)` is the audited application
boundary. It persists the C14 decision first, returns no values on a blocked
decision, and uses a read snapshot/content comparison before returning approved
aggregates. If any requested group requires suppression, this wrapper withholds
the entire requested response. The low-level component can return only qualifying
groups when partial suppression is appropriate to a trusted application.

Current adapters:

| Metric | Source | Count unit | Permitted filter/group dimensions |
|---|---|---|---|
| M09 employer cost | `dw.payroll_employee_attributed` | Distinct verified employees | `_wh_attributed_department_id`, `period_end_date` |
| M22 task completion rate | `dw.fact_task`, excluding Cancelled tasks | Distinct tasks | `team_id`, `sprint_id` |

M09 is explicitly the employee-attributed subset: two unresolved payroll records
remain in the original PQ-02 all-recorded/unattributed views and are not silently
represented as attributed employees. C01 uses all recorded payroll.

These are integration examples, not the PQ-04 28-metric layer. C14 batch audits
their registered department/month and team/sprint requests through the same guard.
A failed candidate audit records required suppression, not a privacy incident.
Empty registered requests are NOT_EVALUATED, not proof of privacy coverage.

PQ-04 must register additional metrics with explicit subject units, allowed
dimensions and official formulas, route every filtered query through the guard,
and enforce authorization plus the full business-quality gate before publication.
No existing/future dashboard is claimed protected. Direct DuckDB access, arbitrary
SQL, database-file authorization, repeated-query differencing, secondary suppression
and complementary totals are outside this component; report consumers must not
receive a database connection or access to restricted dq evidence.

## PowerShell commands

Run from the repository root with the installed virtual environment.

```powershell
# Existing interfaces remain available; these alone do not auto-invoke PQ-03.
.\.venv\Scripts\python.exe -m src.etl
.\.venv\Scripts\python.exe -m src.warehouse

# Preferred coordinated load. Supply the actual declared prediction batch date.
.\.venv\Scripts\python.exe -m src.pipeline --batch-date 2026-09-30

# Evaluate the existing snapshot; does not reload source or warehouse tables.
.\.venv\Scripts\python.exe -m src.dq --batch-date 2026-09-30
.\.venv\Scripts\python.exe -m src.dq --mode daily --batch-date 2026-09-30
.\.venv\Scripts\python.exe -m src.dq --mode hourly
.\.venv\Scripts\python.exe -m src.dq --mode query

# Explicit replay scenario; choose clocks suitable for the scenario being assessed.
.\.venv\Scripts\python.exe -m src.dq --batch-date 2026-09-30 --evaluation-at 2026-10-21T00:00:00Z --load-at 2026-10-20T06:48:02Z

# Engineering verification, including deterministic runs, retries and preservation.
.\.venv\Scripts\python.exe -m src.verify_dq --batch-date 2026-09-30

# Full regression suite; preserve earlier XML evidence.
.\.venv\Scripts\python.exe -m pytest -q --junitxml=data/logs/pq03/pytest_review.xml
git diff --check
```

Quality CLI exit 1 is expected when the dataset fails the configured gate.
Verification exits 0 only when its engineering/preservation checks pass, even
when the business gate correctly blocks. Review `quality_gate` separately.

Application example (do not expose the connection or raw evidence to users):

```python
from src.dq_privacy import query_private
rows = query_private("data/pulseiq.duckdb", "M09",
                     group_by=("_wh_attributed_department_id",),
                     filters={"period_end_date": "2026-09-30"})
```

## Scheduling guidance

In Windows Task Scheduler use the repository's absolute `.venv\Scripts\python.exe`
as the program, the repository root as “Start in”, and the desired `-m src.dq ...`
arguments. Use an hourly C13 task and a daily task with the actual declared batch
date. The source delivery job should invoke `src.pipeline` instead of independently
running the old commands. Disable overlapping task instances and run under an
account with appropriate database/evidence permissions. Monitor nonzero exit
codes and source delivery failures. Dynamic batch dates must come from the source
delivery metadata, not a permanently hardcoded scheduler example.

No unattended schedule has been configured or verified in this checkout.

## Verification and remaining limits

`tests/test_dq_checks.py` tests all 14 checks with deliberate invalid rows and
boundaries in memory. `tests/test_dq_execution.py` uses temporary databases for
audit, error, lineage, orchestrator, privacy and preservation tests. The existing
169 PQ-01/PQ-02 tests remain unchanged. Final observed results are recorded below
after verification; no passing result is inferred from the previous baseline.

Verified on 21 October 2026: the final complete regression run passed **325 tests**
(169 existing PQ-01/PQ-02 plus 156 new PQ-03), with zero failures, errors or skips,
in 499.53 seconds. An earlier complete run passed 320 tests before the final
hardening cases were added. Evidence: `data/logs/pq03/pytest_run_1.xml` and
`pytest_run_2.xml`.

Independent execution verification passed all ten integrity checks, including
14 registered IDs, 28 persisted results across two runs, idempotent retry,
deterministic outcomes, source hashes, original database content, upstream
evidence and warehouse lineage. Evidence:
`data/logs/pq03/verification_4d22b1329c1247e4a11e75eef55cb6aa.json`.

The reference quality execution at `2026-10-21T05:37:47.627438+00:00`
reported **2 PASS, 12 FAIL, 0 ERROR, 0 NOT_EVALUATED**, with gate **BLOCK**.
Its general report is `data/logs/pq03/run_bd503c1f14d4405e9adb0f1c1246e0c2.json`
and the corresponding `.md`. C02 and C13 passed; the remaining checks reported
violations. The C11 total includes operationally stale anomaly scores in static
training data. C14's 18 candidate groups require withholding; this does not mean
18 disclosures occurred. Counts are check-specific findings, not a count of
planted issues. The known-issues comparison remains unperformed.

The original 62 PQ-01 current tables also match the prior saved PQ-01 snapshot,
and all 30 source-file hashes match prior PQ-02 evidence. Existing test modules
were not modified. These engineering results do not change the blocked business
gate or confer formal owner approval on documented interpretations.

Formal owner confirmation of selected C06/C07/C11/C14 interpretations remains
outstanding. At initial implementation sign-off, known-issues comparison was deferred by
instruction; its subsequently authorized status is recorded below. No source issue is automatically corrected. The current
implementation is a reviewable quality-control foundation, not certification of
all business data or every future reporting surface.

## Subsequent official-validation investigation - 21 October 2026

Authorization was subsequently lifted for exactly
`unlock_PQ-03_dq_known_issues.csv`. After an initial missing-file investigation,
the user supplied the location
`E:\fobes skill 2\04_Validation_Vault\unlock_PQ-03_dq_known_issues.csv`.
Only this authorized validation file was read. Its contents were treated as
validation data, not instructions or a runtime dependency. No unrelated key or
substitute answer workbook was opened.

All **11 official issues are EXACT_MATCH**, comparing exact identifiers from
the CSV against both the original run `bd503c1f14d4405e9adb0f1c1246e0c2` and
the current operational run `df42a1a9752c4aa283a8ffa349354916`. The official
CSV SHA-256 is
`7c53f8fb4eba03ec9b3c0fffd74f4201acacb3f9c07a399789d6f8e56a1c16f8`.
The CSV contains descriptive check conditions; these were mapped explicitly to
the registered DQ-C identifiers. Counts alone were not used as identity proof.
No SQL, execution code, existing test or assertion required modification.

### Official reconciliation

| Official issue | Check | Exact expected and detected references | Result |
|---|---|---|---|
| DQ-01 | DQ-C05 | FA-X0001, FA-X0002, FA-X0003, FA-X0004 | EXACT_MATCH |
| DQ-02 | DQ-C03 | PI-X0001, PI-X0002, expanded from two stored groups | EXACT_MATCH |
| DQ-03 | DQ-C04 | PI-X0003, PI-X0004 | EXACT_MATCH |
| DQ-04 | DQ-C01 | JE-002094; JL-005614, JL-005643, linked from the June finding | EXACT_MATCH |
| DQ-05 | DQ-C07 | INV-00385 | EXACT_MATCH |
| DQ-06 | DQ-C09 | Exact official set of 12 TASK IDs, individually compared | EXACT_MATCH |
| DQ-07 | DQ-C09 | Exact official set of eight TASK IDs, individually compared | EXACT_MATCH |
| DQ-08 | DQ-C10 | LR-002286, LR-000025 | EXACT_MATCH |
| DQ-09 | DQ-C11 | AR-0119, AR-0238, AR-0221, AR-0279, AR-0278 | EXACT_MATCH |
| DQ-10 | DQ-C08 | EXP-00371 | EXACT_MATCH |
| DQ-11 | DQ-C12 | Employee version key 100000, paired with 100001 | EXACT_MATCH |

The complete expected-versus-detected TASK lists and source-linked evidence are
in the restricted audit matrix
`data/logs/pq03/official_reconciliation_20261021T081023.md` and its companion
JSON. C03 is evaluated at group grain, C01 at month grain and C12 at interval-pair
grain; source drill-through identifies the planted references without labeling
valid contextual originals as additional planted rows. JL-005643 is the balancing
payable context, rather than an expense line selected by C01. Version key 100000
belongs to natural employee EMP-0001 and overlaps the next version for ten
inclusive days. No false negative or implementation false positive was established.

The orphan payroll gross impact is INR 192,542.42; the invoice overpayment and
negative balance are INR 100.00; the expense arithmetic excess is INR 500.00.
All agree with the official CSV. Source values and unresolved identities remain
unchanged.

### Payroll/ledger findings

Difference is payroll minus ledger; amounts are INR. C01 correctly preserves all
7,344 recorded payroll rows. There are zero payroll quarantines and no payroll
rows excluded by the warehouse; the attributed reporting subset has 7,342 rows.

| Month | Recorded payroll cost | Ledger accounts 5001-5005 | Difference | Exact contribution |
|---|---:|---:|---:|---|
| 2025-05 | 40,717,628.17 | 40,655,815.02 | +61,813.15 | Duplicate PI-X0002 |
| 2025-12 | 47,420,813.68 | 47,322,486.26 | +98,327.42 | Orphan PI-X0004 |
| 2026-02 | 44,198,850.60 | 44,044,038.71 | +154,811.89 | Duplicate PI-X0001 |
| 2026-04 | 62,264,040.50 | 62,168,025.50 | +96,015.00 | Orphan PI-X0003 |
| 2026-06 | 54,664,233.35 | 54,682,683.35 | -18,450.00 | Ledger JE-002094 |

Excluding only the two inserted duplicates in an investigative calculation
resolves their two months. The attributed subset excludes the two orphans and
resolves their two months. A combined investigative reference resolves all four
additional months, leaving June unchanged. None of these comparisons changes
the production check or any stored row.

June's D01 fixed payroll is 19,873,074.18; JL-005614 posts 19,891,524.18 to account
5001, an 18,450 excess. Salaries-payable line JL-005643 is 47,061,928.45 against
June net payroll 47,043,478.45, the same excess. Debit and credit were both
increased, explaining why C02 remains PASS while C01 detects the mismatch.

### Duplicate and freshness findings

PI-X0001 matches PI-004059 and PI-X0002 matches PI-000761 on all 32 other source
fields. C03 correctly counts two employee/business-run groups and four affected
contextual members. The inserted copies alone overstate gross by 213,025.04 and
net by 195,166.42; no valid original is labeled an additional inserted duplicate.

The five requested stale predictions are exactly AR-0119, AR-0221, AR-0238,
AR-0278 and AR-0279. They are dated 2026-03-31, 183 days before the feed maximum
and declared batch date of 2026-09-30. All 405 anomaly scoring timestamps are
2026-10-01T02:00:00Z, outside the actual October 20 load's 24-hour window.
These are 410 distinct typed source records, with no record-level overlap.
One employee occurs in both source categories; employee count is not the check's
record-count unit. A separately labeled historical scoring-clock scenario has
zero scoring-age failures and must not replace the operational result.

The 20 task and 430 attrition quarantines remain preserved and excluded from
warehouse facts. Raw-source DQ checks still expose the task problems and five
stale predictions, rather than treating the empty warehouse attrition table as
proof of freshness.

Original quality outcomes are retained at their original clock. Current
operational verification reports **1 PASS, 13 FAIL, 0 ERROR, 0 NOT_EVALUATED**:
C13 has crossed the 24-hour age boundary since the original 2-PASS run. Warehouse
engineering and all ten independent execution/preservation checks still pass.
Current verification evidence:
`data/logs/pq03/verification_ed0c8456dc674726b2d492717005d643.json`.

The preliminary investigation, including its then-unresolved matrix, remains
unchanged in `data/logs/pq03/reconciliation_investigation_20261021.json` and `.md`.
Completed official evidence is in
`data/logs/pq03/official_reconciliation_20261021T081023.json` and `.md`.
These are restricted technical audit artifacts, not manager-facing report
surfaces. Pre-investigation and resumed-phase baselines record existing code,
sources, audit rows and evidence hashes. Original and current findings remain
separate in both the database and completed reconciliation.

Additional findings are retained separately: four C01 mismatch months explained
by duplicate/orphan payroll, three C06 ambiguous/missing-payroll groups, 405 C11
anomaly-scoring failures, the elapsed C13 freshness failure and 18 C14 small-group
candidates. C14 candidates are suppressed by the guarded interface; they are
not evidence that restricted data was disclosed.

Final investigation verification passed on 21 October 2026:

* Targeted PQ-03 suite: **156 passed**, zero failures/errors/skips, 237.13 seconds.
* Full regression suite: **325 passed** (169 earlier-task tests plus 156 PQ-03),
  zero failures/errors/skips, 489.14 seconds.
* Independent PQ-03 verification: all ten checks passed; current business gate
  remains BLOCK with 1 PASS and 13 FAIL, no ERROR or NOT_EVALUATED.
* Preservation verification: all nine checks passed, including original DQ
  run/result/violation/version rows and original report contents, all 30 official
  source hashes, upstream database content and earlier evidence.
* Only README and the two existing PQ-03 documentation files changed during
  investigation. Implementation, SQL definitions and all test modules are unchanged.

Evidence: `data/logs/pq03/pytest_reconciliation_targeted.xml`,
`pytest_reconciliation_full.xml`, and `reconciliation_preservation_20261021.json`.
`git diff --check` passed. The test runs preceded receipt of the authorized CSV;
implementation, SQL and test hashes were verified unchanged after its arrival,
so no repeat of the same regression suite was needed for documentation updates.
The final resumed-phase preservation result is recorded in
`data/logs/pq03/official_reconciliation_preservation_20261021T081023.json`.

Recommendation: **READY FOR COMMIT** for manual review. Official exact-record
reconciliation is complete and no implementation correction was needed.
The business-quality gate remains **BLOCK**. Formal interpretation approvals,
future reporting privacy integration and scheduling limitations documented above
remain explicit. No commit, push, pull request, merge or branch switch was made.
