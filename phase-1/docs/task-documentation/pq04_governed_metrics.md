# PQ-04 B1-B6 - Governed metrics and acceptance preparation

Current M20 behavior is documented in the [targeted audit](pq04_m20_targeted_audit.md).
Dated B3-B6 evidence below describes its captured implementation. Earlier partial
M20 labels in historical handoff passages are superseded by this targeted correction;
the original implementation reports, audit CSV and evidence remain unchanged.
All five owner checks are **VERIFIED**, completed on **2026-10-23 using synthetic
verification data**, as recorded in the [manual verification record](pq04_manual_verification.md)
and completed [workbook](../evidence/pq04_b6_manual_checks.xlsx). M20 implementation
is completed; its official data result remains unavailable. The official gate
remains **BLOCK (1 PASS / 13 FAIL)** and all documented limitations remain.
Dated audit reports and JSON retain their captured manual-pending state; these
current documents and the completed workbook record the subsequent owner checks.
The final M20 audit recorded 751 passing repository tests; no automated suite
was rerun for this documentation update.

## Scope and architecture

B1 implements six **internal development** SQL views; B2 extends the same
deployment system to M01-M15. B3 adds M16-M21 finance/receivables views and
retains a catalog of all 28 official metrics. The targeted M20 correction implements
DSO from documented invoice/AR journal links; invalid official balances still
prevent an official numeric result.
B4 adds the seven productivity/AI views M22-M28, including safe unavailable
behavior for accepted risk predictions and forecast actuals that do not exist.
The existing DuckDB/Python/pytest architecture is retained; no placeholder
values or invented results exist. All 28 metric implementations are registered.
No dashboard or unrestricted public endpoint is enabled. B5's local reporting
boundary is described below; the official dataset remains blocked.

```mermaid
flowchart TD
    Workbook[Official metric dictionary worksheet] --> Validation[Exact workbook and CSV validation]
    CSV[Official metric dictionary CSV] --> Validation
    Warehouse[PQ-02 warehouse on a disposable copy] --> Views[M01-M28 internal SQL views]
    Validation --> Deployment[Transactional stage deployment]
    Deployment --> Views
    Deployment --> Catalog[28-row metrics.metric_catalog]
    Quality[Existing PQ-03 lineage and full quality history] --> Context[Recorded development governance context]
    Context --> Deployment
    Views --> Tests[Controlled tests and independent Python verification]
    Views --> Boundary[B5 trusted fixed-product reporting boundary]
    Boundary --> Blocked[Official reporting blocked by full quality failures]
```

`src.metrics.deploy_metrics(database, stage='B4')` requires an existing,
explicitly selected disposable database. The Python API retains its B1 default
for existing callers; request the explicit B2/B3/B4 stage to upgrade. Both
command-line entry points default to B4; explicit B1/B2/B3 modes remain available.
It refuses the repository's main `data/pulseiq.duckdb` before connecting.
Internal metric deployment and its calculation verifier do not refresh ETL,
rebuild the warehouse, execute a new quality run or change a prior quality decision.
B5 separately executes full quality runs on disposable copies for release preparation.
The original PQ-01/PQ-02/PQ-03 entry points and privacy adapters are unchanged.

## Official dictionary validation

`src.metric_catalog.load_metric_dictionary` reads only the allowlisted
`metric_dictionary` worksheet and its CSV. It validates the exact headers,
exactly 28 unique IDs M01-M28, nonblank required fields, and equality of names,
definitions, formulas, sources, grains, periods, owners, units, direction,
caveats and thresholds. Empty caveats are valid.

The nine specific workbook `n/a` / CSV blank differences are permitted only in
`minimum_group_size` for M16-M21, M24, M26 and M28. The original texts remain
separate in the catalog. Arbitrary blanks, changed thresholds and unit changes
fail validation. `n/a` is an explicit policy value, never a zero threshold.

Implemented formula/source/grain/unit/period contracts are pinned to the reviewed
B1-B4 definitions. If both sources change one of these definitions together,
deployment fails until its implementation mapping is reviewed. Additional
`implementation_dependencies` are repository mappings, not official dictionary
text. Later metrics have no invented dependency declarations.

## Namespace and catalog

All new database objects are inside `metrics`:

| Object | Purpose |
|---|---|
| `m01`-`m28` | Individually maintained internal calculations in B4; all 28 implemented |
| `receivables_context` | Single explicit report date and documented snapshot date in B3 |
| `metric_metadata` | Exact official metadata plus explicit implementation fields |
| `metric_catalog` | Reusable metadata projection with all 28 records |
| `metric_builds` | Unique deployment identity, provenance and development governance context |

The catalog includes all original dictionary fields, original CSV threshold,
parsed subject threshold/unit, implementation dependencies, view name,
implementation/availability/release status, upstream fingerprint and deployment
key, implementation stage and B2/B3/B4 policy JSON. B4 marks all M01-M28
IMPLEMENTED and all deployed views BLOCKED_B4.
Implementation is independent of current source availability. Explicit B1/B2/B3 modes retain
their original implementation contracts. Existing B1 catalog tables
are migrated transactionally by appending the two metadata columns.

Availability is evaluated **at deployment**, bound to its upstream fingerprint:
AVAILABLE_INTERNAL, PROVISIONAL_INTERNAL, PARTIAL_INTERNAL, UNAVAILABLE or NO_DATA. It is not a
certification or a continuously refreshed availability assertion. Re-deploy
after a controlled upstream refresh; an existing catalog is not authorization.

## M01-M06 definitions and physical mappings

All six grains are department x calendar month. `month_start_date` identifies
the month; `month_end` is its final date. The department-month fact supplies the
reporting scaffold. Missing source months are not manufactured as zero months.
The Executive department remains in internal calculations; no CEO exclusion is
silently applied. Any reporting-scope exclusion needs approval.

| Metric | Formula and implementation |
|---|---|
| M01 Headcount | Distinct employee identity where `hire_date <= month_end` and `exit_date IS NULL OR exit_date > month_end`, using the employee department version effective at month-end |
| M02 Hires | Distinct employees hired in the month, attributed to the department version effective on the hire date; transfers do not become hires |
| M03 Exits | Distinct employees exiting in the month, attributed to the department version effective on the exit date |
| M04 Monthly attrition | `exits / headcount_start * 100`, using the exact supplied fact components |
| M05 Rolling attrition | `SUM(exits,12m) / AVG(headcount_end,12m) * 100` |
| M06 Voluntary attrition | `SUM(voluntary_exits,12m) / AVG(headcount_end,12m) * 100` |

M01-M03 select from `dw.dim_employee` with inclusive `valid_from`/`valid_to`.
Repeated SCD versions cannot multiply people or events. Deployment rejects
conflicting department attribution at relevant month-end/hire/exit dates and
requires the calculated counts to reconcile to each non-NULL corresponding
`dw.fact_headcount_monthly` counter (`headcount_end`, `hires`, `exits`).
This makes the Phase A verified mapping an executable deployment check rather
than a permanent assumption. Supported employee types are the supplied Permanent
and Fixed-Term Contract populations; another type requires mapping review.

M04-M06 use supplied department-month fact fields. M06 does not infer individual
exit reasons. The supplied calendar/key relationship and source types are
validated. Missing required employee-history fields, duplicate surrogate keys,
duplicate department-months and incompatible inputs fail deployment.

M05/M06 order by first-of-month dates and use a calendar RANGE from eleven months
before the current month through the current month. Exactly 12 unique months
and 12 non-NULL numerator/denominator inputs are required. An older row cannot
replace a missing month. First/incomplete windows return NULL value and
INCOMPLETE_WINDOW; complete windows with a NULL component return MISSING_INPUT.
Zero denominators return NULL value and ZERO_DENOMINATOR. A real zero numerator
with a positive denominator remains zero and AVAILABLE.

M01-M03 return exact BIGINT counts. M04 preserves its exact integer components;
M05/M06 preserve exact numerator and ending-headcount sums plus the 12-period
divisor. Rate values use DuckDB's unrounded floating-point division. For the
rolling rates, `1200 * numerator / denominator_total` is algebraically the
official formula and avoids an intermediate rounded mean. Exact components
remain available for Decimal reconciliation; floating-point rates are not
claimed to be arbitrary-precision decimals.

Company ratios must be recalculated from compatible, complete components.
For example, combine rolling numerators and ending-headcount totals over the
same 12 months, then divide once. Do not average department percentages. Missing
inputs or incomplete coverage must not silently disappear through SUM/AVG.
B1 provides no company publication interface.

## Privacy and quality restrictions

M01-M03 require 5 employees; M04-M06 require 10. Those thresholds are validated
metadata, **not a claim that B1 has approved contributor cohorts**. A fact row
is not an employee. Headcount, hire/exit event populations and rolling cohorts
need explicit scope and privacy decisions before publication.

The default `src.metrics.query_metric` call raises `MetricReleaseBlocked` before
opening the database. B5 adds the trusted-service path described later in this
guide. No flag, forged catalog status, large group or company-total request
authorizes that path. Internal views may contain small aggregate cells and exact
components; the database file/connections must remain privileged. Direct SQL
inspection is for controlled development, never a public reporting API.

This closed boundary also prevents complementary-total inference through the
new B1-B4 interface. These stages do **not** implement secondary suppression or repeated
query controls. Existing M09/M22 adapters retain their documented limitations
and are not extended or presented as fully governed publication surfaces.

B5 must require all six publication conditions together:

1. Verified source and warehouse lineage.
2. Matching full business-quality approval for the same snapshot.
3. Valid calculation definitions and implementation hashes.
4. Approved metric/reporting scope.
5. Current freshness verification.
6. Request-specific privacy, including complementary totals and differencing.

A C14-only ALLOW does not replace full business approval. Historical ALLOW is
not current freshness. A successful internal query is not approval. The existing
source-quality BLOCK remains unchanged. Unknown/missing quality history is
recorded as NOT_VERIFIED; it cannot authorize release.

## Transactional deployment and fingerprints

Each deployment validates metadata and single-SELECT SQL definitions, starts a
transaction, validates sources, registers views, checks their columns/grains and
M01-M03 reconciliation, and then registers the catalog/build record. Any failure
rolls back new objects and replacements together. Extra metric views from later
stages are rejected rather than overwritten or misrepresented during B1.

The deployment key binds the official dictionary files, definitions, selected
stage SQL texts and execution code, upstream fingerprint and governance context.
B2 also fingerprints its source validation and reconciliation module. B3 adds
the finance contract code, snapshot dictionary file and requested report date.
B4 additionally fingerprints its accepted productivity/AI source-contract code.
Identical reruns reproduce the same objects/data and retain one build-history
record. Changed definitions or inputs produce a new identity.

The existing PQ-03 fingerprint covers raw/clean/quarantine/dw/audit, excluding
the new metrics namespace. Deployment compares it before and after its writes.
No metric history is inserted into upstream audit/dw schemas. Later release
authorization must independently bind the metric bundle too; the upstream hash
alone cannot detect metric-definition changes. Independent verification also
hashes the existing `dq` namespace before/after, since that history is outside
the existing upstream hash.

## Commands and automated verification

First create a new disposable copy of the warehouse under `data/test_tmp/` or a
temporary directory, without overwriting an existing copy. Then use its path:

```powershell
.\.venv\Scripts\python.exe -B -m src.metrics --database data/test_tmp/pq04_b2/copy.duckdb --stage B2
.\.venv\Scripts\python.exe -B -m src.verify_metrics --database data/test_tmp/pq04_b2/copy.duckdb --stage B2 --evidence-dir data/logs/pq04/b2_review
.\.venv\Scripts\python.exe -B -m pytest -q tests/test_metrics.py tests/test_metrics_b2.py
.\.venv\Scripts\python.exe -B -m pytest -q
git diff --check
```

`src.verify_metrics` computes expected M01-M06 answers independently in Python
from warehouse source fields; rates use Decimal precision 38. It checks every
department-month, calculation status, unique grain, repeat deployment, catalog,
upstream preservation and blocked release. General evidence reports comparison
counts, not small-group keys or candidate values. Optional evidence files have
unique names and never replace earlier quality evidence.

Tests use literal employee/transfer/leap-day fixtures and a separate 14-month
replacement-hire fixture, with independently specified answers. They cover all
six calculations, changing denominator weights, NULLs, calendar gaps, empty/zero
populations, grain, metadata integrity, rollback, idempotence, protected-main-DB
refusal, unchanged legacy adapters and a disposable official warehouse copy.

## Verified B1 evidence - 22 October 2026

The final B1 suite passed **96 tests** in 38.85 seconds. The complete regression
suite passed **421 tests** (325 existing and 96 B1) in 1,035.43 seconds, with zero
failures, errors or skips. An initial fixture added a hire without updating its
hire counter; the reconciliation guard rejected it. The fixture was corrected,
and the final suites above passed without weakening any check or prior test.

Independent verification passed all seven engineering/preservation checks:
all six metrics matched Python/Decimal answers across **5,346 department-month
results** (891 per metric), with zero mismatches, unique grains, repeatable
deployment and reporting still blocked. The copied warehouse's lineage passed;
its existing full quality decision remained BLOCK. M05/M06 correctly retain
incomplete early windows rather than fabricating complete rates.

Evidence is under `data/logs/pq04/b1_20261022T060006Z/`:

- `pytest_b1_final.xml`: final 96-test B1 run.
- `pytest_full.xml`: complete 421-test regression.
- `verification_20261022T061602Z_ac92fb29.json`: independent calculations and repeatability.
- `catalog_summary.csv`: all 28 catalog records and exact statuses.
- `baseline.json` and `preservation.json`: source/database/earlier-evidence preservation.

The retained controlled development database is
`data/test_tmp/pq04_b1_20261022T060006Z/development.duckdb`.
The main database and all original datasets remain unchanged. These results
certify B1 engineering only, not business-quality or public reporting approval.

## M07-M15 definitions, populations and safeguards

Each definition is separately maintained in `sql/metrics/M07.sql` through
`M15.sql`. Payroll is sourced from `dw.fact_payroll` through the verified
warehouse projections; attendance uses `dw.fact_attendance_monthly` directly.
No employee-ID-only history join or current-department reassignment is used.

| Metric | Exact source calculation | Grain | Unit |
|---|---|---|---|
| M07 Gross Pay | `SUM(gross_pay)` | Employee x month | INR |
| M08 Net Pay | `SUM(net_pay)` | Employee x month | INR |
| M09 Employer Cost | `SUM(employer_cost)` | Employee x month | INR |
| M10 Cost per Head | `SUM(employer_cost)/COUNT(DISTINCT employee_id)` | Department x month | INR |
| M11 Overtime Share | `SUM(overtime_pay)/SUM(employer_cost)*100` | Department x month | percent |
| M12 Variable Pay Share | `SUM(variable_pay)/SUM(gross_pay)*100` | Department x month | percent |
| M13 Attendance Rate | `(SUM(present_days)+0.5*SUM(half_days_unpaid))/SUM(scheduled_days)` | Department x month | ratio |
| M14 Late Arrival Rate | `SUM(late_arrivals)/SUM(present_days)` | Department x month | ratio |
| M15 Leave Without Pay | `SUM(lop_days)` from payroll | Employee x month | days |

M07/M08/M09/M15 use **all recorded** payroll, including the two unattributed
items. Each employee-month retains attributed and unattributed component values,
source-row counts, verified distinct contributors, warning counts and business
duplicate member counts. These employee-grain views are privileged. Their
results must not be interpreted as certified employee identities or approved
department totals. Legitimate additional runs and planted duplicates remain
recorded; no precedence or deduplication rule is invented.

M10-M12 use only the employee-attributed population and the supplied historical
surrogate-key department. The validator recomputes projection attribution from
the unique employee key plus matching identity, department and role, verifies
every original payroll field, and checks exact disjoint subset membership.
Business-duplicate flags are computed over all recorded items before selecting
the attributed cohort. Attendance surrogate identity and department matches,
physical identities, month-end/calendar links and numeric types are validated.
Existing termination/history warnings remain included and visible.

M10 implements the dictionary's literal denominator: distinct verified employee
identities having a recorded payroll item in that department-month, including
zero-pay records. No gross/net/cost positivity filter is invented. The official
snapshot has **zero zero-gross or zero-employer-cost rows**, so it cannot resolve
the ambiguity in "paid employee." The catalog and result explicitly mark the
cohort definition unapproved pending owner confirmation. Synthetic tests retain
zero-pay people and demonstrate the effect on the denominator.

M11 includes the full attributed employer-cost denominator, including employees
with no overtime. M12 uses the original `variable_pay` field without deriving
replacement components. Rates are calculated from aggregate components, never
by averaging employee percentages. M13/M14 stay ratios (0.5 means 50% only when
formatted for presentation). Half unpaid days contribute 0.5 to M13, while M15
preserves supplied fractional payroll LOP without counting leave requests.

Any NULL required source input makes the affected value NULL/MISSING_INPUT;
known components and missing-row counts remain traceable. A zero denominator
returns NULL/ZERO_DENOMINATOR. Empty populations produce no invented result
rows. Monetary and LOP sums/components retain DECIMAL precision; rates use
unrounded DOUBLE division with exact component evidence. Python reconciliation
uses precision 80, including partition checks beyond default decimal precision.

All nine B2 policies specify five **distinct employees**, with contributors
counted from verified identities rather than aggregated row counts. Employee
grains cannot satisfy the minimum by themselves. Publication remains wholly
blocked; B5 must approve safe aggregation, cohorts, filters and complementary
totals. The new M09 is separate from the unchanged PQ-03 M09 privacy adapter.

## B2 payroll reconciliation and source limitations

The independent audit compares facts directly with each warehouse cohort. All
six economic fields reconcile exactly: recorded = attributed + unattributed.
These are controlled technical audit totals, **not certified business metrics**.

| Measure | All recorded | Employee-attributed | Unattributed residual |
|---|---:|---:|---:|
| Source rows | 7,344 | 7,342 | 2 |
| Gross pay, INR | 850,032,527.73 | 849,839,985.31 | 192,542.42 |
| Net pay, INR | 751,403,815.53 | 751,213,473.11 | 190,342.42 |
| Employer cost, INR | 861,997,359.88 | 861,803,017.46 | 194,342.42 |
| Overtime, INR | 3,024,619.28 | 3,024,619.28 | 0.00 |
| Variable pay, INR | 59,696,588.35 | 59,696,588.35 | 0.00 |
| LOP days | 1,599.0 | 1,598.0 | 1.0 |

Two business-duplicate groups (four member rows) remain, as do five recorded
payroll/ledger mismatch months. Payroll minus ledger is INR 61,813.15 in May
2025; 98,327.42 in December 2025; 154,811.89 in February 2026; 96,015.00 in
April 2026; and -18,450.00 in June 2026. The audit uses the existing payroll
expense accounts 5001-5005 and a 0.01 reconciliation tolerance. Nothing is
changed to force agreement. No additional validation-vault file is accessed.
The existing full quality decision remains BLOCK and is not rerun or overwritten.

## B2 independent verification and tests

The B2 verifier preserves B1 verification and independently groups source
payroll facts in Python, matching supplied surrogate versions without using
warehouse attribution projections or metric views as expected answers. It
checks values, statuses, exact components, distinct contributors, warning and
duplicate counts, and all three payroll cohorts. Attendance is independently
grouped from source facts. DECIMAL sums compare exactly; rates use 1e-12
relative/absolute tolerance. Comparison evidence omits employee and small-group
keys; privileged reconciliation evidence includes the requested overall cohort
totals and monthly ledger differences. Keep these audit files restricted.

Synthetic fixtures cover unequal scheduled days, half days, late arrivals,
NULLs, zeros, transfers, duplicate business keys, legitimate multiple runs,
orphan payroll, monetary precision, exact cohorts, failed deployment rollback,
B1 catalog migration, repeated deployment and blocked public reporting. A
cross-cohort duplicate test confirms attribution does not erase its warning.
The original B1 test file and all upstream tests remain unchanged.

## Verified B2 evidence - 22 October 2026

The combined targeted suite passed **146 tests** (96 unchanged B1 and 50 B2)
in 56.12 seconds, with zero failures, errors or skips. During implementation an
initial 144-test run had 143 passes and one repeatability-verifier failure while
fingerprinted code was still being edited. A subsequent 145-test run passed;
the final 146-test run adds cross-cohort duplicate coverage. Checks and prior
tests were not weakened.

The complete regression suite then passed **471 tests** (325 PQ-01/PQ-02/PQ-03,
96 B1 and 50 B2) in **712.92 seconds**, with zero failures, errors or skips.
The exact commands were:

```powershell
.venv\Scripts\python.exe -B -m pytest -q tests/test_metrics.py tests/test_metrics_b2.py --junitxml=data/logs/pq04/b2_20261022T064501Z/pytest_targeted_complete.xml
.venv\Scripts\python.exe -B -m pytest -q --junitxml=data/logs/pq04/b2_20261022T064501Z/pytest_full.xml
.venv\Scripts\python.exe -B -m src.verify_metrics --database data/test_tmp/pq04_b2_20261022T064501Z/development.duckdb --stage B2 --evidence-dir data/logs/pq04/b2_20261022T064501Z
git diff --check
```

Independent verification passed all eight engineering/preservation checks.
All **35,704** metric results matched: 5,346 B1 results and 30,358 B2 results,
including 7,342 employee-months per M07/M08/M09/M15 and 198 department-months
per M10-M14. Value and component mismatches were zero. The 7,343 attendance
records retain all 85 warehouse warnings. Their exact audit components are
150,215 scheduled days, 141,195 present days, 572 unpaid half days and 9,637 late
arrivals. These components remain audit evidence rather than public company
rate outputs. M15 reconciles 1,599.0 recorded LOP days into 1,598.0 attributed
and 1.0 unattributed days.

The retained development database is
`data/test_tmp/pq04_b2_20261022T064501Z/development.duckdb`. It contains 15 metric
views plus the catalog view; M16-M28 have no placeholder views. Repeated
deployment is identical, upstream lineage passes, and full quality remains
BLOCK under existing run `c38fcaede8084763b9b3ea637bdc2f4a`.

Evidence is under `data/logs/pq04/b2_20261022T064501Z/`:

- `pytest_targeted_complete.xml`: final 146-test targeted run.
- `pytest_full.xml`: complete 471-test regression.
- `verification_20261022T065550Z_ed90f526.json`: final independent calculation,
  component, cohort, repeatability and reporting checks.
- `catalog_summary.csv`: all 28 catalog statuses and implementation stages.
- `calculation_summary.json`: row/status counts and attendance audit components.
- `baseline.json`: preservation baseline captured before B2 implementation.
- `preservation.json`: final file/source/database/quality/evidence and test checks.

All original sources, the main database, existing quality history and prior
evidence remain unchanged. B1 SQL/tests and PQ-01/PQ-02/PQ-03 implementation
files retain their baseline hashes. Only the three metric foundation/verifier
modules and two documentation files change among baseline files. Branch remains
`task-4-governed-metrics`; no commit, push, merge or branch switch was performed.

## M16-M21 finance and receivables contracts

B3 resumes the existing work and upgrades B1/B2 transactionally. Each finance
definition lives in its own SQL file. All results and components are privileged
development evidence; publication remains blocked even when a calculation is
internally available. A financial metric's explicit `n/a` employee threshold
does not authorize disclosure of financial or client data.

| Metric | Calculation and source | Implemented grain |
|---|---|---|
| M16 Revenue | Negated ledger signed amount, accounts 4001-4004; GST account 2200 excluded | Account x posting month |
| M17 Net profit | Negated signed amount across 4xxx/5xxx, including interest income 4900 | Posting month |
| M18 Operating margin | Net profit / aggregate M16 revenue x 100; uses the dictionary's net profit numerator despite the metric name | Posting month |
| M19 Payroll share | Ledger payroll accounts 5001-5005 / aggregate M16 revenue x 100 | Posting month |
| M20 DSO | Closing invoice balances / journal-supported GST-inclusive credit sales over 90 days x 90; unsafe inputs give NULL | Explicit report date, one documented snapshot |
| M21 Overdue receivables | Recorded balance where due date is strictly before report date, excluding DRAFT/CANCELLED | Client x explicit report date |

M19 follows the official caveat, "Use ledger payroll accounts to avoid mismatch."
M09 recorded payroll remains separate reconciliation evidence, with its own
candidate ratio, payroll-minus-ledger difference, business-duplicate member
counts and unattributed counts. Independently aggregated monthly components
prevent payroll/ledger line multiplication. M09 does not replace the official
ledger numerator and no source mismatch is repaired.

The targeted source audit resolves credit-sales eligibility from both named
official sources. The data dictionary defines invoice totals including GST,
invoice journal links and source-document identities. Account 1100 is Accounts
Receivable; 4001-4004 are invoice revenue; 2200 is GST Output Payable. All 111
invoices in the supported 90-day window have matching AR debits, revenue/GST
credits and issue/posting dates. All have deferred payment terms. A separate
credit-sale flag or invented Finance approval is unnecessary for this extract.

M20 sums closing recorded balances for non-DRAFT/non-CANCELLED issued invoices,
including carried-in balances. Its denominator includes PAID and open invoices
issued in `(report_date - 90 days, report_date]`, using exact GST-inclusive totals.
Each denominator invoice must have its matching INVOICE journal, source ID,
posting date, AR debit and revenue/GST credits. Missing or contradictory proof
withholds the whole result; undocumented cash/adjustment patterns are not silently
treated as credit sales. Journal lines are aggregated before the invoice join.

Policy: `DOCUMENTED_AR_INVOICE_JOURNAL_GST_INCLUSIVE`. Valid inputs produce
`AVAILABLE` DSO in days. Missing input, invalid source, absent sales and a zero
denominator remain distinct unavailable outcomes. A genuine zero receivable
balance with positive supported sales produces zero days. The catalog records
`IMPLEMENTED` separately from availability. Legacy `candidate_*` columns remain
private compatibility aliases of the evaluated result/components; they no longer
represent an unapproved alternative calculation and are never returned by B5.

The two official invoice ageing descriptions document **30 September 2026**.
`metrics.receivables_context` stores that snapshot date separately from the
requested report date. B3 defaults explicitly to 2026-09-30, never today's date.
Every other requested date, including earlier dates, returns
UNSUPPORTED_REPORT_DATE with NULL official values, candidate values and monetary
balance components. Current balances cannot reconstruct historical balances;
payment history alone does not establish a complete receivables history.
M20 exposes one date row rather than manufacturing a monthly DSO series.

M20 aggregates invoice journal lines to one proof per invoice; M21 reads invoices directly. Neither joins payments. The 51 carried-in invoices
and all 32 invoices with multiple payments are preserved. Excluded status rows
and future-issued invoices are outside the supported snapshot's calculation;
all source rows remain intact. M21's exact-day due dates are not yet overdue.
An eligible client with no overdue balance has a genuine zero; an empty invoice
population produces no client result and M20 NO_DATA.

Negative balances, unknown statuses, inconsistent invoice arithmetic and PAID
records with nonzero balances block affected results. Missing fields yield
MISSING_INPUT. The planted negative INR 100 balance is retained exactly, never
clipped, dropped, offset against safe client totals or repaired. M20 blocks its
whole official calculation and its compatibility alias; M21 blocks the affected client cell. Raw recorded sums remain
explicit diagnostic components at the supported snapshot and cannot be summed
into a certified total. No total combines safe clients with an unavailable cell.

Ledger signs, posting month/date alignment, unique physical keys, account
classification, leaf accounts and invoice/client/account/payment references are
validated before deployment. NULL signed amounts block affected M16/M17 and
downstream ratios. Incomplete monthly components, missing periods and zero
denominators are distinguished. Sums retain DECIMAL precision; rates remain
unrounded DOUBLE with independent Decimal comparison. Missing account-months
are not manufactured as zero activity.

```powershell
.\.venv\Scripts\python.exe -B -m src.metrics --database data/test_tmp/pq04_b3_20261022T071840Z/development.duckdb --stage B3
.\.venv\Scripts\python.exe -B -m src.verify_metrics --database data/test_tmp/pq04_b3_20261022T071840Z/development.duckdb --stage B3 --evidence-dir data/logs/pq04/b3_20261022T071840Z
.\.venv\Scripts\python.exe -B -m pytest -q tests/test_metrics.py tests/test_metrics_b2.py tests/test_metrics_b3.py
.\.venv\Scripts\python.exe -B -m pytest -q
```

The independent B3 oracle reads warehouse facts directly and computes Python
groups and Decimal arithmetic at precision 80. It checks every finance value,
status, exact monetary component, count, policy label and snapshot/window date.
The combined verifier retains all B1/B2 comparisons, payroll cohort checks,
idempotence, upstream preservation, quality-history preservation and blocked
reporting checks. Tests additionally exercise B1/B2 upgrades, replacement-view
and report-context rollback, malformed source identities/mappings, dictionary
drift, NULLs, empty data, 90-day boundaries and unsupported report dates.

## Verified B3 evidence - 22 October 2026

The complete regression passed **530 tests in 1,016.70 seconds**, with zero
failures, errors or skips. This includes **205 B1/B2/B3 tests**: 96 B1, 50 B2
and **59 B3**. All 325 legacy tests remain unchanged and pass. Python
compilation and `git diff --check` also pass.

Independent verification passes all **11 checks** and matches **35,858 results**
with zero mismatches: 35,704 B1/B2 and 154 B3. B3 has 71 account-month revenue
rows, 18 rows each for net profit, margin and payroll share, one unavailable DSO
row and 28 client snapshot rows. One client cell is blocked by the retained
negative balance. No zero row is manufactured for account 4004 in December
2025, where no source posting exists.

The independent finance audit compares all original fields across **8,311**
ledger, invoice, payment, account and client records with zero differences.
All 743 invoices, 51 carried-in invoices, 709 payments and 32 invoices with
multiple payments remain intact. M20 is unavailable; its candidate is also
NULL/INVALID_SOURCE on this unchanged snapshot. The five payroll/ledger
mismatch months remain separate M09 reconciliation evidence.

All **12 preservation checks** pass against the retained original pre-B3
baseline: all 30 official sources, the main database's physical hash, 86 earlier
evidence files, 55 protected implementation files, copied upstream content and
copied quality history remain unchanged. Repeat deployments are identical and
transactional rollback passes for fresh deployments and B1/B2/B3 upgrades.
The original quality run remains BLOCK; every metric release remains blocked.

Evidence is under `data/logs/pq04/b3_20261022T071840Z/`, including final
`pytest_full.xml`, `verification_20261022T095920Z_ea3320fc.json`,
`financial_audit.json`, `catalog_summary.csv` and `preservation.json`.
The retained disposable database is
`data/test_tmp/pq04_b3_20261022T071840Z/development.duckdb`.
B3 retains Decimal finance components, invoice grain and the documented
receivables snapshot. Invalid balances remain unavailable and the full quality
BLOCK prevents official release.

At the B3 handoff, status was **B3 engineering complete with explicit business
limitations** and M20 was partial/unavailable. The later targeted M20 audit
completed its implementation; its official data result remains unavailable.
B3 reporting was BLOCKED_B3. Branch and HEAD were unchanged; no commit, push,
merge, switch or history operation occurred during that stage.

## B4 productivity and AI: M22-M28

B4 extends the same deployment, catalog and verifier. It does not change
PQ-01 validation, PQ-02 sources/joins, PQ-03 checks or the legacy privacy
adapters. Every official metric has a separate SQL file. All SQL results and
exact components remain privileged development evidence.

| Metric | Physical source and calculation | Implemented grain | Unit / minimum |
|---|---|---|---|
| M22 Completion | `dw.fact_task`: distinct Done tasks / distinct non-Cancelled tasks x 100 | Team x sprint | Percent points / 5 eligible tasks |
| M23 On-time delivery | Done tasks completed on/before `dw.dim_sprint.end_date` / Done tasks x 100 | Team x sprint | Percent points / 5 Done tasks |
| M24 Velocity | SUM of Done story points | Team x sprint | Exact integer points / n/a |
| M25 Cycle time | SUM of Done calendar-day intervals / Done task count | Team x sprint | Unrounded days / 5 Done tasks |
| M26 Flag share | Flagged supplied scoring results / all supplied scoring results x 100 | Source dataset x source month | Percent points / n/a |
| M27 High-risk share | Distinct accepted High employees / distinct accepted assessed employees x 100 | Department x prediction date x model | Percent points / 10 employees per cohort |
| M28 MAPE | Mean absolute point forecast error / actual, x 100, over the evaluation window | Department x forecast month x model x training vintage | Percent points / n/a |

The dictionary's fractional formulas for M22/M23/M26/M27 have **percent**
units. The unchanged PQ-03 `SURFACES['M22']` adapter already returns
`100.0 * Done / non-Cancelled`. B4 preserves that established convention;
62.5 represents 62.5%, not a fraction of 0.625. M24 remains exact HUGEINT SUM
over BIGINT source points. Ratios use DOUBLE and independent Decimal checks;
M25 retains its exact integer elapsed-day numerator and task denominator, so
fractional averages are not rounded away. Source dates have calendar-day
precision; no intraday durations are fabricated.

### Tasks, dates, attribution and privacy

Task physical IDs and team/sprint dimension IDs must be unique. Deployment
rejects duplicate physical IDs and missing team/sprint/assignee identities.
There is no fan-out against employee SCD history. Assignee identity is checked
against the existing distinct `dw.employee_identity` projection; assignment
history remains unresolved and creation date is never used as an effective
assignment date. Team/sprint values remain the supplied task attribution.

M22 excludes only Cancelled from planned/eligible tasks: To Do, In Progress,
Blocked and Done all belong in its denominator. M23/M24/M25 use Done only.
NULL/unknown statuses block affected cells. M23 independently computes the
date condition and checks the preserved supplied `completed_on_time` flag;
conflicting flags, completion before start, start before creation, and
due-date/sprint-end disagreement are explicit errors. The current equality
of task due dates and sprint end is an independently checked invariant,
not an assumed property of future data.

M25 subtracts the accepted start/completion dates, including same-day zero
cycles, and ignores the uncontracted supplied cycle-time field. Missing Done
dates block the whole group rather than dropping tasks from AVG. Negative
intervals are INVALID_SOURCE. M24 handles NULL/negative Done points explicitly;
a real zero-point input remains zero. It does not infer that zero points would
pass the separate current PQ-01 allowed-values contract. Zero/no-Done task
groups have NULL rates and ZERO_DENOMINATOR, while velocity is genuinely zero.
Empty task input yields no invented team/sprint rows.

The official M22 caveat identifies a **sample feed until the live board is
ready**. All four task metrics carry SAMPLE_TASK_FEED and
AVAILABLE_PROVISIONAL; the catalog reports PROVISIONAL_INTERNAL when complete.
Velocity reflects team estimation practices. It is not an individual
performance measure, a cross-team ranking, or proof of better productivity.

Internal `contributor_count` and `privacy_status` reflect the actual eligible
population: non-Cancelled tasks for M22, Done tasks for M23/M25, and distinct
accepted employees per date/model for M27. BELOW_MINIMUM and
MINIMUM_MET_PENDING_B5 distinguish threshold state, not release approval.
Small internal cells remain privileged; the reporting API always rejects them
and every larger cell as well. M24/M26/M28 retain the dictionary's n/a threshold
and NOT_APPLICABLE semantics; n/a never implies unrestricted disclosure.

### Anomaly population and model information

M26 uses only `dw.fact_anomaly`. Its denominator is supplied scored-result
events, not attendance/payroll facts, source feature IDs inferred from other
tables, or invented unflagged results. A scoring-event identity is
source dataset + record ID + source calendar month + model version + scored-at time.
The source contract permits month-start or month-end period dates. Both map to
one month-start output key; using different date labels cannot conceal a
duplicate scoring event or split one month's denominator.
Repeated events under different physical IDs block the affected group; repeated
physical result IDs fail deployment. Distinct model/time events remain distinct
supplied scoring results, with deterministic `model_versions` and `scoring_runs`
evidence. This preserves the official source/month grain while disclosing the
model mixture. Future reporting needs an approved run/model selection policy.

NULL flags or missing model/time metadata are MISSING_INPUT; unknown flags or
duplicate event identities are INVALID_SOURCE. M26 is always labeled
SUPPLIED_SCORED_RESULTS_ONLY_COVERAGE_UNVERIFIED and AVAILABLE_PROVISIONAL when
calculable, even if a synthetic fixture includes both Y and N. Seeing unflagged
rows does not establish complete scoring coverage.

The actual source has 405 Y results: 221 attendance and 184 payroll results.
Its 100% supplied-result shares are not an organization-wide anomaly rate.
The feature scoring populations are not provided, and flags remain leads,
not proven incidents. PQ-03 scoring-staleness findings remain unchanged.

### Accepted attrition-risk cohorts

M27 reads only `dw.fact_attrition_risk`, with verified employee surrogate-key,
department and effective prediction-date relationships. It never reads
quarantined or raw predictions as accepted inputs. Dates and models are
separate cohorts; no latest-record or latest-425 fallback exists. Multiple
predictions for an employee/date/model block all affected cohorts, even when
their risk bands agree; no arbitrary winner is chosen. Different snapshots
or models stay independent. Only grouped counts/shares leave the view; there
are no employee identifiers, names, scores or reason fields in its output.
Employee activity follows the unchanged PQ-01 contract: hire date is inclusive
and an exit date equal to the prediction date is still active. SCD validity
bounds remain inclusive. A dedicated test validates the complete initial
synthetic risk feed using the original workbook-backed PQ-01 validator before
using its accepted warehouse-shaped rows for the metric calculation.

The actual accepted table is empty because all 430 supplied predictions were
quarantined by the unchanged mixed-date batch contract. M27 therefore returns
no fabricated department rows, catalog NO_DATA, and explicit
NO_ACCEPTED_PREDICTIONS evidence. A valid accepted cohort with no High people
would instead return zero. A cohort below ten assessed employees has a separate
BELOW_MINIMUM privacy state and is unavailable for publication. Synthetic
multi-date test populations represent separately accepted historical snapshots,
not authorization to accept a mixed-date incoming batch.

### Forecast evaluation scope and unavailable actuals

M28 matches only `metric='headcount_end'` **department** forecasts to the exact
department and month in `dw.fact_headcount_monthly.headcount_end`. Company ALL
forecasts and attrition-rate forecasts are outside this department-headcount
evaluation. All original forecasts remain intact. No ALL actual, future actual,
backfilled headcount or alternative metric is manufactured.

Model version and `trained_through` identify distinct evaluation vintages.
The training cutoff must be a valid month strictly before the forecast month.
The source lacks a separate issuance timestamp, so this is an available
training-vintage definition, not proof of when a forecast was actually issued.
Multiple physical forecasts for the same metric/department/month/model/vintage
block that month and all affected rolling windows; different versions never
multiply an actual join or silently replace each other.

The internal rolling scope is **observed forecast months within the trailing
12 calendar months**, inclusive of the row's forecast month, for the same
department/model/training vintage. `forecast_months`, window bounds and exact
pair components disclose coverage; unforecast months are not invented. Every
observed forecast month in that window needs a valid nonzero actual and valid
forecast. Missing actuals, NULL forecasts, zero/negative actuals, invalid
cutoffs and duplicate forecasts block the whole affected window. The mean is
an unweighted average of point absolute percentage errors, not error of pooled
actual/forecast totals. Valid windows remain AVAILABLE_PROVISIONAL pending
business approval of this evaluation scope; B4 does not claim that approval.

The actual forecasts span October 2026-March 2027; actual headcount ends in
September 2026. None of the 60 department-headcount forecasts has a matching
actual. Each M28 row has NULL value/MISSING_ACTUAL; catalog UNAVAILABLE and
NO_MATCHING_ACTUALS evidence. Actual forecast accuracy has **not** been
validated. Controlled fixtures demonstrate exact, over/under, multiple-month,
calendar-window, model, vintage, duplicate, NULL, missing and zero-actual cases.

### B4 operations and independent verification

```powershell
.\.venv\Scripts\python.exe -B -m src.metrics --database data/test_tmp/pq04_b4_20261022T103617Z/development.duckdb --stage B4
.\.venv\Scripts\python.exe -B -m src.verify_metrics --database data/test_tmp/pq04_b4_20261022T103617Z/development.duckdb --stage B4 --evidence-dir data/logs/pq04/b4_20261022T103617Z
.\.venv\Scripts\python.exe -B -m pytest -q tests/test_metrics_b4.py
.\.venv\Scripts\python.exe -B -m pytest -q tests/test_metrics.py tests/test_metrics_b2.py tests/test_metrics_b3.py tests/test_metrics_b4.py
.\.venv\Scripts\python.exe -B -m pytest -q
git diff --check
```

`src.metric_productivity` validates B4 contracts and result grains in the
existing transaction. `src.verify_metric_productivity` independently groups
accepted facts and calculates Decimal expectations at precision 80. It does
not read metric views or reuse their SQL as expected answers. The combined
verifier retains all B1-B3 checks and reports each B4 cohort's source population,
period/model/vintage, numerator, denominator, expected value, SQL value,
difference, availability and NOT_CERTIFIED status. Evidence files are
privileged audit artifacts, not public release surfaces.

At the B4 handoff the catalog had 28 definitions and 28 SQL views, with 27
IMPLEMENTED and M20 PARTIAL_IMPLEMENTATION. The later M20 correction completed
that implementation, so all 28 are now IMPLEMENTED; official M20 data remains
unavailable. All catalog release states remain BLOCKED_B4. Safe empty datasets have NO_DATA, with explicit M27/M28 reason
evidence. No inference controls, public dashboards, release overrides, or B5
publication implementation are added.

### Remaining business decisions and B5 integration

The M10 paid-employee cohort remains unapproved. M19's ledger numerator is
resolved by the dictionary caveat, while the five known payroll/ledger mismatch
months remain quality/reconciliation blockers. Credit-sales eligibility was
unresolved at the B4 handoff; the later M20 audit resolved it and completed
M20 implementation. Its official data result remains unavailable because of
the preserved source defect. M21 remains tied
to the 30 September 2026 snapshot, with the negative-balance client withheld.
No B4 calculation changes those prior limitations.

B4 additionally requires an approved live task source/reporting scope, evidence
of complete anomaly scoring populations and run/model selection, a valid
accepted risk feed, and actuals for forecast months. Forecast evaluation scope
and vintage selection need explicit owner approval. No task, risk or forecast
scope approval is inferred from a successful calculation test.

B5 must integrate current source/warehouse lineage, matching full business
quality approval, metric-bundle/catalog-version validation, approved query
groups/filters/model/snapshot scope, freshness and query-specific contributor
counting. It must enforce small-group suppression, complementary-total and
repeated-query/differencing protection, and controlled sensitive-data access
on every release surface. A minimum-count label or C14-only ALLOW is not that
authorization. These requirements are documentation only; B5 is not implemented.

## Verified B4 independent evidence - 22 October 2026

The final dedicated B4 suite passed **72 tests in 261.36 seconds**, with zero
failures, errors or skips. It covers every requested metric and boundary,
contract-valid predictions, accepted-source exclusion, privacy contributors,
catalog/status integration, source mappings, rollback and repeatability.
The combined B1-B4 metric suite also passed **277 tests in 512.49 seconds**:
96 B1, 50 B2, 59 B3 and 72 B4, with zero failures, errors or skips.
The complete repository regression passed **602 tests in 1,543.35 seconds**,
including all 325 unchanged legacy tests, with zero failures, errors or skips.
Python compilation, `git diff --check`, and an additional whitespace check of
all metric source/SQL/test/documentation files passed.

Independent verification passes all **11 engineering checks**, with **38,386**
matching result rows and zero value/component/status/grain mismatches.
This retains all 35,858 B1-B3 comparisons and adds **2,528 B4 results**:
608 rows each for M22-M25, 36 supplied anomaly source/month rows, no accepted
risk rows, and 60 unavailable department-headcount forecast rows. M27's empty
result and M28's NULL/MISSING_ACTUAL states are verified source limitations,
not real-data risk/forecast formula acceptance.

For official sample team T01 / sprint SP-01, Python and SQL agree exactly
(with tolerance only for the repeating DOUBLE percentage):

| Metric | Independent components | Expected and SQL result |
|---|---|---|
| M22 | 50 Done / 55 non-Cancelled tasks | 90.9090909090909 percent points |
| M23 | 48 on-time / 50 Done tasks | 96 percent points |
| M24 | 162 Done story points | 162 points |
| M25 | 232 elapsed days / 50 Done tasks | 4.64 days |

All 28,848 accepted tasks remain, including 24,119 Done and 898 Cancelled.
Task due dates match sprint end for every accepted task. The anomaly source
retains all 405 supplied Y results (221 attendance / 184 payroll), with 36
provisional 100% supplied-result cells. Actual task contributor counts meet
their metric-specific minimum in all 608 cells, but neither that observation
nor a successful calculation approves release.

The separately retained **synthetic controlled** database passes all 11 checks
across 118 total results, including **24 B4 results**. Its complete prediction
fixture passes the unchanged original workbook-backed PQ-01 contract. The
controlled examples below demonstrate the formulas, not actual business or
forecast performance:

| Metric | Controlled independent calculation | SQL result |
|---|---|---|
| M22 | 5 / 8 x 100 | 62.5 |
| M23 | 4 / 5 x 100 | 80 |
| M24 | SUM(1,2,3,5,8) | 19 |
| M25 | SUM(0,1,3,5,2) / 5 | 2.2 |
| M26 | 2 flagged / 3 supplied scored events x 100 | 66.66666666666667 |
| M27 | 2 High / 10 assessed accepted employees x 100 | 20 |
| M28 | Mean(0%,100%,50%) across three observed forecast months | 50 |

The official source-field audit compares all 66 original columns across six
source tables. It retains 29,379 accepted task/anomaly/forecast/team/sprint rows
with zero changed or invented accepted rows. The exact 20 task and 430 risk
identities absent from the warehouse match the existing quarantine sets. No
quarantined prediction is reintroduced. All task history-attribution states
remain UNRESOLVED_ASSIGNMENT_DATE; no assignment date is inferred.

At B4 verification all 28 metric views executed and M20 was partial; its later
implementation is completed with the official data result unavailable. M27 has NO_DATA with explicit
NO_ACCEPTED_PREDICTIONS, and M28 is UNAVAILABLE with NO_MATCHING_ACTUALS. Repeat
deployments preserve metric outputs/catalog/build history. Rollback tests cover
fresh deployment and upgrades from B1/B2/B3/B4, including replaced earlier
views, new later views, catalog, build history and receivables date context.

Evidence directory: `data/logs/pq04/b4_20261022T103617Z/`.

- `baseline.json`: pre-B4 hashes, Git state and verified prior B3 evidence.
- `verification_20261022T110046Z_5f239b79.json`: final official-copy verification.
- `official_source_audit_complete.json`: source identities, original-field
  comparisons, source limits and unchanged full quality history.
- `controlled_verification_complete.json` and `controlled_examples_complete.json`:
  explicitly labeled synthetic expected-versus-SQL evidence.
- `catalog_summary.csv`: all 28 definitions, implementation/availability/release
  states, policy metadata and deployment identity.
- `pytest_b4_complete.xml`, `pytest_metrics_complete.xml`, `pytest_full_complete.xml`:
  final targeted, combined and repository regression records.
- `preservation.json`: final preservation/coverage/Git checks and code hashes.

The retained official development copy is
`data/test_tmp/pq04_b4_20261022T103617Z/development.duckdb`; the controlled
copy is `data/test_tmp/pq04_b4_20261022T103617Z/controlled_complete/history.duckdb`.
Earlier exploratory evidence is retained. An initial test-fixture collision
with the existing employee-identity view was corrected. Contract review added
inclusive prediction exit-date coverage and month-start/month-end anomaly
grouping/duplicate coverage. No earlier test or source contract was weakened.

All **15 final preservation checks pass** against the pre-B4 205-file baseline.
All **30 official source files**, the main database's physical SHA-256,
**98 prior evidence files**, and **63 protected implementation files** remain
unchanged. Copied upstream and complete `dq` fingerprints also match the
retained B3 evidence. All 21 prior metric SQL files and all previous tests are
unchanged. Only the three shared metric foundation/verifier modules, operating
guide and README change among baseline files; ten B4 source/test files are new.
Exact final code/SQL/test/documentation hashes are recorded in preservation.json.

The original quality run `c38fcaede8084763b9b3ea637bdc2f4a` remains **1 PASS /
13 FAIL / 0 ERROR / 0 NOT_EVALUATED**, with full gate **BLOCK**. Reporting remains
**BLOCKED_B4**. This is engineering completion with documented business/source
limitations, not financial, AI-model or publication certification.

Final verdict: **COMPLETE WITH DOCUMENTED LIMITATIONS** for B4. Branch remains
`task-4-governed-metrics`, HEAD remains
`b04d23221a935e04dc6375f88cbb5055f53823ba`, and the index is empty. All changes
remain uncommitted; no commit, push, pull request, merge, branch switch or history
operation occurred. At B4 completion, B5 had not started; subsequent B5 work is
documented below.

## Remaining stages

B1-B5 are implemented subject to the documented source/business limitations.
B6 completed the authorized final audit and prepared owner acceptance artifacts.
The owner completed all five synthetic manual checks on 2026-10-23.
M20 is implemented; official DSO remains unavailable because the preserved negative balance is invalid. No additional credit-sales population approval is required for the documented extract.

| Stage | Remaining work |
|---|---|
| Human acceptance | Five synthetic owner calculator checks completed 2026-10-23; business/source limitation review, cleanup decisions and Git review remain |
| PQ-05 | Separately authorized dashboard work; broader governed reporting scopes require approval |

This grouping is planning guidance, not authorization to implement later stages.
No certified company metrics or completed privacy release are claimed by B1-B4.
The dated B1-B6 evidence below retains its original scope. The B6 engineering
report records its historical audit snapshot; the current manual-completion
status is recorded above and in the completed workbook. The M20 audit records
the subsequent implementation correction and its engineering test results.

## B5 governed reporting boundary

`src.metrics.query_metric` remains the reporting entry point. A request must carry
an opaque caller handle issued by a trusted `ReportingService`; passing a role
name, permission dictionary, approval flag or a raw connection never authenticates
a request. The hosting application supplies an authenticated-session validator
and an external random signing key of at least 32 bytes. There is no HTTP endpoint,
real credential, demo-user authentication or production identity-provider dependency.
`Product`, `Principal`, key, clock, database path and validator are trusted host
configuration, never client inputs. The default entry point still refuses release.

For an already deployed disposable B4 database, trusted hosting code uses the
following pattern (the key and session validator come from the host):

```python
service = ReportingService(
    disposable_database, Product('M01', '2026-09-01'),
    signing_key=external_key, session_validator=authenticate_server_session,
)
service.prepare_release(evidence_dir=restricted_evidence_directory)
caller = service.authenticate(server_session_token)
result = query_metric(disposable_database, 'M01', ('department_id',),
                      service=service, caller=caller)
```

The official dataset refuses preparation at the full quality gate. This pattern
does not grant an anonymous caller configuration or administration access.

The request order is identity, metric/confidentiality scope, signed immutable
product and definitions, source/warehouse lineage, full quality evidence, current
freshness, metric eligibility, dimension/filter validation, permitted population
selection, native calculation, distinct contributor counting, withholding and
fixed-partition inference protection. Exceptions contain only fixed reason codes.
No sensitive SQL failure, private identity, suppressed key/count/value, raw
connection, numerator, salary item or risk diagnostic enters a reporting response.

### Full quality and definition integrity

The trusted administrator calls `prepare_release()`. It executes the existing
PQ-03 runner in **daily/all** mode using the original 14 checks, original SQL and
current catalog/code. All 14 must PASS, including warnings. No warning exception
or metric-specific waiver is approved. Query-only C14 and hourly freshness runs
cannot substitute. The official data therefore remains BLOCK, without a release
approval. A failed run retains diagnostic quality history and grants no authority.

The boundary checks ETL and published warehouse lineage, protected content hash,
exact official 28 definitions/all fields, nine n/a representation differences,
thresholds, implementation/availability/policy/dependency metadata, build identity,
the B4 definition bundle and actual DuckDB view SQL. Canonical SQL comparison
accounts for DuckDB's equivalent CROSS JOIN/comma and type-quoting serialization.
SQL, metadata, source, warehouse, quality version and policy changes invalidate
approval. It never rewrites upstream data or saved warehouse fingerprints.

`metrics.reporting_product` stores the signed product; `metrics.release_approvals`
stores append-only signed approval receipts. HMAC binds the external key to the
metric bundle, complete quality-history digest, current code, immutable product,
source hash and deployment identity. The current 14 persisted results and their
exact check versions/SQL/metadata must match the genuine run. Any history edit or
new quality execution requires a new trusted preparation; the latest full run
must be the approved one. Approval sealing cannot merely import an editable
ALLOW row. Check-version evidence is validated before sealing, including existing
rows that the PQ-03 runner intentionally preserves on conflict.

Each request revalidates in one read transaction. Quality evaluation, original
load start and successful load finish must be no later than the trusted current
clock and no older than 24 hours. Historical replay clocks are server-only test
configuration. The production default uses actual UTC time. A new deployment
after quality preparation changes the deployment binding and requires preparation
again. Repeating preparation on an identical snapshot is supported; old records
remain. The internal B1-B4 catalog keeps its established BLOCKED_B4 development
status; a B5 receipt authorizes only the declared fixed product, never a global
catalog ALLOW. Responses distinguish CERTIFIED, PROVISIONAL_NOT_CERTIFIED and
WITHHELD; refusal uses reason codes such as FULL_QUALITY_BLOCKED,
SNAPSHOT_MISMATCH, DEFINITION_INTEGRITY and UNSAFE_REPORTING_PATTERN.

### All 28 release policies

| Metrics | Official minimum | B5 permitted product or blocking decision |
|---|---|---|
| M01 | 5 employees | Department at one month end; distinct effective active identities |
| M02-M03 | 5 employees | Blocked pending hire/exit contributor approval |
| M04-M06 | 10 employees | Blocked pending monthly/rolling contributor approval; incomplete windows remain unavailable |
| M07-M09 | 5 employees | Internal employee sums; payroll rollup population approval pending |
| M10 | 5 employees | Paid-employee definition and payroll population approval pending |
| M11-M12 | 5 employees | Payroll population approval pending; no averaging ratios |
| M13-M14 | 5 employees | Department at one month; native ratio of summed components, distinct recorded employees with positive denominator contributions |
| M15 | 5 employees | Internal employee LOP sums; payroll rollup population approval pending |
| M16 | n/a | One month, disjoint account cells; financial permission required |
| M17-M19 | n/a | One native company-month result; financial permission required |
| M20 | n/a | One native company result at 2026-09-30; full financial permission and genuine full-quality approval required; invalid sources withheld |
| M21 | n/a | Disjoint client cells only at 2026-09-30; invalid cells withheld; financial permission required |
| M22 | 5 tasks | One sprint, disjoint teams; distinct non-Cancelled tasks; provisional sample only |
| M23, M25 | 5 tasks | One sprint, disjoint teams; distinct Done tasks; provisional sample only |
| M24 | n/a | One fixed team and sprint; provisional velocity; no cross-team query/ranking |
| M26 | n/a | One supplied-scoring month, disjoint source datasets; prediction permission; provisional coverage label |
| M27 | 10 employees | Accepted-only internal date/model cohorts; publication population approval pending; no raw fallback |
| M28 | n/a | Actuals/window/vintage scope approval pending; no invented actuals or zero MAPE |

No n/a value is converted to a guessed threshold. Financial and prediction
confidentiality applies even without a subject minimum. Null, blank and duplicate
contributor identities cannot authorize a result. Employee history counts use
distinct IDs rather than SCD rows. Attendance duplicate employee-month records,
nonpositive denominator contributors and missing identities withhold the cell.
Attendance cells with retained source/history warnings are also withheld; a
successful full quality run does not silently approve unresolved attribution.
Task counts are recomputed from filtered accepted facts at the fixed team/sprint,
using their actual metric denominator population. No private contributor count
is returned. All native calculation status checks precede release. Empty, invalid,
zero-denominator or below-threshold cells return no key or value.

The five M19 payroll/ledger mismatch months and M09 evidence remain unchanged;
the genuine full quality failure prevents financial certification. M20's private
components, 51 carried-in invoices, 32 invoices with multiple payments and negative
INR 100 invoice remain untouched. M21 never reconstructs unsupported dates. M22-M25
remain sample observations, M26 remains supplied scoring only, M27 has no accepted
official rows and M28 has no matching official actuals. A provisional response
is explicitly **not certified** and cannot be represented as full organizational
coverage. Pending business scopes remain blocked even on valid synthetic inputs.

### Complementary suppression and repeated queries

The supported disclosure model is deliberately restrictive: **one immutable
metric, period, partition family and source snapshot per database publication
domain**, shared by all service instances and users. A signed persistent product
prevents a restart, second instance or new key from changing that domain. M24
also binds one team. Permitted group_by must exactly equal the fixed partition
(department, team, account, client or scoring source), or be empty only for
the native company-month finance metrics. Filters may select one exact existing
partition key. Server permissions may further restrict disjoint partitions.
Values are parameterized and identifiers come only from the registry. A caller
limited to partitions cannot request a native company-wide finance product;
that restriction is checked before any database query.

There are no company totals for department products, parent totals, department
rollups of teams, exclusions, sets, ranges, demographic splits, alternative
periods, mixed-metric queries, model selectors or arbitrary SQL. Small primary
cells are withheld; the parent/overlapping surfaces needed for subtraction are
unavailable. Secondary numeric suppression is unnecessary on this restricted
surface because no protected parent is released. Repetition returns the same
authorized cells. It does not consume a query counter or rely on rate limits.
Changing source snapshots cannot silently renew the publication domain; a new
domain requires an external disclosure review and protected publication process.

This protects the supported query surface, not all possible external knowledge
or collusion across separately provisioned databases/products. Hosts must not
provision overlapping publication domains to the same audience without such a
review. This conservative limitation is intentional; broader self-service,
longitudinal reporting and cross-metric products have no approved privacy policy.

### Hosting and deployment requirements

Only the trusted application may construct services, prepare approvals, hold
keys or access DuckDB files. Session authentication, expiration/revocation,
credential storage, key rotation, file/backup ACLs, encrypted transport and
deployment isolation belong to the future hosting environment. A caller handle
is local to its service instance; hosts must validate sessions and issue fresh
handles for requests. Never expose constructors or preparation as client APIs.
Anyone with unrestricted filesystem or Python execution access can bypass these
application controls; HMAC is not database access control. There is no claim of
production readiness while the official full gate is BLOCK.
The first publication domain must be provisioned from trusted inputs. Upstream
audit consistency proves the recorded ETL/warehouse relationship; it is not an
independent attestation from an external source system. Signing does not make a
maliciously provisioned database trustworthy.

The legacy `src.dq_privacy.query_private` is now explicitly refused whenever a
PQ-04 metric catalog is installed, closing its C14-only alternate route. Its
standalone PQ-03 behavior and checks remain intact. Internal connection-taking
calculation/audit helpers remain privileged development functions and must never
be routed to report clients. No PQ-03 SQL, severity, tolerance or gate decision
logic has been weakened.

### B5 verification

`tests/test_metrics_b5.py` uses genuine synthetic source files and the unchanged
ETL, warehouse and all 14 quality checks, then exercises authorization, thresholds,
withholding, repeated attacks, integrity changes and rollback. The seed contains
29 invented employees in explicitly labeled controlled cohorts of 4/5/9/10/1,
valid payroll/attendance, 16 accepted tasks, 10 accepted predictions and two
payments against one invoice. These are test facts, not repairs to official data.
`src.verify_metric_governance.verify_governance` independently calculates M01/M22
cohorts from accepted facts and validates signed provenance, quality and rejected
query sequences. `src.verify_metrics` retains its B1-B4 independent oracle.

Evidence and exact final test counts are recorded under
`data/logs/pq04/b5_20261022/`. B6 acceptance and demonstrations remain separately
authorized work. No B6 implementation is included.

### Verified B5 final evidence - 23 October 2026

This section records the historical B5 handoff before B6 authorization. Current
M20 and manual-completion status is recorded at the top of this guide; historical
reports preserve their captured state.

The interrupted session's dedicated B5 run completed with **133 passed**, zero
failures/errors/skips, in 732.998 JUnit seconds. All eight recorded file hashes
matched on resume and all files predated that run. No prior pytest process was
still running. Historical interrupted/failed runs are excluded from final totals.

The resumed combined B1-B5 suite passed **410 tests** in 785.541 JUnit seconds;
the complete repository suite passed **735 tests** in 1,273.863 JUnit seconds.
Both exited successfully with zero failures/errors/skips and unchanged code,
SQL and tests. All 133 dedicated B5 test identities also occur in both broader
runs. The counts overlap and are not additive unique-test totals.

Fresh independent verification matched **38,386 official-copy** and **92
synthetic** calculation results with zero mismatches. M01/M22 governance
verification each passed all 11 checks and rejected six adversarial requests.
All **26 final preservation/static checks** passed, including all 30 sources,
the main database's exact bytes, 125 prior evidence files, 75 historical B5
evidence files, upstream/quality fingerprints, existing history, all 28 metric
definitions, financial exceptions and unchanged branch/HEAD/index.

Final test log/XML pairs and the before/after test manifest are in
`data/logs/pq04/b5_20261022/`. Refreshed independent results, dedicated-run
provenance and `preservation.json` are in
`data/logs/pq04/b5_20261023_resume/`. New quality runs use disposable copies;
the official gate remains **BLOCK (1 PASS / 13 FAIL)** and no official release
approval exists. At that handoff M20 was partial/unavailable; its implementation
is now completed with the official data result unavailable. M26-M28 limitations persist.

B5 enforces trusted identity, financial scope, signed full-quality provenance
and fixed reporting products with small-group and repeated-query restrictions.
Rollback and repeatability checks preserve source and quality history. B6 had
not started at that handoff; its later audit is recorded below. Official
reporting and production publication remain blocked.

## B6 final audit and power-interruption recovery - 23 October 2026

This section describes the historical B6 audit run. Its test counts and blank
manual-workbook snapshot are not current verification results or owner status.
The later M20 implementation audit and completed owner checks supersede those
status statements; the original B6 reports and JSON remain unchanged.

B6 reviewed every metric SQL definition, source mapping, reporting grain,
NULL/denominator/date behavior, contributor policy, deployment binding and
governed reporting boundary. No application-code, SQL or test change was needed.
The current API description was corrected to distinguish the closed default
call from the trusted B5 service. Historical B3/B5 reports remain unchanged.

Dedicated metric tests passed **277**; governance/privacy tests passed **133**;
the complete repository run passed **735**, all with zero failures/errors/skips.
The owner reported a power interruption after the last visible progress was
above 88%. Recovery found complete XML, recorded exit 0 and all 80 matching
implementation/test/SQL hashes. The full run finished at 09:59:26 IST and was
verified on recovery; no unnecessary rerun was started. B6 JUnit durations are
298.487 / 485.784 / 1,280.083 seconds respectively.

Independent B1/B2/B3/B4 official-copy checks passed. The all-definition B4 check
matched 38,386 official-copy results; controlled scenarios matched 92 and 118
results. Independent M04-M06 component checks matched 2,673 rows. The original
field audit matched 61,487 eligible identities across 23 warehouse tables and
297 columns, with no changed payloads. Both governance oracles passed all 11
checks and rejected six attacks each. All 11 planted issues were redetected
against preserved authorized reconciliation evidence; no answer key was opened.

All **34** final B6 preservation/static checks passed. The 30 source files,
main database, application code, all metric/DQ SQL, prior tests, quality history,
230 earlier evidence files and historical reports remain preserved. An inherited
trailing space in official `data_dictionary.csv:5` is recorded separately and
left unchanged; authored/changed text and `git diff --check` pass.

B6 reviewed all 28 metric definitions, privacy/security controls and
preservation, retaining explicit source and publication limitations.
The [full SQL audit CSV](../reports/pq04_metric_audit.csv) records every mapping
and definition hash. The [five manual worksheets](pq04_manual_verification.md)
and [Excel workbook](../evidence/pq04_b6_manual_checks.xlsx) use synthetic inputs.
Owner answers/reviewers/dates were blank at B6 recovery. The owner subsequently
completed all five checks on **2026-10-23**, now marked **VERIFIED**. Recovery
added missing Excel reference metadata in place and retained its original copy;
the completed workbook retains the five owner values and reviewer details.

B6 retained the official BLOCK (1 PASS / 13 FAIL) and created no official
release approval. Detailed execution
evidence is under `data/logs/pq04/b6_20261023/`; recovery proofs and preserved
original drafts/workbook are under `data/logs/pq04/b6_20261023_recovery/`.
No documents, evidence or disposable directories were deleted.

The verdict is **READY WITH DOCUMENTED LIMITATIONS**. Existence of 28 executable
views does not complete the official all-28 numeric-data requirement: M20
implementation is completed but its official data result is unavailable, M27
has no accepted official predictions and M28 lacks actuals.
Certified official reporting remains blocked by PQ-03 **BLOCK (1 PASS / 13 FAIL)**.
The five synthetic owner checks were completed on 2026-10-23. Business-policy
review, cleanup decisions and GitHub submission remain pending. PQ-05 is
assessed only; no dashboard was implemented.
