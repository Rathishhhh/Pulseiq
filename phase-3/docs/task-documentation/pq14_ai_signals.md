# PQ-14 — AI Signals

Implemented November 5, 2026 for authenticated, historical internal review.
This is not production certification. The current AI quality gate remains
**BLOCK**. All changes remain available for manual review; no Git write operation
is part of this task.

## 1. Repository and source audit

The application is Streamlit's `app.py` navigation, with shared
`assets/workforce.css`, Plotly, the host-owned `CompanyService`, and a signed
DuckDB reporting generation under ignored `data/remediation/`. PQ-05–PQ-13 use
separate metric, reporting and chart modules; PQ-14 follows that structure.
It adds no dependency, forecasting model or alternative dashboard framework.

The original warehouse, raw CSV/workbook, quarantine, original DQ history and
historical reporting generations are preserved. Sources were inspected before
implementation; actual schema/type evidence is in
[verification.json](../../../docs/evidence/pq14/verification.json). Representative records
were inspected without publishing employee identifiers or model reasons.

| Feed | Grain and source-supported fields | Actual coverage |
| --- | --- | --- |
| `reporting_history.fact_anomaly` | `result_id`; source dataset / record / event month / model / scoring timestamp; flag, reason code, nullable `money_at_risk` | 405 historical flags, April 2025–September 2026; scored October 1, 2026 02:00 UTC. Two source-specific model versions, one scoring timestamp. Current accepted anomaly feed: 0. |
| `reporting.fact_forecast` | `forecast_id`; metric × department × month × model × training vintage; point, `lower_80`, `upper_80`, method | 72 accepted records, October 2026–March 2027, trained through September 2026. Model `trend-seasonal-baseline-0.1`; no issue timestamp. |
| `reporting.fact_headcount_monthly` | department × month; headcount, exits, opening headcount, supplied rounded monthly rate | January 2020–September 2026; 891 department-month rows. Released actuals are obtained through existing services, not from direct unguarded counts. |
| Attrition-risk feed | prediction ID; employee / date / model cohort; protected individual scores and reasons | 430 original records; 0 accepted current predictions. PQ-07 already provides its independently validated September 30 historical aggregate cohort. |

The established pipeline explicitly retains historical anomalies for M26,
separately from expired current records. PQ-14 reads that retained history;
it does not recover quarantined or raw anomalies, waive freshness, or promote
history into the current feed. Historical flag population coverage is unverified.
All supplied anomaly rows happen to be flagged; this does not establish that
all operational transactions are anomalous.

Headcount forecasts: 6 explicit company `ALL` rows plus 60 department rows.
Monthly attrition-rate forecasts: 6 explicit `ALL` rows only. Forecasts are not
payroll/revenue forecasts. The methods are respectively "linear trend (36m) +
half-strength seasonality" and "same-month average of last 3 years". These are
source method descriptions, not claims of independently reproduced training.

Contracts describe bounds as an **80% range**. They do not establish confidence
versus prediction interval, quantiles, sampling assumptions or empirical
calibration. No 95% band or invented band is shown.

## 2. Dashboard and beginner demonstration

Start the application using the instructions below and select **AI Signals**.
The default view immediately shows historical exposure ranking and a populated
forecast band beside nine months of recorded headcount context. The screen
identifies historical flags, original scoring time, current-feed availability,
actual cutoff, model, training vintage, method and global quality status.

The two cards show **405 historical flagged cases** and **INR 31,421,239.07
estimated payroll exposure**. There are **184 priced payroll flags** and
**221 attendance flags without monetary amounts**. The latter are explicitly
unpriced, not zero exposure. Statistical Outlier leads with **145 flags** and
**INR 19,432,986.26**; Gross Above Norm has **13 flags** and
**INR 9,417,924.27**. The investigation table includes counts for attendance.

Select whole **Historical anomaly categories** to update only anomaly cards,
ranking, table and narrative. Empty selection explains why there is no anomaly
chart. Category titles and numeric order remain consistent with the selected
data. Hover over a bar for exact INR and case count.

Forecast controls select metric, privacy-authorized scope, model/vintage and
display months independently. Blue solid actuals and orange dashed predictions
have separate legends/markers and no fabricated connecting segment. The shaded
band uses the original two endpoints. A dotted line marks the last observed
month. The visibly explained vertical axis fits the displayed observations and
bounds so uncertainty remains readable; it may not begin at zero. Restricted
actuals remain gaps. The table puts status first and displays unavailable errors
as **Unavailable**; its CSV retains these values as blanks. Table columns
support horizontal swipe on narrow screens.

Change the forecast metric to **Monthly attrition rate**, or the headcount scope
to **Engineering**, to demonstrate real source changes. Change display start to
December 2026 to show only four forecast months. These controls do not change
the historical anomaly totals. Every AI chart has the exact visible caption
**AI-generated, for human review**, with a separate plain-English explanation.

The attrition-risk panel links to PQ-07 rather than reproducing its sensitive
product. PQ-07's M27 minimum of 10 employees, protected High/non-High categories,
historical cohort validation and signed disclosure history remain unchanged.

## 3. Architecture and changed files

The metrics module checks record identities and mathematical meaning. The
reporting module authenticates the caller, verifies signed sources and ledger,
selects a single forecast series, asks established services for permitted actuals,
and returns aggregate-only data. The chart module turns those safe aggregates
into Plotly figures. The page supplies controls, explanations and download.

| File | Purpose |
| --- | --- |
| `app.py` | Add AI Signals to existing navigation. |
| `pages/11_AI_signals.py` | Integrated dashboard, filters, labels, error table, export and limitations. |
| `src/ai_signals_metrics.py` | Validate feeds; fixed historical groups; point errors and performance summaries. |
| `src/ai_signals_reporting.py` | Authenticated signed reporting and existing actual-release composition. |
| `src/ai_signals_charts.py` | Numeric exposure ranking and actual/forecast/80%-range chart. |
| `tests/test_ai_signals.py` | Arithmetic, adversarial feeds, privacy grouping, service and Streamlit tests. |
| `scripts/verify_pq14.py` | Independent CSV/Decimal and direct SQL reconciliation; preservation verification. |
| `scripts/capture_pq14.py` | Real Chrome numerical, interaction, export, theme and responsive acceptance. |
| `docs/evidence/pq14/` | Numerical receipts, test results, browser checks, screenshots and error CSV. |
| `phase-3/docs/task-documentation/pq14_ai_signals.md`, `README.md` | Definitions, operation, limitations and task handoff. |

No persistent warehouse transformation was necessary. Read-only queries use
the existing reporting layer; calculations live in the metrics module. The
new service follows existing PQ modules' code-hash check, `CompanyService`
authentication, 24-hour verification freshness, scoped quality checks and
signed ledger verification. Existing service and privacy implementations were
not modified.

## 4. Exact rules, formulas and exclusions

### Exposure and fixed privacy groups

Exposure = `SUM(money_at_risk)` over `flagged='Y'` payroll records in each
released group, once per source record in the selected scoring run. The source
contracts call it **estimated money exposure for payroll rows**, in the
project's INR monetary convention. Observed amounts are nonnegative, so no
absolute-value transformation is applied. Estimated exposure across recurring
event months is not a deduplicated incident total, individual salary, proved
loss, recovery estimate or fraud finding.

Choose the latest `scored_at` per source dataset, preserving model version.
Two model versions tied at the latest timestamp block ambiguous release;
duplicate result IDs or scoring-event identities also block. Superseded rows
are explicitly counted and excluded. This source has zero superseded rows.

Before applying category filters, build a fixed full-period partition with at
least five distinct people per category and, for money, five positive monetary
contributors. Combine small categories into an unnamed protected group. If
the remainder is unsafe, move an entire safe category into it; if no safe
partition exists, withhold the source including its total. Do not expose
constituent labels, group sizes, membership, employee records, scores or reasons.
No date or department refinement of anomaly groups is offered. Every permitted
filter selects unions of the same fixed cells, preventing filter subtraction
from recovering a smaller category. Source coverage is assessed before filters.

Attendance `money_at_risk` is absent by contract. Missing payroll amounts,
negative amounts, invalid flags/identities, duplicate outputs or invalid
numerics block the product rather than silently changing its total.

### Forecast series and comparable actuals

Select one `(metric, department_id, model_version, trained_through)` series.
Default to latest training vintage, with model-name sorting as a reproducible
tie-break; expose every available version. Duplicate forecast IDs or more than
one row at exact series/month grain block release. Versions and metrics are
never combined. Valid training month must strictly precede forecast month.
Relative to training cutoff, supplied periods are months 1–6 ahead; without
an issue timestamp this does not prove their operational issue-time horizon.

Company forecasts use the explicit `ALL` rows. Never sum department forecasts
or their interval endpoints. Department choices must match one entire
privacy-authorized workforce department; pooled protected departments are
not split to make a forecast comparison.

Match actuals by exact metric, department scope and month. Headcount actuals
come from the existing guarded M01/PQ-05 release; monthly attrition actuals
come from the existing guarded PQ-07/M04 release, `100 × exits /
opening headcount`. It uses opening headcount, not closing headcount or the
mean of department rates. Rates remain subject to existing disclosure rules.
Never match a month after the latest source observation, even if the wall
clock is later. No future actual, zero replacement or backcast is invented.

For each eligible known period:

- Signed error = `Forecast − Actual`.
- Absolute error = `ABS(Forecast − Actual)`.
- Absolute percentage error (APE) = `100 × ABS(Forecast − Actual) / ABS(Actual)`.
- If actual is zero: signed and absolute errors remain valid; APE is undefined.
- MAE = sum of paired absolute errors / number of valid pairs.
- MAPE = sum of nonzero-actual APEs / number of eligible percentage pairs.
- Descriptive range coverage = `100 × paired actuals within supplied bounds /
  bounded comparable pairs`. No pair means unavailable coverage.

For headcount, signed/absolute errors are people; for a percentage-rate target,
they are percentage points. APE remains a relative percentage. Missing or
privacy-restricted actuals leave every error blank. The CSV preserves status
and units. Missing bounds retain the point forecast and omit the band; any
present bound on the wrong side of its point, reversed bounds, NaN or infinity
blocks release. No WAPE, score or performance baseline is manufactured.

## 5. Independent numerical evidence

[verification.json](../../../docs/evidence/pq14/verification.json) records **436 comparisons,
zero mismatches**, independently computed from original CSV/Decimal values and
direct SQL. No answer key or validation vault was used. Examples:

| Independent calculation | Result |
| --- | ---: |
| Sum of priced historical flagged source amounts | INR 31,421,239.07 |
| Statistical Outlier original source amount sum | INR 19,432,986.26 |
| Gross Above Norm original source amount sum | INR 9,417,924.27 |
| Flagged source rows / unpriced attendance rows | 405 / 221 |
| Latest company headcount, September 2026 | 441 people |
| Direct SQL department-headcount forecast rows | 60 |
| Direct SQL department-headcount matching actual months | 0 |
| All supplied forecast rows after source actual cutoff | 72 / 72 |

All releasable metric/scope series are checked point-by-point against CSV
forecast values, dates, both bounds and unavailable-error statuses. Department
series excluded by workforce privacy are not released to evade that protection.
The verifier also checks numeric ranking, category totals, independent forecast
date filters and empty anomaly selection.

There are **zero eligible actual forecast-error periods**, so three real-period
error examples are impossible. Three explicitly synthetic unit-test periods
verify arithmetic: forecast 112 versus actual 100 gives signed +12, absolute
12 and APE 12%; forecast 90 versus actual 100 gives −10, 10, 10%; forecast 0
versus actual 0 gives 0, 0 and undefined APE. These are test fixtures, never
displayed or described as observed model performance.

## 6. Verification and evidence

The focused suite has **46 passing tests**, including the real Streamlit
navigation/page through AppTest. Coverage includes malformed/missing bounds,
invalid dates/numerics, duplicate snapshots and IDs, ambiguous runs, multiple
metrics/vintages/scopes, future and missing observations, zero actuals,
percentage arithmetic, ranking, exposure, category filters, privacy pooling,
four-person/one-person suppression, empty data and authentication.

The complete regression suite passed **1,362 tests in 2,179.91 seconds**.
Final presentation adjustments made during that run were followed by the
final **46-test focused pass** and fresh browser captures of the resulting code.
Exact results are in the acceptance receipt and XML files in
[the evidence directory](../../../docs/evidence/pq14/).

Real Chrome checks passed at **1440px desktop and 390px mobile in both explicit
light and dark themes**. They verify exact bar/forecast values, real hover, CSV
download, metric/scope/date changes, empty categories, visible labels, runtime
errors, clipping, contrast and page overflow. There were **zero browser errors,
zero page overflow and zero clipped chart tick labels**. Minimum measured text
contrast was **7.63:1 light** and **10.99:1 dark**, including disclaimer alerts.
Screenshots were visually inspected and theme defects corrected before the
final passes. See each theme's `browser_checks.json` and PNGs.

To avoid sharing state with regression fixtures, browser verification ran the
real application in an isolated workspace with a copied signed reporting
database and signed privacy ledger. All **167 application/config/source files**
were verified byte-for-byte against the working checkout; the receipts include
application hashes. This is the company-data application, not synthetic demo
screens or mocked chart responses.

The preservation verifier checks every baseline tracked file, all original
private reporting generations and credentials, and append-only signed privacy
history. Refresh generated a new reporting snapshot because the previous
verification was over 24 hours old. It rebuilt the budget extension against
that generation; original budget cache bytes remain under ignored
`data/logs/pq14/before/`. Original warehouse/source/history bytes are preserved.
No source correction policy was changed.
The final preservation check covers **395 pre-existing tracked files**, **96
protected private files** and **4,982 historical disclosure rows**. The two
changed pre-existing tracked files are `README.md` and `app.py`; all other
implementation/evidence files are additive. `git diff --check` passes.

## 7. Source limitations and acceptance boundary

The implementation supports the official ranking, comparison, supplied-band,
error-table, explanation and labelling requirements with real sources. It
does **not** claim measured forecast accuracy or current AI-feed readiness:

- Current anomaly and attrition-risk feeds are empty after the established
  freshness/contract policy. Historical anomalies are clearly dated.
- Forecasts begin October 2026; actuals end September 2026. All six default
  error-table rows say Awaiting Actual (`AWAITING_ACTUAL` in CSV), with
  Unavailable actual/errors on screen and blank values in CSV.
  Known-month error values, latest measured error, MAE/MAPE and empirical
  coverage are source-blocked, not estimated or silently zero-filled.
- Bounds are supplied 80% ranges of unspecified statistical interpretation;
  their calibration cannot be evaluated without actuals.
- No issue timestamp, approved business tolerance, measured simple baseline
  or historical error distribution is supplied. The dashboard's 12% example
  explains variable, horizon, definition, baseline, variation and impact.
  It is never presented as an observed project result.
- Small historical anomaly categories remain combined, and protected actual
  observations remain suppressed. No employee-level drill-down is available.
- Population coverage and overlapping estimated exposures across periods
  prevent interpreting the monetary total as a confirmed company loss.

Full business-data acceptance of populated known-month forecast errors requires
genuine comparable actuals for the supplied forecast months, or a validated
pre-existing historical forecast vintage. No new model was warranted merely
to populate the table. Production certification and refreshing AI predictions
are outside this completed implementation's claim.

## 8. Run, reproduce and manual review

From repository root in PowerShell (Python 3.12+ and existing dependencies):

```powershell
.venv\Scripts\python.exe -m src.reporting_remediation --pq06-corrections
.venv\Scripts\python.exe -m src.budget_warehouse
.venv\Scripts\python.exe -m src.local_dashboard --port 8534 --reuse-credential
```

Open <http://127.0.0.1:8534> and select **AI Signals**. The localhost-only owner
workflow preserves existing authentication. Do not publish its owner credential.
The first two commands are necessary only to refresh missing/stale reporting.

```powershell
.venv\Scripts\python.exe -m pytest tests/test_ai_signals.py -q
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe scripts/verify_pq14.py
.venv\Scripts\python.exe scripts/capture_pq14.py --url http://127.0.0.1:8534 --theme light
git diff --check
```

`verify_pq14.py`'s preservation phase requires the original ignored baseline
`data/logs/pq14/before.json`; create a new baseline for a new verification
session rather than overwriting historical evidence. For dark acceptance,
launch a separate server with explicit dark Streamlit theme settings and run
the capture script with `--theme dark`; changing browser storage is insufficient.

Suggested commit message: `feat: add governed historical AI signals dashboard`

Suggested PR description (manual only):

> Add authenticated AI Signals with historical anomaly exposure ranking,
> protected category groups, actual/forecast comparison, original 80% ranges,
> error-status table and CSV export. Preserve current AI-feed restrictions and
> explain the absence of matching actual forecast months. Include independent
> source reconciliation, focused/full tests, browser evidence and methodology.

No branch creation/switch, staging, commit, push, merge, reset, stash, rebase or
PR creation is performed. Review the complete acceptance receipt before manually
publishing any changes.
