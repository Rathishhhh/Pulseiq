# PQ-13: Cross-Department Impact View

Implementation date: **4 November 2026**. Scope: authenticated internal review of
the supplied historical company exports. Git publication belongs to the owner.

## 1. Requirement coverage

PQ-13 adds a reusable department-month analytical product and one integrated
Streamlit page. It combines the four required feeds without transaction-to-
transaction joins, preserves official metrics and existing disclosure controls,
and supplies independent, reference, automated and browser evidence. The full
60-instruction acceptance matrix is at the end of this report. Final executed
test/browser counts and status are recorded in the evidence files linked below.

## 2. Repository investigation

The pre-edit branch was `task-13-cross-department-impact-view`; its working tree
and index were clean. No AGENTS.md was found in the workspace or its ancestor
directories. README, task playbook, data dictionary/contracts, metric dictionary,
DQ catalog, schema documentation, reporting/remediation/integrity services,
privacy services, PQ-01–PQ-12 modules and representative tests/capture scripts
were inspected before implementation. Earlier-task modules and pages were
present; no missing functional prerequisite was identified.

The stack is Python, DuckDB, Streamlit and Plotly. ETL preserves CSV/workbook
sources, quarantines rejected records, builds a star schema with historical
employee surrogate keys and produces signed corrected reporting generations.
There are 28 official SQL metrics and 14 original DQ checks. Services authenticate
callers, verify source/code receipts and freshness, and compose signed disclosure
history. Navigation is `app.py`; page-local CSS follows the existing financial
pages. Pytest, independent Decimal verification and Playwright are established
verification conventions.

## 3. Architecture and join order

```mermaid
flowchart TD
  H[reporting.fact_headcount_monthly] --> HA[pq13_headcount]
  P[reporting.fact_payroll] --> PA[pq13_payroll]
  A[reporting.fact_attendance_monthly] --> AA[pq13_attendance]
  L[reporting.fact_leave] --> LE[employee_key to historical dim_employee]
  LE --> LA[pq13_leave]
  HA --> S[Observed department-month key union]
  PA --> S
  AA --> S
  LA --> S
  S --> J[Left join each unique aggregate to spine]
  J --> V[pq13_department_month: private analytical view]
  V --> R[Authenticated service and existing release guards]
  R --> UI[One masked cube: chart, KPIs, tables, findings and export]
```

SQL is in `sql/dashboard/cross_department.sql`. `deploy(con)` installs temporary
views in the caller's connection over the read-only signed reporting database.
This is the existing PQ-11/PQ-12 pattern: it is reusable without changing the
immutable source database. Each feed has its own aggregate. The observed-key
union retains every valid source key; a left join then adds headcount, payroll,
attendance and leave in that order. A headcount-only inner join was rejected
because it could discard a future transaction-only key; joining employee-level
facts was rejected because it could multiply transactions and money.

`validate(con)` rejects duplicates, invalid date/history relationships, orphan
departments and inconsistent headcounts. It checks each aggregate and final
grain, join matches/unmatched keys, official M01–M04 agreement and additive
source-to-output totals. It does not deduplicate or change source values.

## 4. Source and grain audit

Private analytical composite key: **`(department_id, month)`**, where `month` is
the first calendar day of the month, stored as DATE. Departments retain stable
IDs D00–D10. Month-end payroll/attendance dates normalize with `date_trunc`; date
keys are checked against `reporting.dim_date`. Headcount's month-start and
month-end key conventions are explicitly checked.

| Reporting source | Rows | Native key / date | Department attribution |
| --- | ---: | --- | --- |
| `fact_headcount_monthly` | 891 | department + month_start_date | Stable source department |
| `fact_payroll` | 7,340 | employee + run; payroll_item_id | Supplied historical employee_key; fact department verified |
| `fact_attendance_monthly` | 7,339 | employee + period_end_date | Supplied historical employee_key; fact department verified |
| `fact_leave` | 3,441 | leave_request_id; start_date/end_date | Supplied employee_key to historical department |
| `dim_employee` | 1,606 | employee_key | Repeated employee IDs represent history, not duplicate people |
| `dim_date` | 2,647 | date_key | Existing calendar, including derived historical coverage |

The 891 headcount keys cover **11 departments × 81 months**, January 2020–
September 2026. Payroll and attendance each cover **198 keys = 11 × 18 months**,
April 2025–September 2026. Leave requests occur in 188 of those keys. Ten covered
keys with no requests have zero request-start leave; 693 older headcount-only
keys have unknown payroll/attendance/leave, represented as null. There are no
unexplained duplicate or transaction-only keys in this generation.

Approved leave: **3,088 requests / 7,276 recorded days**. Other statuses are
210 Rejected / 434 days, 34 Pending / 66 days and 109 Cancelled / 223 days; these
days are excluded. **158 Approved requests cross calendar months.** The complete
schema, field-level null audit and raw/warehouse/reporting row reconciliation are
in `data/logs/pq13/initial_source_schema.json`, `source_audit.json` and
`docs/evidence/pq13/manual_verification.json`. Source CSVs and original warehouse
records were preserved. Four reporting payroll records and four attendance
records remain excluded under the existing validated remediation rules.

Field-level nulls in the four reporting feeds occur only in optional metadata:
6,188 payroll `variable_pay_type` values, 34 leave `decided_on` values and 12
leave `approver_id` values. The required headcount, monetary, attendance and
leave calculation inputs have no missing values in this validated generation.

## 5. Exact formulas and decisions

| Measure | Definition / justification |
| --- | --- |
| Opening / ending headcount | Governed snapshot values, reconciled to historical employee membership and M01/M04 components |
| Average headcount | `(opening + ending) / 2`; descriptive context only |
| Hires / exits | M02 / M03 event-effective monthly counts; transfers are not hires |
| Employer cost | Sum recorded validated `employer_cost`, M09 / PQ-09 |
| Gross payroll | Sum recorded `gross_pay`, M07 / PQ-09 |
| Paid employees | Distinct validated payroll employees in each month; existing M10 denominator |
| Overtime cost | Sum recorded payroll `overtime_pay`; already included in employer cost |
| Overtime hours | Sum attendance `overtime_hours`; not interchangeable with paid payroll hours or currency |
| Overtime cost per paid employee | Overtime cost / paid employees, using approved M10 denominator |
| Approved leave days | Sum `days` where status = Approved, attributed to request start month and historical employee_key |
| Leave days per head | Approved request-start days / M01 ending headcount |
| Monthly attrition | `100 × exits / opening headcount`, official M04; minimum 10 opening employees and count privacy |
| Range attrition comparison | `100 × sum(monthly exits) / sum(monthly opening headcount)`; denominator-weighted monthly rate, not cumulative, annual or M05 rolling attrition |
| Range leave intensity | Sum approved days / sum monthly ending headcount, expressed per headcount-month |
| Range overtime intensity | Sum overtime pay / sum monthly paid employees, expressed per paid employee-month |

Leave follows the existing approved PQ-06 request-start convention. All recorded
days of cross-month requests remain in the start month. No daily consumption
records or per-day partial-day allocation are supplied; evenly spreading days
over calendar days would invent detail and alter existing disclosure atoms.
Thus this dashboard measures **approved requests starting in the month**, not
leave consumed within that calendar month. Recorded partial days are retained
without rounding (the actual approved source durations happen to be integers).
Attendance `paid_leave_days` is never added to request days.

There is no assumed hourly salary rate. Payroll supplies actual overtime amounts.
The per-head denominators are explicit: paid employees for overtime cost; ending
headcount for leave. They answer different questions and are never substituted
silently. Null/zero denominators have no rate. Summaries require every component
to be available; suppressed months are never dropped to create a partial total.
Monthly percentages are never summed or averaged without their denominators.

## 6. Final analytical output

The private view has **891 rows**, including all historical headcount keys. The
18 months with all combined-feed coverage contain employer cost
**INR 861,586,392.42**, gross payroll **INR 849,626,960.27**, recorded overtime cost
**INR 3,024,619.28**, attendance overtime **9,814.0 hours**, and approved request-
start leave **7,276 days**. These are host-side source audit totals, not a claim
that every department-level component is publicly releasable.

The dashboard defaults to **September 2026**, with ten authorized financial
groups. Its employer cost is **INR 55,519,621.87**; overtime cost is
**INR 192,996.43**. January–September employer cost is **INR 454,911,413.80** and
overtime cost **INR 1,501,107.68**. Each selection agrees with the corresponding
PQ-09 employer cost exactly. The report-ready safe table is
`docs/evidence/pq13/department_comparison.csv`; suppressed fields are blank with
explicit status reasons. The in-app download uses readable protected/missing
labels. Detailed private output is `data/logs/pq13/private_department_month.csv`.

## 7. Reference reconciliation and independence

The initial combined implementation and **16,667 independent checks** were saved
before opening the PQ-13 reference. **All 16,667 matched** over 891 rows and
11 departments. The pre-reference focused suite passed **39 tests**. The
timestamped SHA-256 seal is `data/logs/pq13/pre_reference_seal.json`; it covers
the initial code, SQL, output, comparisons and test XML. Initial evidence is
preserved and the independent command refuses to overwrite a sealed run.

Only afterward was the permitted file opened:
`E:/fobes skill 2/04_Validation_Vault/unlock_PQ-13_reference_summary_dept_month.csv`.
The vault README requires completing one's own work first; the user authorized
the post-independent PQ-13 comparison. The answer key is not imported by any
transformation, service, chart or dashboard.

**Reference results: 198 matching keys, zero reference-only keys, 693 output-only
historical keys. All 2,376 field comparisons matched; zero mismatches.** The
693 keys precede the combined-feed period and are retained deliberately.

Each of the following has 198 matches: employer cost, gross pay, overtime pay,
employees paid, overtime hours, attendance rate, ending headcount, hires, exits,
monthly attrition, cost per paid head and overtime share. Integer counts use zero
tolerance; monetary/reference-rounded cost-per-head uses half-cent tolerance;
hours use 1e-9; four-decimal attendance ratios use 0.00005; two-decimal percent
rates use 0.005000001 percentage points. Raw precision is retained. The tiny
epsilon handles binary division, not business differences.

The key has **no leave-day or leave-per-head fields**. Their official reference
comparison is unavailable, while independent source checks pass. Task metrics
and optional late-arrival fields in the reference are outside this combined
output. Summary, exact key coverage and tolerances are shareable in
`docs/evidence/pq13/reconciliation.json`; field-by-field private comparisons and
the empty discrepancy file are in `data/logs/pq13/reference_comparisons.csv` and
`reference_discrepancies.csv`. Restricted native-department reference values are
not copied into public report artifacts.

## 8. Unresolved differences

There are **zero unresolved numerical differences** among the 2,376 applicable
official comparisons. The 693 additional historical keys are explained coverage,
not unexplained unmatched transactions. Missing leave reference fields are an
explicit source limitation, not a fabricated match. Initial SQL and numerical
output did not change to match the key. Subsequent changes improved tied-rate
chart presentation, insight wording and verification coverage.

## 9. Dashboard functionality and design

`pages/10_Cross_department.py` integrates into existing navigation. Month start,
month end and fixed authorized department-group filters apply to the same masked
monthly cube used by KPI cards, chart, comparison table, monthly table, findings
and download. Empty and reversed selections have clear messages. The page shows
historical cutoff and actual verification time. Session cache entries are
rechecked against authentication, source/code receipts, freshness and signed
history on each rerun.

The preferred scatter uses overtime cost per paid employee-month on X, monthly
or weighted-monthly attrition on Y, and employer cost as bubble **area**. When
released attrition rates have no variation, a labelled categorical alternative
places departments on separate rows with overtime intensity on X and employer
cost as area; attrition remains in tooltips, including protected status. This
avoids overlaid zero-rate departments or a spurious attrition ranking. When
overtime cannot be released or a single zero-overtime point has no useful spread,
an explicit employer-cost alternative keeps the
available business data visible. There are no misleading dual axes.

Three specific default business findings (derived on every query):

1. Engineering employer cost is **INR 21,001,404.24**, **37.83%** of displayed cost.
2. Operations & IT has overtime intensity **INR 2,127.13 per paid employee-month**,
   with **INR 61,686.66** recorded overtime cost.
3. Engineering has **80.0 approved request-start leave days**, **0.479 days per
   ending-headcount month**. This is the only released leave-intensity comparison
   in the default selection, so the final narrative describes it without ranking.

The fourth finding states that all eight released default attrition comparisons
are zero and two are protected/missing. It does not call a tied department the
highest, infer protected rates or imply that overtime caused attrition. Staffing,
workload, seasonality, role mix and management differences are identified as
possible alternative explanations, not established facts or causal estimates.

Page CSS is scoped to PQ-13 and follows existing light/dark financial styling.
Cards wrap vertically on phones; tables scroll internally; hover values retain
units. A missing company leave total produces an availability-count card, not an
empty numerical card or a sum of only the released departments.

## 10. Privacy and security

The existing CompanyService is the authority. Caller authentication precedes
business reads. Local owner access requires the supported loopback launcher;
proxy headers cannot inherit owner access. Source-quality dependency checks,
signed immutable receipts and 24-hour verification freshness remain enforced.
No SSO/role matrix or production certification is invented.

The stable existing financial partition combines D00 + D10 into Other departments.
Filters cannot split it. Payroll money, paid employee denominators and salary
blocks reuse PQ-09. Attendance hours/rates and leave reuse PQ-06's complete
quantitative authorization, including complements and history. M01–M03 opening,
ending and event membership weights use the existing five-person historical
DisclosureLedger solver; M04 also requires ten opening employees and protected
numerator/denominator releases. Source ID history joins are never used in place
of employee_key attribution.

Overtime pay requires five paid employees and either zero or at least five
positive overtime contributors. Joint cent transfers between positive overtime
contributors offset earned fixed pay within each record, preserving individual
gross/net/employer cost, released role sums, aggregate fixed-pay ledger totals,
employment and attendance. This safeguard is recorded in signed reproof history,
not through an unrecognized new numeric atom family. Existing disclosure rows
are never removed or edited. New count keys use existing recognized M01–M03
policy labels so earlier reporting services continue validating that history.

No individual names, salary records, employee IDs, sensitive raw downloads,
role filters or raw native-department reference values reach this page. Source
audit detail remains in ignored host-only logs. Output tables and downloads share
the exact release masks. A protected total remains protected even when some of
its component departments are readable.

## 11. Automated tests

The pre-reference run passed 39 tests. The final focused suite includes 45 tests:
grain, independent totals, missing versus zero sources, history/cardinality,
approved and cross-month leave, partial days, overtime amounts and contributor
minima, weighted rates, null/zero denominators, malformed dates, duplicates,
bad employee keys, authentication, filter validation, safe chart fallback,
identical attrition presentation and reference tolerance/unavailable-reference
behavior. Mutation fixtures use isolated in-memory copies; protected historical
tests and source tables are unchanged. Initial deprecation warnings in new test
fixtures were removed by using DuckDB's current Arrow export method.

Final executed results: **45 focused tests passed** (63.67 seconds) and
**1,307 full-regression tests passed** (2,135.17 seconds), with **zero failures,
errors or skips** in either run. Exact counts, durations and outcomes are in
`docs/evidence/pq13/test_results.json`, `focused_tests.xml` and
`regression_tests.xml`. Full regression runs serially before browser verification
to avoid shared ledger conflicts. `pip check` reported no broken requirements.
`git diff --check` is included in the final preservation handoff. An initial
attempt ran before a new SQL receipt was built and produced 25 passes / 7 setup
errors; that result is retained in `data/logs/pq13/initial_focused.log` and is not
reported as a pass.

Chronology: 39 tests passed before reference access; the first final-focused run
passed 43 tests; the full regression then passed 1,307 tests. Subsequent browser
review found a presentation defect in zero-axis bubble clipping. After the
chart-only padding/theme/fallback changes and two additional tests, the focused
suite was rerun and passed all 45 tests, and both corrected browser runs passed.
The full regression was not rerun after those presentation changes. SQL,
aggregation, release formulas and all independent/reference numerical outputs
were unchanged. The earlier 43-test XML is preserved in
`data/logs/pq13/focused_before_visual.xml`.

## 12. Independent manual checks

The independent oracle loops through source records using Python/Decimal,
aggregates each feed separately, joins by stable key and checks every output
field. Payroll money is additionally recomputed from original CSV records after
the existing four exclusions. Approved leave joins the historical employee key.
Ratios are recalculated from source components; tolerances are explicit.

Additional direct source SQL uses separate scalar aggregates for payroll,
attendance and approved leave against selected snapshots. Cases include normal
Engineering September, high-cost Engineering September, Customer Support June,
Sales March, the highest raw combined-period attrition key, a protected small
group, and headcount-only history. Shareable key/outcome evidence is
`docs/evidence/pq13/manual_verification.json`; restricted values remain in
`data/logs/pq13/manual_source_checks.json`. Zero denominators and partial days
are additionally verified through isolated tests rather than inventing source
records. No reference amounts determine the oracle.

The additional source SQL certificate passed **66 comparisons across six
representative department-months**, with zero mismatches. Raw → warehouse →
reporting row counts are 891 → 891 → 891 for headcount, 7,344 → 7,344 → 7,340
for payroll, 7,343 → 7,343 → 7,339 for attendance and 3,441 → 3,441 → 3,441 for
leave. The four-record payroll and attendance exclusions reconcile exactly.

## 13. Browser and responsive verification

Reproducible browser checks are in `scripts/capture_pq13.py`. It exercises actual
Chrome via Playwright at 1440px desktop and 390px mobile under explicitly launched
light/dark themes. It compares rendered KPI and Plotly values with authorized
evidence, triggers real hover, checks department and range filters, empty
selection, download rows/values, protected values, proxy authentication, console/
page errors, metric/document overflow, tick clipping and text contrast. Results
are in each theme's `browser_checks.json`. Only executed results are acceptance
evidence; a script existing is not proof that it ran.

Both completed corrected runs **passed**: default desktop, January–September
range, Engineering selection, default phone, rendered grid values, three
filtered downloads and proxy authentication withholding. Download row counts
were **10 / 90 / 1** for default / range / Engineering. Both runs recorded **zero
browser errors**, no document/metric overflow and no clipped tick labels. Measured
minimum text contrast was **8.626:1 light** and **11.773:1 dark**. Full page and
chart screenshots were visually inspected on desktop and phone in both themes.
All temporary verification servers were stopped; ports 8534 and 8535 were
confirmed closed. Shared theme configuration and owner credentials were preserved.

## 14. Screenshots and evidence

| Evidence | Path |
| --- | --- |
| Initial independent calculations and hashes | `data/logs/pq13/independent.json`, `pre_reference_seal.json` |
| All private numerical checks / output | `data/logs/pq13/independent_checks.csv`, `private_department_month.csv` |
| Public independent summary | `docs/evidence/pq13/verification.json` |
| Safe monthly department table and findings | `docs/evidence/pq13/department_comparison.csv`, `authorized_summary.json` |
| Official comparison counts and key coverage | `docs/evidence/pq13/reconciliation.json` |
| Private exact reference comparisons | `data/logs/pq13/reference_comparisons.csv`, `reference_discrepancies.csv` |
| Source SQL and source-count audit certificate | `docs/evidence/pq13/manual_verification.json` |
| Tests | `docs/evidence/pq13/test_results.json`, `focused_tests.xml`, `regression_tests.xml` |
| Light / dark desktop, phone, range, department | `docs/evidence/pq13/light/`, `docs/evidence/pq13/dark/` |
| Protection / retained history certificate | `docs/evidence/pq13/preservation.json` |
| Exact Git changed/added file inventory | `docs/evidence/pq13/changed_files.json` |

## 15. Exact changed and added files

Existing tracked files changed: **`app.py`** (one navigation entry) and
**`README.md`** (scoped PQ-13 documentation). No existing calculations, SQL,
source data, protected tests, CSS, secrets or dashboards were modified.

New implementation: `sql/dashboard/cross_department.sql`,
`src/cross_department_metrics.py`, `src/cross_department_reporting.py`,
`src/cross_department_charts.py`, `pages/10_Cross_department.py`.

New verification: `tests/test_cross_department.py`, `scripts/inspect_pq13.py`,
`scripts/verify_pq13.py`, `scripts/reconcile_pq13.py`, `scripts/capture_pq13.py`.

New documentation: this file and the exact evidence inventory in
`docs/evidence/pq13/files.json`. Every changed/added Git path is listed in
`docs/evidence/pq13/changed_files.json`. Ignored local runtime artifacts are under
`data/logs/pq13/`. The standard reporting refresh created new signed generations
and activated the current pointer. The old PQ-10 additive database/receipt were
copied to `data/logs/pq13/before/` before rebuilding them for the new reporting
generation; all historical generation bytes, source files, owner credentials,
Git index and prior disclosure rows remain preserved.

## 16. Problems and root causes

1. **Stale reporting verification:** the prior generation was older than 24 hours.
   The supported remediation command generated fresh signed evidence; no
   timestamps were edited and prior generations remained intact.
2. **New SQL invalidates old code receipts:** existing integrity covers every SQL
   file. An early test correctly failed closed before the new SQL was included
   in a fresh signed generation. Rebuilding through the supported workflow fixed
   the dependency; historical receipts were not resealed or rewritten.
3. **Different source coverage:** 81 headcount months versus 18 combined months.
   The observed-key spine preserves history with null financial/activity measures.
4. **Protected numeric measures:** the existing privacy controls intentionally
   withhold some hours, leave and counts. The implementation reuses those masks,
   explains them and still displays authorized cost and department comparisons.
5. **Identical released attrition:** plotting all zero rates on a numeric Y axis
   hid departments behind one another. The categorical bubble alternative keeps
   every eligible department identifiable without altering values.
6. **No leave columns in the key:** independent source verification is retained;
   official leave reconciliation is explicitly unavailable.
7. **Zero-overtime bubbles clipped at the boundary:** actual screenshot review
   found half-circles at X = 0. Explicit padding now preserves complete marker
   areas, while ticks remain nonnegative and units are unchanged. Chart text
   follows the active theme. A single zero-overtime point uses the cost-bar
   alternative. Two focused tests cover these presentation cases; all numerical
   calculations and the independent SQL remain unchanged.
8. **Browser-helper and hot-reload issues:** the CSV export fallback needed a
   JavaScript wrapper returning no function value. Streamlit also retained an
   older imported chart signature during development; restarting only the
   temporary verification server resolved it. Failed/interrupted browser logs
   are retained, and only completed corrected runs count as acceptance evidence.

## 17. Limitations and assumptions

This is historical authenticated internal review, not a production launch or
current workforce feed. The unrelated current-AI quality gate remains BLOCK;
refreshing source verification does not redate predictions. Production SSO,
external access approvals and scheduled refresh are outside PQ-13.

Leave is request-start based; actual daily consumption and a defensible split of
cross-month partial days are unavailable. Zero request activity in ten covered
department-months follows the existing complete-export/PQ-06 convention; it is
not applied to uncovered historical months. No hourly rate or causal overtime-
attrition effect is estimated. Monetary totals and person-month intensities
describe the selected population, not size-adjusted productivity or efficiency.

Suppression reduces some attrition/leave comparisons and may withhold whole
period totals. A reference match does not authorize publishing restricted
native-department values. Protected results and missing reference fields are
documented source/privacy boundaries, not fabricated successful comparisons.

## 18. Completion status and owner handoff

**PQ-13 is complete within the documented authenticated historical internal-review
scope.** Numerical, focused/full-regression, corrected browser and preservation
checks pass. The absent official leave reference, existing disclosure restrictions
and global AI/production limitations remain explicit. All files remain unstaged and uncommitted; no fetch, pull,
branch change, commit, push, PR creation, merge or publication was performed.

Suggested conventional commit:
`feat(pq13): add governed cross-department impact analytics`

Suggested PR title: **Add governed cross-department impact comparison**

Suggested PR description:

> Adds a reusable department-month model and authenticated Streamlit comparison
> of headcount, validated payroll, attendance overtime and approved request-start
> leave. Independent source aggregation prevents join inflation; monthly ratios
> retain official denominators and existing disclosure history. Includes a
> legible bubble alternative for identical released attrition, consistent filters
> and safe downloads, independent/reference reconciliation and desktop/mobile
> theme evidence. Preserves prior dashboards, original sources and historical
> evidence. Leave has no official reference columns; existing global AI quality
> and production-access limitations remain.

Owner reproduction (PowerShell from repository root; refresh only when required):

```powershell
.venv\Scripts\python.exe -m src.reporting_remediation --pq06-corrections
.venv\Scripts\python.exe -m src.budget_warehouse
.venv\Scripts\python.exe -u -m pytest tests/test_cross_department.py -q
.venv\Scripts\python.exe -u -m pytest -q
.venv\Scripts\python.exe scripts/verify_pq13.py releases
.venv\Scripts\python.exe scripts/verify_pq13.py manual
.venv\Scripts\python.exe scripts/reconcile_pq13.py --reference "E:\fobes skill 2\04_Validation_Vault\unlock_PQ-13_reference_summary_dept_month.csv"
.venv\Scripts\python.exe -m src.local_dashboard --port 8534 --reuse-credential
# A second terminal, after tests and ledger operations finish:
.venv\Scripts\python.exe -u scripts/capture_pq13.py --url http://127.0.0.1:8534 --theme light
git diff --check
git status --short --branch
```

`scripts/verify_pq13.py independent` is for a fresh pre-reference audit; it refuses
to overwrite this run's sealed initial evidence. Reviewers should use a separate
checkout/evidence directory for a new independent exercise. Existing results
remain available for exact review. To reproduce dark screenshots, launch the
same local startup on another available port with process-local
`STREAMLIT_THEME_BASE=dark`, `STREAMLIT_THEME_BACKGROUND_COLOR=#0E1117`,
`STREAMLIT_THEME_SECONDARY_BACKGROUND_COLOR=#262730`,
`STREAMLIT_THEME_TEXT_COLOR=#FAFAFA`; pass that port and `--theme dark` to capture.
Do not change shared config, expose the launcher or rotate credentials during
acceptance. Stop temporary servers after review.

## Requirement-by-requirement acceptance

PASS means verified within the explicitly documented internal/historical scope.
Source limitations are stated in the evidence column; no missing official value
is counted as a successful numerical match. The final machine-readable status
matrix is `docs/evidence/pq13/acceptance.json`.

| # | Status | Evidence / reason |
| --- | --- | --- |
| 01 | PASS | Engineering, analytics, audit and design work recorded in sections 2–16 |
| 02 | PASS | Four-feed view and integrated page |
| 03 | PASS | Numerical, regression, privacy and actual browser evidence |
| 04 | PASS | Repository/spec/schema/metric investigation, section 2 |
| 05 | PASS | Clean branch baseline; earlier modules present |
| 06 | PASS | DuckDB TEMP views, existing services/navigation/styles |
| 07 | PASS | Only app.py and README existing files changed |
| 08 | PASS | Read-only Git inspection; zero staged files |
| 09 | PASS | Preservation certificate and retained source/private hashes |
| 10 | PASS | Source schemas, counts, keys, null audit and coverage |
| 11 | PASS | M01–M04, M07/M09/M10/M11 and PQ-06 reused |
| 12 | PASS | 891 unique department_id + month keys |
| 13 | PASS | Month normalization and dim_date validation tests |
| 14 | PASS | employee_key joins and effective-history checks |
| 15 | PASS | Independent per-feed SQL aggregates |
| 16 | PASS | Opening/end/average headcount, hires/exits; duplicate rejection |
| 17 | PASS | Existing reporting exclusions and PQ-09 releases |
| 18 | PASS | Attendance overtime hours separate from monetary overtime |
| 19 | PASS | Approved recorded days; documented existing request-start allocation |
| 20 | PASS | Recorded overtime_pay; no hourly rate assumption or double count |
| 21 | PASS | Ending headcount denominator; null/zero handling |
| 22 | PASS | Official M04 and explicitly weighted monthly range rate |
| 23 | PASS | Ratio-of-components tests |
| 24 | PASS | 693 missing-history rows remain null; covered zero activity distinct |
| 25 | PASS | Observed union spine and unmatched-key audit |
| 26 | PASS | Unique aggregate left joins, no silent key loss |
| 27 | PASS | Join matches/unmatched counts and additive invariants |
| 28 | PASS | Reusable readable SQL and documented lineage |
| 29 | PASS | Immutable pre-reference seal, 16,667 checks and 39 tests |
| 30 | PASS | Authorized key opened after independent evidence |
| 31 | PASS | 2,376 comparisons, exact keys and tolerances; leave absent from key |
| 32 | PASS | Zero material numerical discrepancies to investigate |
| 33 | PASS | No forced totals; empty numerical discrepancy file; explained coverage |
| 34 | PASS | Existing app.py navigation entry |
| 35 | PASS | One interactive cost/overtime/attrition comparison |
| 36 | PASS | Area encoding, explicit units and identical-rate alternative |
| 37 | PASS | Combined monthly table with headcounts, cost, hours, leave, exits/rates |
| 38 | PASS | One selected cube for all components and download |
| 39 | PASS | KPI/availability summary, cutoff, verification time and precise units |
| 40 | PASS | Page-scoped styling; 1440px/390px light/dark browser evidence |
| 41 | PASS | One chart; no empty fabricated metric cards or dual axes |
| 42 | PASS | Four specific default numerical findings |
| 43 | PASS | Explicit correlation/causation statement and alternatives |
| 44 | PASS | Existing auth, minima, complements and signed history retained |
| 45 | PASS | Useful default costs, department comparison and safe leave intensity |
| 46 | PASS | 45 focused tests and source mutation/presentation cases |
| 47 | PASS | 16,667 independent checks plus 66 representative source SQL comparisons |
| 48 | PASS | 45 final focused and 1,307 prior-to-visual-fix regression tests passed; exact chronology in section 11 |
| 49 | PASS | Both corrected Chrome runs passed all nine recorded checks |
| 50 | PASS | Twelve screenshots captured; representative desktop/phone/theme views inspected |
| 51 | PASS | Scoped README and this task report |
| 52 | PASS | Safe table, reconciliation, source checks, screenshots and completed regression |
| 53 | PASS | Reusable model; beginner explanations in sections 3, 5 and 10 |
| 54 | PASS | Numbered 18-part report |
| 55 | PASS | Facts, limitations, assumptions and unestimated causal claims distinguished |
| 56 | PASS | Exact counts, numerical evidence and file inventory |
| 57 | PASS | This 60-item matrix and machine-readable acceptance |
| 58 | PASS | Unstaged/uncommitted; suggested commit/PR and owner commands |
| 59 | PASS | Implementation, debugging, numerical, browser, test and preservation work completed |
| 60 | PASS | Useful governed reporting with completed evidence and explicit source/privacy limits |

## Final quality review — 4 November 2026

This targeted pass addresses the owner's five review concerns. The original
implementation report, test chronology, XML, numerical reconciliation and
screenshots above are historical evidence and remain preserved. This section
records subsequent work separately. **Final assessment: PASS for this targeted
dashboard quality review**, supported by the separate certificates below.

### Owner-reported verification, separate provenance

The owner reported **45 focused tests passed in 65.63 seconds** and **1,309 full
regression tests passed in 2,167.58 seconds**, with zero pytest failures. These
results were supplied in the quality-review request received on 4 November 2026;
the exact execution timestamp and XML were not supplied. They are **owner-reported
results**, not contents of the earlier Codex XML and not independently re-executed
results of this polishing pass. The separate provenance record is
`docs/evidence/pq13/quality_review/owner_verification.json`. The earlier Codex
39/43/45-focused and 1,307-regression chronology remains unchanged.

### Root causes and scoped corrections

1. **Mobile filter:** the default Streamlit multi-select caps its selected-chip
   area, cutting chips at the boundary on a 390px viewport. Its current React Aria
   chips use `data-tag`, rather than the older BaseWeb selectors. On phones, the same
   authorized widget now presents an input plus a compact selected-count summary
   and an expandable, fully wrapped list of every selected department. Selection
   state, group IDs, defaults and callbacks stay in the original widget. Desktop
   chips retain their original presentation. All labels are HTML-escaped.
2. **Single-department chart:** a single category inherited the 460px chart height
   and Plotly's automatic bar thickness. The cost fallback now uses an explicit
   narrow bar, a 200px height and a labelled exact employer cost. Existing hover
   masks, currency, overtime and attrition values are retained. The categorical
   bubble comparison for multiple departments with identical released rates is
   unchanged.
3. **Narratives:** `max()` selected a nominal winner even from one released value,
   tied values or all-zero overtime. Single observations now receive factual
   descriptions, complete/partial ties are explicit, all-zero activity is not
   framed as exceptional performance, and protected data is never called zero.
   A single released candidate among protected departments also receives no
   ranking. Correlation-versus-causation safeguards remain on the page.
4. **Leave availability:** the original card's label conflated available leave
   days with available **per-head intensities**. In September, Engineering's 80
   approved days and ending headcount are authorized, giving 1/10 intensities.
   Nine other group totals are withheld by the existing PQ-06 category/complement
   protections. In January–September, Engineering's **1,211 approved days remain
   authorized**, but its April and July ending-headcount denominators are
   protected; its period intensity is therefore unavailable. This produces 0/10
   intensities without implying that no leave days can be reported.

   The established leave rule requires at least five positive contributors plus
   integer uncertainty (not a sum forcing every contribution to one), and a safe
   complementary partition for each leave-type/month. Longer ranges retain all
   monthly restrictions. PQ-13 also requires complete released ending-headcount
   components for a per-head result. **Conclusion: established privacy suppression
   is legitimate (A), and the range count also reflects protected denominator
   availability (C); no new unnecessarily restrictive privacy rule (B) was found.**
   The misleading availability label was a presentation issue. It now explicitly
   says intensity, separately counts authorized day totals, explains the
   denominator restriction and offers the existing authorized leave values in a
   compact availability table. Engineering's already released period total can
   also appear in the narrative. No protected denominator is recovered, no pooled
   remainder is split, and no alternative denominator is substituted.
5. **Documentation:** the owner's later runs are recorded separately. New tests,
   screenshots and certificates use `docs/evidence/pq13/quality_review/`; ignored
   diagnostics use `data/logs/pq13_quality_review/`. Original artifacts are not
   overwritten or regenerated.

### Verification and numerical preservation

The quality pass compares all 891 private analytical rows, every field, and the
existing default/range/Engineering monthly tables, comparisons, totals, masks
and reconciliation objects against the pre-edit baseline. Only narrative text
and presentation may change. Tests cover single-candidate wording, zero versus
unavailable overtime, complete/partial ties, known leave days with a protected
denominator, and the slim-bar geometry. Actual browser scenarios add mobile
default/range/Engineering selections, expanded selected-name inspection, tag
clipping checks and filtered downloads in both themes.

The first polishing-pass focused run passed **52 tests in 63.62 seconds**. After
the final wording and mobile-selector corrections, the final focused run passed
**52 tests in 115.22 seconds**; the complete project regression then passed
**1,316 tests in 2,453.71 seconds (40 minutes 53 seconds)**. Both final XML files
report **zero failures, errors and skipped tests**. These are new Codex runs,
separate from the owner's reported 45/1,309 runs and the original Codex evidence.

Actual Chrome browser checks passed all **12 scenarios**: default September,
January–September, and single Engineering selections at **1440px desktop and
390px mobile**, in both explicitly configured light and dark themes. The new
evidence includes **16 screenshots**. Checks cover selected names/counts, compact
filter height, hidden mobile chips, desktop chips retained, chart geometry and
axes, genuine hover rendering, exact KPIs, date/department filters, rendered
monthly and leave-table exports, 10/90/1-row filtered monthly downloads,
table presentation without page overflow, and withheld proxy-style
authentication. There were **zero browser errors**, no checked clipped axis
labels or overflowing metrics/selection names, and checked text contrast was
at least 4.5:1. The light/dark mobile filter and slim Engineering bar screenshots
were also visually inspected. Final browser certificates are
[`light/browser_checks.json`](evidence/pq13/quality_review/light/browser_checks.json)
and [`dark/browser_checks.json`](evidence/pq13/quality_review/dark/browser_checks.json).

The final preservation audit passed: **all 891 rows across all 35 analytical
columns are identical**, and all **12 authorized objects** (monthly tables,
department comparisons, totals and reconciliation, across three selections)
retain exactly the earlier values and masks. The **367-file pre-edit inventory**
differs only in the six scoped files listed below; **96 protected private files**
and all **4,982 pre-existing disclosure-history rows** remain intact. The final
application/test/capture hashes still match the source frozen for the final
tests. The original independent and answer-key evidence remains byte-for-byte
unchanged; it was not recreated for this display/narrative pass.

`pip check` found no broken requirements, and `git diff --check` passed.
Both temporary verification servers were stopped. The branch remains
`task-13-cross-department-impact-view`; all changes remain unstaged and
uncommitted. No commit, push, merge, reset or branch switch was executed.

The machine-readable result is
[`quality_review/acceptance.json`](evidence/pq13/quality_review/acceptance.json),
with exact new artifact paths/hashes in
[`artifact_manifest.json`](evidence/pq13/quality_review/artifact_manifest.json).
Supporting records include `preservation.json`, `leave_investigation.json`,
`owner_verification.json`, `focused_tests_final.xml` and `regression_tests.xml`
in that same new directory. Only this targeted review is assessed **PASS**:
established privacy suppression, the current AI quality restriction, absent
official leave-reference fields and the request-start leave convention remain
unchanged. No protected value was reconstructed or substituted.

### Review scope and verification provenance

This pass changes these six existing files; the other uncommitted PQ-13 files
were present before this review and are preserved against its baseline:

| File | Scoped change |
|---|---|
| `pages/10_Cross_department.py` | Mobile selection summary, explicit leave-intensity label and existing authorized leave context |
| `src/cross_department_charts.py` | Slim single-department cost bar with exact value |
| `src/cross_department_metrics.py` | Authorized-only factual, tie-aware narrative generation |
| `tests/test_cross_department.py` | Seven additional narrative cases and fallback geometry assertions |
| `scripts/capture_pq13.py` | Separate review evidence, actual chip checks, mobile selections and leave-table exports |
| `docs/pq13_cross_department.md` | This appended review and separate verification chronology |

New public artifacts are confined to `docs/evidence/pq13/quality_review/`.
Task-local diagnostics and before/after snapshots are ignored under
`data/logs/pq13_quality_review/`. No source SQL, financial calculation, disclosure
rule, reporting service, unrelated test, or historical evidence file is changed by
this pass.

Exploratory browser attempts exposed a server timeout, a module reload during
an intervening wording edit that invalidated a cached authority object, and an
obsolete chip selector. Those attempts are not counted as successful checks.
Their diagnostics remain separate from the completed final browser certificates.
Final captures use a fresh server with file watching disabled and close each
browser page before the next session. The final application source is frozen
for the completed browser checks and subsequent focused/full pytest runs.

## Final independent audit — 4 November 2026

This audit independently inspected the original PQ-13 playbook and 60-item
request, current source data, the original read-only reference, implementation,
staged blobs, earlier certificates and actual browser behavior. Earlier reports
were treated as claims to verify. The new machine-readable receipt is
[`independent_audit/verification.json`](evidence/pq13/independent_audit/verification.json);
the newly executed test XML is
[`independent_audit/tests.xml`](evidence/pq13/independent_audit/tests.xml).
Restricted diagnostic rows remain in ignored
`data/logs/pq13_independent_audit_20261104/`, not in publication artifacts.

### 1. Executive audit verdict

**READY TO COMMIT**, after the owner reviews and manually stages the two updated
documentation files and the two new audit receipts. No application defect,
required feature omission, CRITICAL issue or MAJOR issue was found. Two MINOR
documentation inconsistencies were corrected. No formula, application code,
source record, privacy rule or historical evidence artifact was changed.
This is readiness for the documented internal historical analytics scope, not
production certification or evidence that a commit/PR has occurred.

### 2. Original requirements versus implementation

The original playbook asks for headcount/payroll/attendance/leave joined at
department-month grain, overtime cost, leave days per head, reference comparison
with explained differences, and a department cost/attrition comparison chart.
These deliverables exist in the temporary SQL product, authenticated service and
integrated page. The extended request's filters, weighted ratios, three default
numeric insights, source checks, privacy, exports and responsive themes also
exist. The existing 60-row acceptance matrix remains the detailed mapping;
this audit independently checked its numerical, structural and UI claims.
Lateness and productivity measures are not additional Core deliverables.

### 3. Original reference schema and coverage

The original CSV has **198 unique department-month records, 11 departments,
18 months (April 2025–September 2026), and 19 columns**. The key is
`department_id + month`; there are no duplicate keys or duplicate records.
All covered keys are present in the analytical output. All required comparison
fields are non-null. Each of the four task fields has **36 nulls**, consistently
representing department-months without task records; late arrivals has none.

CSV has no intrinsic SQL column types. Independent DuckDB inference yields
VARCHAR department ID; DATE month; BIGINT employees-paid, late-arrival,
headcount, hire and exit counts; DOUBLE monetary/rate/hour fields and nullable
task fields. Non-null task counts and story-point totals are integer-valued
despite floating CSV serialization. Comparisons use Decimal parsing rather
than relying on inferred floating-point equality. Exact inferred schema,
column order, null counts and reference digest are in the new receipt.
No native-department reference value records were copied into public artifacts.

### 4. Required reconciliation reproduced

All **2,376 comparisons = 12 fields × 198 keys match**, with **zero discrepancies
beyond documented precision tolerances**. Each field has 198 matches: employer
cost, gross pay, overtime pay, employees paid, overtime hours, attendance rate,
ending headcount, hires, exits, monthly attrition, cost per paid employee and
overtime share. Counts require exact equality; currency uses 0.005 INR; hours
1e-9; attendance ratios 0.00005; rounded rate/cost-per-head comparisons use
0.005000001 in their stated units. These reproduce the earlier method without
changing calculations to match the key.

The analytical view has **891 unique keys**. The additional **693** are exactly
the January 2020–March 2025 headcount-only history; financial, attendance and
leave measures are null there. They are neither duplicate joins nor fabricated
zero-activity records. There are no reference-only keys.

### 5. Additional reference-field assessment

| Reference field | Relevance / existing governed definition | Independent result | Requirement gap? |
|---|---|---|---|
| `late_arrivals` | Optional attendance context; numerator of PQ-06 M14 | All 198 source sums match exactly | No; overtime supplies the required attendance feed |
| `tasks` | Optional PQ-08 context; eligible-task denominator of M22 | Original CSV: 198 matches; validated reporting: 179 matches / 19 explained differences | No |
| `tasks_done` | PQ-08 M22 numerator | Original CSV: 198 matches; validated reporting: 179 matches / 19 explained differences | No |
| `story_points_done` | PQ-08 M24, with team-specific estimation units | Original CSV: 198 matches; validated reporting: 179 matches / 19 explained differences | No; cross-team velocity ranking would be inappropriate |
| `task_completion_rate_pct` | PQ-08 M22 ratio, with explicit population and period | Original CSV: 198 matches; validated reporting: 185 matches / 13 differences beyond reference precision | No |

The task reference empirically matches **sprint-start calendar month**, excludes
Cancelled tasks, and rounds completion percentages to **one decimal place**
(0.050000001 percentage-point comparison tolerance). All **792 task comparisons**
against the original CSV match; 144 are matched null/absence pairs, and 648
compare numeric values. This diagnoses reference lineage; it does not replace
the governed team/sprint views or add task metrics to PQ-13.

Validated reporting correctly excludes **20 Done tasks** quarantined by PQ-01:
**8 lack completion dates and 12 complete before their start dates**. They affect
19 department-months. Every count and story-point difference equals those
quarantined contributions exactly; recomputing the completion ratio explains
the rate differences, with six affected rates still within rounding tolerance.
There is no remaining unexplained task difference. Reintroducing invalid rows
to force the reporting feed to match the raw task reference would be wrong.
The initial sprint-end diagnostic did not match; it was superseded by this
source-backed start-month/population/precision investigation, not counted as a
successful reconciliation. These optional exclusions are documented rather
than turned into new dashboard features.

### 6. Four-source join integrity

| Source | Raw | Warehouse | Validated reporting | Analytical keys |
|---|---:|---:|---:|---:|
| Headcount | 891 | 891 | 891 | 891 |
| Payroll | 7,344 | 7,344 | 7,340 | 198 |
| Attendance | 7,343 | 7,343 | 7,339 | 198 |
| Leave | 3,441 | 3,441 | 3,441 | 188 request-bearing keys |

Each feed is independently aggregated before joining the observed-key union.
Existing 25 invariants and additional native-key, identity, leave-calendar,
payroll-component and complete historical-membership checks all pass.
Employee_key joins preserve historical department assignment; all 891 opening,
ending, hire and exit counts agree with effective-dated employee membership.
Dates normalize to month starts; source date keys retain month-end or request
date semantics. There is no many-to-many multiplication, missing valid source
key, orphan identity, duplicated native/business key or inflated additive total.
Ten attendance-covered keys without leave requests correctly contain zero leave;
the older 693 keys remain unknown. Independent checks total **19,602** against
reporting source records and **2,079** against the original CSVs after the four
approved payroll and four attendance exclusions, all passing.

### 7. Metric formulas verified

Opening and ending headcounts use governed snapshots and effective-dated
membership; average headcount is `(opening + ending) / 2`, used only as context.
M07 gross pay and M09 employer cost reuse validated PQ-09 releases. Source
arithmetic confirms gross = earned fixed + recorded overtime + variable pay,
and employer cost = gross + employer PF + employer ESI, with zero violations.
Overtime pay is therefore already inside employer cost and is never added again.
Overtime hours remain the independent attendance measure; overtime intensity
divides recorded overtime pay by verified distinct paid employees.

Leave sums Approved source requests only, using the historical employee_key and
request-start month. All 158 cross-month Approved requests retain their recorded
days in that month; attendance paid-leave days are not added. Ending headcount
is the denominator. The approved population is 3,088 requests; independent CSV
and reporting checks agree. The reference has no leave fields, so no official
leave match is claimed. M04 is `100 × exits / opening headcount`, with null for
zero/missing denominators and the established release minimum. Ranges use ratios
of summed components, not averaged monthly percentages. Any protected required
month keeps its dependent total/rate unavailable.

### 8. Dashboard completeness and business usability

Navigation, date and fixed-group filters, KPI cards, monthly and range tables,
interpretation, definitions, leave context and authorized CSV export are present.
The chart uses overtime INR per paid employee-month on X, attrition percentage
on Y and employer cost as bubble area where meaningful. Identical released
attrition uses a clearly labelled categorical alternative; the Engineering-only
zero-overtime selection uses the slim 200px cost fallback with an exact value.
Units, period, source cutoff, masking and monthly-versus-range rates are explained.
The default has more than three numerical findings, supported by actual data.
Single observations are factual, ties are explicit, and causation is not asserted.
Current browser results are recorded in section 15 below.

### 9. Privacy and authentication

Five fresh unauthorized/invalid request probes fail closed, including absent
authentication, native D00 and D10 selection, invalid month-day and reversed
period. All **15 comparison objects** across default, January–September and
Engineering (monthly, comparison, totals, reconciliation and findings) match the
quality-review baseline exactly. Ten fixed financial groups, the D00+D10 pool,
minimum contributor rules, signed receipts and historical inference guard remain.
No source or restricted numerical record is returned to the browser/export.

Leave suppression remains legitimate: September has 1/10 intensities;
January–September has 0/10 despite Engineering's already authorized 1,211 days,
because April and July ending-headcount components are protected. Existing
PQ-06 quantitative/category/complement rules remain intact. No protected value,
complement, denominator or historical release was reconstructed or substituted.

### 10. Staged-file publication safety

All **53 staged evidence files** were read from Git blobs and inspected:
**19 JSON, 5 XML, 1 CSV and 28 PNG**, totalling **4,769,122 bytes**; the largest
file is **282,038 bytes**. JSON/CSV/XML contents were parsed, including all test
parameter names; all 28 images were decoded and visually inspected. Known host
credentials and their base64 representation, source employee IDs, employee-level
records, native restricted financial records, private-key/JWT patterns and paths
were checked without printing secret values. No unsafe artifact was found.

The sole absolute-path occurrence is the original validation-vault filename in
`reconciliation.json`, necessary provenance, not a user-profile or credential
path. Native department/date keys in historical audit certificates contain no
restricted numeric records. No exact duplicate artifacts exist. Earlier
screenshots, findings and Git-status snapshots are historical evidence; they
remain useful and are not presented as current layout/status. Current polished
screenshots are under `quality_review/`. No historical artifact was deleted,
sanitized in place, overwritten or re-staged.

### 11. Issues and severity

| ID | Severity | Finding | Resolution |
|---|---|---|---|
| AUD-01 | MINOR | README still ended with the earlier pre-polish regression status | Added the later 52/1,316 verification and new independent-audit context while retaining chronology |
| AUD-02 | MINOR | Main report called the lone released default leave intensity the highest | Changed the report to the factual observation used by the final dashboard |
| AUD-03 | INFORMATIONAL | Optional task reference includes 20 validly quarantined records and has distinct month/rounding semantics | Fully explained from the original CSV; no implementation or source change |
| AUD-04 | INFORMATIONAL | Legitimate privacy suppression, absent leave reference and global AI restriction remain | Preserved and documented |
| AUD-05 | INFORMATIONAL | Historical artifacts describe earlier layouts/results/index states | Preserved as history; newest audit distinguishes current verification |

No CRITICAL or MAJOR issue remains. No numerical formula or application defect
was discovered, and no mandatory feature extension is justified.

### 12. Exact fixes and verification

AUD-01 arose because the append-only quality-review report was updated after the
README's earlier verification paragraph. The README now distinguishes the
initial 45/1,307 checkpoint from the later 52/1,316 result and this audit. AUD-02
was a stale descriptive sentence left behind after narrative correction. Its
wording now agrees with the live finding. Both fixes were verified against the
actual XML, frozen application hashes and current authorized response. This
audit section documents the reference-field investigation and evidence review.
No application test was changed to mask a defect.

### 13. Files modified and owner staging action

Only **README.md** and **docs/pq13_cross_department.md** differ from the audit's
393-file working-tree baseline. Both were already staged; their corrected
working-tree versions **must be staged again by the owner**. New, unstaged files
are `docs/evidence/pq13/independent_audit/verification.json` and `tests.xml`.
The temporary verification scripts, restricted calculations, downloads and new
browser captures stay in the ignored audit directory. All application/SQL/test
files remain byte-for-byte unchanged. Prior quality-review hashes continue to
bind the earlier report version; that staged version was verified before this
new documentation extension, and the old manifest was not rewritten.

### 14. Automated test results and chronology

New independent run:

```powershell
.venv\Scripts\python.exe -u -m pytest tests/test_cross_department.py tests/test_attendance_privacy.py -q --junitxml=data/logs/pq13_independent_audit_20261104/tests.xml
```

**63 passed in 68.49 seconds: 52 PQ-13 and 11 privacy tests; zero failures,
errors or skips.** Coverage includes source mutation rejection, key uniqueness,
history, zero/null handling, ratios, geometry, single/tied narratives, contributor
witnesses, solver failure and historical disclosure refusal.

The quality-review XML was independently parsed and its hashes checked:
**52 focused tests in 115.22 seconds and 1,316 full-regression tests in 2,453.71
seconds** passed against the unchanged application code. These are historical
results, not newly rerun full regression in this audit. No application code was
changed, so the 40-minute suite was not redundantly rerun. The owner's 45/1,309
results remain separately owner-reported; no owner XML or exact execution time
was supplied. The original earlier 39/43/45 and 1,307 chronology remains intact.

### 15. Browser verification

Fresh Chrome verification passed all **12 scenarios**: default September, January?September and Engineering-only selections at **1440px desktop / 390px mobile**, in both explicitly configured light and dark themes. There were **zero browser errors**. Checks verified KPI values, date/department consistency, selected-name summaries and chip visibility, slim-bar geometry, chart axes and actual hover rendering, monthly/leave-grid CSV values, 10/90/1-row filtered downloads, no page overflow or checked text clipping, and withheld proxy-style authentication. Minimum checked contrast was **8.63:1**. These are newly executed browser checks, separate from the preserved quality-review captures. Sixteen new diagnostic screenshots remain private under the ignored audit directory.

The existing capture assertions were reused unchanged, redirecting only screenshot,
download and authorized-evidence paths into the new ignored audit directory.
No original capture artifact was overwritten. Explicit light/dark servers used
the existing local launcher with the existing credential; it was never rotated.
File watching was disabled for the fixed-version verification run. The original
53 staged artifacts remain unchanged.

### 16. Remaining limitations

The data is a historical snapshot through September 2026. Official reference
coverage begins in April 2025; leave fields are absent. Leave reports request-start
days, not calendar-day consumption. Protected counts/intensities remain withheld.
Task-board data is a sample feed with known contract quarantine and team-specific
story-point scales, outside the four-source dashboard. The existing global AI
quality/freshness restriction, production-SSO and certification limitations remain.
These are documented scope boundaries, not newly introduced failures.

### 17. Risk assessment and preservation

Numerical and required-feature risk is low within the validated historical scope:
required references, independent source oracles, current releases and focused
privacy tests agree. Authentication and disclosure protections were preserved;
public artifacts contain safe aggregates and verification metadata. The main
remaining operational risks are interpreting a monthly weighted rate as
cumulative attrition, interpreting request-start leave as daily consumption, or
deploying this local-owner review workflow as production authentication. Existing
labels/documentation explicitly address these boundaries.

The final certificate verifies the index bytes and stage-entry digest, HEAD and
branch against the pre-audit baseline; all 96 protected private files, all 88
pre-existing ignored evidence files, all old staged evidence and disclosure rows
are preserved. Both staged and unstaged whitespace checks pass. Temporary
servers are stopped. No Git mutation or PR creation was executed.

### 18. Final Git readiness recommendation

**READY TO COMMIT** for the documented PQ-13 internal analytics scope. The owner
must review and manually stage the updated README/report and new audit receipts
before committing; the preserved index intentionally still contains the earlier
documentation versions. No remaining implementation correction or feature work
is required by this audit. Commit, push, merge and PR creation remain entirely
manual; this report does not mark the project complete or production-certified.
