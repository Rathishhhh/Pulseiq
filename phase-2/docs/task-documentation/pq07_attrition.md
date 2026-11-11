# PQ-07 — Attrition Analytics

Dedicated page: **Attrition Analytics**, using Cleaned Company Data and the existing
Streamlit navigation, design, owner authentication and signed reporting artifacts.
Official scope: PQ-07 in `02_Task_Playbook.html` and the metric dictionary. No
PQ-08 work, cohort retention, new model training, dependencies or ETL changes.

## Completion and source limitation

Actual-departure and separately authorized historical prediction reporting are
implemented. **Current prediction reporting remains BLOCKED**. The authenticated
generation has zero accepted rows in
`reporting.fact_attrition_risk`; DQ-C11 is NOT_EVALUATED and the global gate is BLOCK.
The 425 contract-validated records dated 30 September 2026 are retained only in
`reporting_history.fact_attrition_risk`. Five off-cohort source records and the
original 430-row quarantine remain preserved. Historical scores are not current
predictions. They are explicitly presented as a historical 12-month risk snapshot,
not substituted for current predictions. This task neither trains a model nor
changes timestamps. Fresh accepted upstream predictions remain necessary for any
future current-risk product.

| Official requirement | Outcome |
| --- | --- |
| Monthly exits and attrition match governed views | Pass |
| Department exits and normalized attrition | Pass; safe groups and pooled counts shown |
| Event-effective historical department attribution | Pass |
| Tenure at departure | Pass; authorized calendar-year bands |
| Voluntary versus other exits | Pass for authorized complete blocks; partial/restricted scopes explained |
| Exact heading `Predicted, not certain` and responsible interpretation | Pass |
| Genuine historical predicted-risk visualization | Pass; September 30, 2026 snapshot, exact M27 SQL |
| Group-only risk aggregation and four-person protection | Pass; protected complementary departments combined |
| Three numerical findings | Pass for default selection; smaller selections never fabricate findings |

## Measures and dashboard inventory

Default period: **October 2025–September 2026**, the last 12 reporting months.
Three KPI cards: employee exits, exposure-weighted monthly attrition and voluntary
exits. Benchmark values are **57**, **1.1676%** and **50** respectively.

| Chart | Source | Business question and verification |
| --- | --- | --- |
| Monthly employee exits | `reporting_metrics.m03` | Which authorized months had departures? Independent SQL checks each released count; restricted months remain gaps. |
| Monthly attrition percentage | `reporting_metrics.m04` | Departures relative to opening population. Native and aggregate numerator/denominator reconciliation; percentage points, not a second multiplication by 100. |
| Employee exits by department | M03 and event-effective SCD contributor sets | Where is departure volume concentrated? Safe departments shown; a protected remainder is pooled only when its value is authorized or exactly implied by approved components. |
| Departmental attrition percentage | M04 components | Compare departures after considering population size. Rates use summed components; an unavailable denominator keeps the rate restricted. |
| Tenure at exit | `reporting.dim_employee`, hire/exit dates and event-effective version | Under one year, one–under five years, and five years or more. Independent SQL verifies the calendar-anniversary classification and counts. |
| Voluntary versus other exits | `reporting.fact_headcount_monthly.voluntary_exits`, M03-reconciled exits | Source-supported category distribution in explicitly labelled authorized October–September blocks. Default: 50 voluntary and seven other exits. No individual reasons are invented. |
| Historical predicted high-risk share | Original M27 SQL / validated `reporting_history.fact_attrition_risk` | September 30, 2026: Engineering 7.36%, Customer Support 34.48%, other authorized departments combined 5.39%. Separate orange chart, with exact date and historical 12-month interpretation. |

M03 uses distinct employee exits within the reporting month and the SCD version
effective on the exit date. All input event counts reconcile to the governed view;
duplicate/ambiguous events are refused. M04 is `100 × exits / headcount_start`.
Opening contributor sets reconcile exactly to its denominator at the previous
month end. Multi-month rates are `100 × Σ M04 numerators / Σ M04 denominators`,
an exposure-weighted monthly rate, **not** cumulative attrition or M05's rolling
12-month formula. Department percentages are not averaged.

Tenure is elapsed time from the recorded hire date to departure. Display bands
use calendar anniversaries; leap-day anniversaries are clipped to 28 February.
The dictionary supplies no separate tenure metric or employee-level exit reason.
Tenure counts are distributions of departures, not tenure-specific attrition rates.

## Privacy and authorization

Dictionary minima are **M03: 5**, **M04: 10**, **M27: 10**. M04 requires the minimum
opening population in every selected month; contributors are not accumulated
across months to bypass it. A four-person risk group is withheld (also below the
general five-person threshold). Names, employee IDs, personal scores and personal
prediction reasons never enter dashboard payloads.

The adapter reuses CompanyService authentication, source integrity/freshness,
required signed source checks, DisclosureLedger, integer count witnesses and the
existing signed quantitative-atom tables. No new privacy database or framework is
introduced. Employment/tenure count labels remain compatible with PQ-06's
employment-fixed quantitative proofs. Source/code changes and signed-history
tampering fail closed. Original signed rows are never rewritten.

Already-authorized arithmetic is not a new disclosure. The adapter verifies the
exact **per-employee vector equation** before deriving a pooled complement; a
coincidentally equal numerical total is insufficient. For example, the authorized
57 exits, 11 under-one-year departures and seven five-year-plus departures imply
39 in the middle band. Approved monthly opening components may similarly be
summed. A valid zero-exit count yields 0% only when the M04 population minimum is
met; the exact denominator is then unnecessary. New independent values still
require the original inference guard. Protected positive groups below five are
not returned through arithmetic shortcuts.

An already-authorized zero exit total also determines both nonnegative exit
categories to be zero, including partial periods. This exact implication is
shown as a zero-valued category chart for that selection; it is not a missing
value replacement. Positive restricted categories retain the fixed-block rules.

Category identities are not present in the source. Fixed October–September
blocks and disjoint department blocks retain at least five voluntary and five
other exits, with a protected complementary remainder. Partial filters cannot
split these blocks. Their source fingerprints and subject sets are reserved in
the existing signed atom history, including protection against changed or
overlapping historical partitions. These are implementation safeguards, not
additional official metric definitions. January–September 2026 voluntary totals
remain restricted: publishing the split alongside the already-authorized total
would expose a category below the threshold. Complete authorized windows inside
a broader selection may be shown with their exact narrower scope.

The original current-risk gate still requires current accepted inputs and full
quality authorization. That implementation restriction did not constitute a ban
on separately validated historical internal review. The historical path uses
the same authenticated CompanyService boundary and signed ledger, validates the
original contracts per explicit source-date cohort, checks unique IDs, exact
retained-source equality, recovery lineage and event-effective SCD references,
and executes the original governed M27 SQL with only its input namespace changed
in a temporary view. Warehouse tables, current M27 views and quality outcomes are
unchanged. C11's prediction-date clause is evaluated relative to the historical
cohort date; this is not a current DQ-C11 PASS or an anomaly-feed approval.

Independent workbook/CSV reconciliation finds **425 September records**, **43
High, 86 Medium and 296 Low**, with five other-date records excluded. All ten
represented departments meet M27's official ten-employee minimum. The established
additional five-High/five-non-High safeguard is preserved: sparse or all-non-High
departments are combined into a fixed protected remainder. It is an implementation
safeguard beyond the M27 population threshold, not a changed metric definition.
It retains individual band uncertainty and protects complementary selections.

The three released values are **12/163 = 7.361963...%** (Engineering),
**20/58 = 34.482758...%** (Customer Support), and **11/204 = 5.392156...%**
(other authorized departments combined). A partial selection of that last group
is withheld; independently safe selected departments remain visible. The signed
atom binds the entire fixed partition, cohort, model and source bands. Changed
source or incompatible earlier disclosure partitions fail closed. No names,
employee IDs, personal scores or reasons enter the prediction payload.

The section states:
“Predicted attrition risk is an estimate that can support investigation and
conversations. It is not a certain future outcome and must not be used as an
automatic decision about an individual.”

The pooled actual-attrition percentage remains restricted. Its candidate M04
calculation was independently reconciled using every member of the authorized
pooled scope. The exact denominator is not reproduced here: together with signed
historical releases it would determine a protected one-person intersection at
exactly one. An offline audit verified exact integer prior worlds with zero and
five people in that cell, and exact rational lower/upper certificates fixing it
at one after adding the candidate. This is a necessary historical-disclosure
restriction, not missing source data or a division error. The 17 authorized exits
remain visible. Marketing's actual zero count and zero rate now have explicit
`0` and `0.00%` labels, distinct from the pooled rate's `Restricted` annotation.

## Exactly three default numerical findings

1. Engineering recorded **21 exits**, **36.8% of 57 departures**, with **1.1382%**
   weighted monthly attrition versus **1.1676%** for the selected company population.
   Consider both volume and exposure in retention review; no cause is established.
2. October 2025 recorded **10 exits and 2.5381% attrition**, highest among the seven
   authorized nonzero monthly observations. Restricted months are not ranked.
3. **39 of 57 departures (68.4%)** occurred at one–under five years of tenure.
   Investigate retention in that span; this is not a tenure-specific attrition rate.

All refer to October 2025–September 2026 and are generated from authorized values.
Filters regenerate findings for the selected scope. When fewer than three safe
observations exist, the page explains that limitation rather than inventing them.

## Verification and evidence

`scripts/verify_pq07.py` independently reconciles released totals, months,
departments, tenure bands and categories to governed SQL over six authenticated
selections, including a partial-period zero-exit department. The final calculation
run passed **154 comparisons, zero mismatches**, including all released historical
risk values independently calculated from the original CSV and reconciled with
the workbook's prediction sheet.
`scripts/capture_pq07.py` uses the existing Playwright/Edge installation to check
authentication, all six actual charts plus the historical risk chart, three findings, prediction labels,
department/date filters, accessible monthly values, desktop and mobile layouts.

Current historical-update focused acceptance: **90 collected, 90 passed, zero
failures/errors/skips, exit 0** (28 PQ-07 tests plus 62 existing
attendance/privacy/workforce tests), including
invalid-token handling and exact zero-category arithmetic. The
preservation test checks immutable old rows, valid signatures, and replays any
new count approvals through the original guard; it permits legitimate append-only
history rather than incorrectly requiring an identical ledger after new approvals.

Private generated evidence is under `data/logs/pq07/` and `data/logs/pq07_history/`; diagnostics and interrupted
development runs remain separate from final acceptance. Curated, credential-masked
baseline screenshots are preserved under `phase-2/docs/evidence/screenshots/pq07_attrition_20261027/`;
updated historical-dashboard screenshots are under
`phase-2/docs/evidence/screenshots/pq07_historical_20261027/`.
Authenticated browser acceptance passed at **1440 px desktop and 390 px mobile**:
all six actual charts and the historical risk chart, three numerical findings, invalid-token rejection, empty
department selection, Engineering/date filtering, stacked cards and zero page
overflow or browser errors. Both captured layouts were inspected visually.
Risk labels remain horizontal outside short bars. After that presentation
correction, the final page AppTest passed again (**1 collected, 1 passed, no
failures/errors/skips, exit 0**). The existing localhost:8501 owner dashboard was
restarted with the same credential and local-only settings to replace stale
cached modules; its final seven-chart browser check passed with no browser errors.

Final review corrected partial-period zero-exit category suppression. The earlier
regression attempt was stopped for that correction and is not a completed result;
the final regression ran against the corrected, frozen source files.

Baseline complete regression before this historical update: **1,041 collected, 1,041 passed, zero failures,
errors or skips, exit 0**, in 1,991.06 seconds. JUnit evidence:
`data/logs/pq07/full_regression.xml`; focused final JUnit:
`data/logs/pq07/affected_release.xml`. The current update's focused JUnit is
`data/logs/pq07_history/focused.xml`; the full suite was not rerun for this isolated
follow-up. PQ-07 expectations changed from blocked-current to available-historical
reporting in accordance with the explicit new task. Prior PQ-05/PQ-06 tests and
privacy mechanisms are unchanged.

Preservation hashes cover 251 preexisting files. Only the intended navigation
change in `app.py` and the signed privacy receipt changed. The 672 original count
disclosures, 306 quantitative atoms, 888 reproofs and 162 leave partitions remain
unchanged. The final receipt also verifies signatures, code stability and both
protected files. Authorized live reporting appended **51 count disclosures and
one category atom**, without modifying any historical rows. The Git index remains
unchanged. No Git write operations are part of this task.

The historical follow-up independently hashed **261 preexisting files** and
preserved all 723 prior count disclosures, 307 prior quantitative atoms, 888
reproofs and 162 leave partitions. Only one new historical-risk atom was appended;
no previous row was changed or removed. Both protected files, original datasets,
warehouse, credentials, earlier screenshots and Git index remain unchanged.
Final private receipts are in `data/logs/pq07_history/`, including exact rational
pooled-denominator bounds, independent reconciliation, JUnit and browser results.

## PQ-07 source and evidence deliverables

Modified: `app.py` (one navigation entry).

New:

- `pages/4_Attrition.py`
- `src/attrition_metrics.py`
- `src/attrition_reporting.py`
- `src/attrition_snapshot.py`
- `src/attrition_charts.py`
- `tests/test_attrition.py`
- `scripts/verify_pq07.py`
- `scripts/capture_pq07.py`
- `phase-2/docs/task-documentation/pq07_attrition.md`
- `phase-2/docs/evidence/screenshots/pq07_attrition_20261027/attrition_desktop.png`
- `phase-2/docs/evidence/screenshots/pq07_attrition_20261027/attrition_mobile.png`
- `phase-2/docs/evidence/screenshots/pq07_historical_20261027/attrition_desktop.png`
- `phase-2/docs/evidence/screenshots/pq07_historical_20261027/attrition_mobile.png`

The two scripts are repeatable verification deliverables; the baseline and
updated screenshots are required aggregate-only task evidence. Generated databases, ledger files,
private JSON extracts, credentials, logs, caches and diagnostic helpers under
`data/logs/pq07/` are runtime/verification artifacts, not commit deliverables.
Neither preexisting protected-file change belongs to this PQ-07 change set.
