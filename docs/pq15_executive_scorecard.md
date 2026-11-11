# PQ-15 — Executive Company Health Scorecard

## 1. Executive summary

The current [final correction handoff](pq15_final_correction.md) supersedes this
historical implementation receipt for presentation and current verification.
All eight cards use Value → Target → Trend → Status, with department target and
budget outcomes primary and factual signals on cards without target policies.
The repeated company-status badges are removed; source-policy absence remains
explicit at page level and in traceability. M04 monthly checks support M05
without becoming an annual target. Actual one-page A4 proofs retain numerical
exception details. Earlier [enhancement evidence](pq15_executive_enhancement.md)
and the source investigation remain preserved below.

The [final acceptance investigation](pq15_final_acceptance_audit.md) supersedes
this implementation receipt for current target interpretation and verification.
It identifies a valid source-derived 80% benchmark for the fully target-covered
sample task feed; it does not establish an official whole-company goal. Original
test/browser receipts below remain dated evidence of the implementation run.

Implemented for authenticated internal review on 6 November 2026. Select
**Executive Company Health** in the existing Streamlit menu. The page shows
exactly eight official KPIs, one reporting month, prior-month comparisons,
source target limitations, departmental operational checks, detail actions,
traceability and a dynamically generated movement strip.

**The company score is deliberately unscored.** The supplied `kpi_targets`
contains department targets for four operational rates, no company targets and
no amber thresholds. Department targets are not assigned as official company goals.
The task card additionally compares its sample-feed actual with a denominator-weighted
benchmark derived from complete department target coverage.
The current global AI quality `BLOCK` and internal-review boundary remain.
This task does not certify or publish a production release.

Acceptance plan: [pre-implementation criteria](../phase-3/docs/task-documentation/pq15_acceptance_plan.md).
Machine evidence: [independent verification](evidence/pq15/verification.json),
[all-metric eligibility audit](evidence/pq15/metric_eligibility.json), and
[focused tests](evidence/pq15/focused_tests.xml).

## 2. Requirement-by-requirement delivery

P01–P50 are evaluated in the final acceptance section below. A missing source
policy is reported as a limitation, never a passing traffic light. Browser,
print and full-regression acceptance require their actual receipts; tests alone
are insufficient. No new package is required by the application. PDF inspection
tools were installed only in the local verification environment.

## 3. Selected eight KPIs and business justifications

The following are September 2026 authorized actuals, not forecasts.

| ID | Headline | Actual | Founder decision |
|---|---|---:|---|
| M01 | Headcount | 441 | Size the workforce against delivery needs and the funded hiring plan. |
| M05 | Rolling annual attrition | 13.88% | Judge sustained retention pressure without overreacting to a noisy monthly exit rate. |
| M13 | Attendance | 95.19% | Check available working capacity against scheduled days. |
| M22 | Task completion | 85.63% | Investigate delivery shortfalls in the sample board before adding capacity. |
| M09 | Employer payroll cost | INR 55,519,621.87 | Track full employment cost against the unchanged payroll budget baseline. |
| M17 | Net profit | INR 14,985,979.13 | Determine whether booked income covers all recorded expenses. |
| M18 | Operating margin | 18.67% | Assess profitability relative to sales as company scale changes. |
| M21 | Overdue receivables | INR 27,110,866.00 | Prioritize collection exposure that can constrain cash availability. |

M18 retains the dictionary's name, **Operating margin**, and its dictionary
formula **net profit / revenue × 100**, including interest in the numerator.
The card states this explicitly; it is not silently changed into EBIT margin.
Payroll reduction is context dependent because the dictionary qualifies its
direction with “when output is equal”; no equal-output assumption is made.

Revenue M16 is available but net profit and margin give stronger combined
coverage in eight slots. Monthly attrition M04 is not substituted for the
dictionary's recommended headline M05 merely to acquire a target. Overtime
M11 is narrower than total employment cost. M20 DSO is available only at the
same September snapshot; M21 gives more direct collection exposure in one slot.
Cash movement is a scoped extension rather than a
dictionary headline. AI flags/forecasts do not replace observed company health.
M24 velocity is inappropriate as a company total or cross-team ranking.

## 4. Five-KPI prioritization

Retain these five, without reducing the implemented eight-card scorecard:

1. **M17 net profit:** core recorded economic outcome; prompts an income/cost
   investigation and distinguishes financial survival from workforce growth.
2. **M21 overdue receivables:** collection action and exposure complement
   accrual profit; the snapshot limitation must remain visible.
3. **M09 employer payroll cost:** the dominant controllable employment spend,
   with a genuine budget baseline and a clear Finance/HR investigation route.
4. **M01 headcount:** distinguishes staffing scale from pay mix; payroll alone
   cannot show whether capacity is growing or shrinking.
5. **M05 rolling annual attrition:** identifies sustained workforce instability
   that closing headcount and payroll can conceal.

Remove **M18 margin** first because profit already occupies a scarce financial
slot; losing sales-relative efficiency is an acknowledged tradeoff. Remove
**M13 attendance** because it is a capacity proxy overlapping workforce scale;
retain its detail page for availability investigations. Remove **M22 tasks**
because the supplied sample board is less representative than company-wide
financial/workforce sources; this leaves a delivery blind spot and makes a
real operational delivery review essential. These decisions prioritize
criticality, actionability and distinct coverage, not the availability of a
convenient traffic-light target.

## 5. Metric-source audit and lineage

Official material inspected: `official working kit/01_Project_Overview.html`,
`02_Task_Playbook.html` PQ-15, workbook README and dictionary, repository
CSV dictionary, all 28 governed metric schemas/statuses, target warehouse,
reporting services and relevant PQ documentation. The playbook asks for eight
headline KPIs, metric-view lineage, date selection, printing and the optional
change strip. The supplied master prompt additionally requires the five-KPI
thought experiment and detailed acceptance work.

`03_Data` → existing ETL/warehouse/remediation → immutable signed
`reporting_metrics.mXX` → temporary `pq15_company_metrics` rollup → existing
disclosure authorization → `CompanyScorecardService` → Streamlit page.
No page contains SQL or reads raw tables. The temporary reusable view changes
reporting grain and propagates unavailable inputs; it does not modify the signed
database or redefine native metrics. The service verifies its own code hash,
source receipts, quality dependencies, target receipt and disclosure signature.

| ID | Governed view and original grain | Company rollup / reporting period | Authorization |
|---|---|---|---|
| M01 | `reporting_metrics.m01`, department-month | Sum month-end counts; Jan 2020–Sep 2026 source | Existing workforce count/history guard; five-person minimum |
| M05 | `reporting_metrics.m05`, department-month trailing window | 1200 × sum exits / sum twelve-month closing headcounts; complete 12-month window | Existing authorized annual exits and monthly counts; at least ten company employees each month |
| M13 | `reporting_metrics.m13`, department-month | 100 × sum numerator / sum denominator; Apr 2025–Sep 2026 | PQ-06 joint quantitative and complementary safeguards |
| M22 | `reporting_metrics.m22`, team-sprint | 100 × sum Done / sum eligible; whole sprint end month | Existing signed PQ-08 native-cell masks; five eligible tasks per constituent |
| M09 | `reporting_metrics.m09`, employee-month | Sum full employer cost; Apr 2025–Sep 2026 | PQ-09 complete authorized salary blocks; no employee rows leave service |
| M17 | `reporting_metrics.m17`, month | Native monthly net profit | Existing dependency-scoped financial quality checks |
| M18 | `reporting_metrics.m18`, month | Native monthly net-profit/revenue ratio | Same scoped financial checks; no averaging monthly percentages |
| M21 | `reporting_metrics.m21`, client-snapshot | Sum client overdue balances, strictly past due | Fixed valid 30 Sep 2026 snapshot; no employee-pay population |

The [eligibility matrix](evidence/pq15/metric_eligibility.json) includes official
definitions, units, directions, minimum populations, native coverage/statuses,
target fields and selection decisions for all 28 metrics. The scorecard selector
uses the intersection of seven monthly metric source calendars, April 2025 to
September 2026. M21's fixed snapshot does not erase earlier supported months.

## 6. Target and status-rule mapping

The authoritative validated `metrics.kpi_targets` view in `data/pq10.duckdb`
contains **180 unique department-month rows**, D01–D10, April 2025–September
2026. D00 has no target record. All 18 missing task targets belong to D10,
which has no applicable task team. Keys, dates, source ranges, CSV/workbook/raw
agreement, code, source generation and database hashes are validated by PQ-10.

| Metric | Source field | Direction | Source representation / use |
|---|---|---|---|
| M13 | `attendance_rate_target` | Higher | Fraction converted to percent; 94% department target |
| M22 | `task_completion_target_pct` | Higher | Percent; 80% for D01–D09, missing for D10 |
| M04 | `attrition_monthly_target_pct` | Lower | Monthly department percent; not applicable to headline M05 |
| M11 | `overtime_share_target_pct` | Lower | Department percent; not a selected headline |
| M01/M05/M09/M17/M18/M21 | None | Per dictionary | No target configuration |

For a source-supported department comparison, equality meets target; a miss is
red. Missing targets are `NO_TARGET`; protected/absent actuals with a target are
`NOT_EVALUATED`. All eight official company-goal fields remain `NO_TARGET`.
The M22 card separately shows a source-derived sample-feed benchmark and its
strict met/missed status. Every eligible task belongs to a targeted D01–D09
department; D00/D10 have no task cells. For disjoint native cells the benchmark
is `SUM(eligible_tasks * department_target_pct) / SUM(eligible_tasks)`, requiring
complete positive-denominator target coverage. It is 80% in every supplied month,
not an average of percentages or an approved whole-company goal. Source rows provide
no company `ALL` record, aggregation policy, effective dates beyond their own
months, discretionary warning range or amber threshold. PQ-10's 1/.1/.1/5 pp
bands are explicitly engineering display choices. PQ-15 calls its established
service with **zero tolerance** and does not relabel these as official bands.

Green/red department checks have text labels. Neutral grey unscored states
cannot be mistaken for a passing status. Amber code has explicit fixture-only
boundary coverage, but no actual amber status is claimed. A Finance-approved
company policy and amber widths are required before enabling company lights.

The payroll companion uses `metrics.budget_payroll_dept_month`: September
baseline **INR 56,161,000.00**, actual-minus-baseline **INR -641,378.13**.
It is labelled a baseline, not a `kpi_targets` target or an approved revised plan.

## 7. Trend calculations and month handling

Previous means the immediately preceding calendar month, never the previous
available row across a gap. Each metric checks its own historical coverage,
including workforce months before the financial series begins. Historical
headcount/exit values can still be withheld by the existing disclosure guard;
the implementation never treats raw availability as authorization.
Percent/rate movements use **percentage points**;
money/count movements use signed absolute changes. Relative change is available
internally only with a nonzero denominator and uses its absolute magnitude for
signed financial baselines. Zero previous values do not create infinite growth.
Missing/restricted previous values stay missing. Display rounding occurs only
after calculation; money uses exact decimal cents.

September examples: headcount +14; attendance +0.94 pp; task completion -0.19 pp;
payroll +INR 6,123,701.63; profit INR -7,140,667.63; margin -8.49 pp.
The movement strip selects the largest absolute verified change separately
within rates, money and counts. It does not compare INR with percentages or
invent reasons for movements. Payroll/headcount increases remain context
dependent. Profit/margin decreases and lower task completion are worsening.

The prior M05 numerator is withheld by the existing historical count guard,
although governed historical data exists. This was investigated with the exact
12-month service query; it is not a missing SQL join or absent source period.
Its trend says no comparable authorized prior value. M21 cannot have a valid
prior balance without historical snapshots, so it never reuses today's balance
as a historical actual. Earlier selected months show M21 unavailable.

## 8. Data correctness and independent checks

`scripts/verify_pq15.py` completed **258 comparisons, zero mismatches**, over
September 2026, July 2026 and April 2025. Its oracle independently queries the
governed views, reads source targets/budgets using Decimal, calculates deltas
and evaluates directional boundaries. Money compares exactly; governed floating
ratios allow at most 1e-8 percentage points. Private raw expectations are omitted
for withheld cells. Expected-versus-actual receipts are in
[verification.json](evidence/pq15/verification.json).

All eight September headline actuals independently match their governed views.
For each month, company target absence/status, available prior values/trends,
department target records/statuses and payroll budget/gap are checked. Boundary
tests use real source target values for higher and lower directions, exact
equality, either side and missing inputs. No source amber transition exists to
verify; explicit amber fixtures test arithmetic only.

## 9. Scorecard architecture

`src/scorecard_reporting.py` owns the reusable temporary governed rollup,
quality/authentication checks, source calendars, native-grain target comparisons,
existing privacy composition and traceability payload. A fixed DECIMAL(38,12)
union type prevents binary float promotion of financial amounts.

`src/scorecard_metrics.py` owns eight mappings, pure calendar/format/trend/status
helpers and verified movement selection. `src/scorecard_ui.py` escapes HTML and
maps only real destination widget keys. The page authenticates before catalog
or values, revalidates receipts/history before reusing its session-local product,
and keys that cache by signed generation, implementation hash and month.

The navigation registry adds a discoverable Executive Company Health entry;
the established Workforce default and all existing destinations remain.
No source, historical reporting generation, prior page or existing test changes.

## 10. UI and design verification

The page uses PulseIQ navy typography, rounded white/explicit dark cards, two
rows of four on desktop, single-column mobile stacking, a compact summary and
textual status labels. Only actual department status text uses green/red;
neutral states remain grey. The print stylesheet uses white backgrounds and
dark status text for grayscale readability. The exact-value/definition/target
expander avoids crowding the executive surface.

Both explicit themes passed at 1440px desktop and 390px mobile, including three
selected months, no report overflow/clipping and no browser errors. Minimum
measured report-text contrast: **6.58:1 light**, **9.23:1 dark**. Genuine images:
[light desktop](evidence/pq15/light/executive_desktop.png),
[light mobile](evidence/pq15/light/executive_mobile.png),
[dark desktop](evidence/pq15/dark/executive_desktop.png),
[dark mobile](evidence/pq15/dark/executive_mobile.png).
A founder's two-minute comprehension is a design objective, not a measured
user-study result.

## 11. A4 print verification

Use Ctrl+P, **A4 landscape**, 100% scale, no browser headers/footers. Print CSS
hides navigation, controls, detail buttons and the technical expander; it keeps
all eight actuals, target explanations, trends, text statuses, reporting period,
source qualifications and changes. No separate simplified report is substituted.

The browser capture prints the actual Streamlit page using Chromium PDF output,
checks one physical A4 page and all eight values/IDs/statuses in extracted text,
and renders normal/grayscale image proofs for visual inspection. Early extra-page
results were rejected and retained only in ignored diagnostic logs.

Final result: **one A4 landscape page in each theme**, approximately 841.92 ×
594.96 points. A second independent reader check verified printable margins,
all eight IDs/text statuses and at least 7.875-point status text. Proofs:
[light PDF](evidence/pq15/light/executive_a4.pdf),
[dark PDF](evidence/pq15/dark/executive_a4.pdf),
[normal render](evidence/pq15/light/executive_a4.png),
[grayscale render](evidence/pq15/light/executive_a4_grayscale.png), and
[two-reader print review](evidence/pq15/print_review.json).

## 12. Navigation/link verification

| KPI | Real destination | Filter context |
|---|---|---|
| M01 | Workforce & headcount | Selected month, all authorized groups |
| M05 | Attrition Analytics | Same trailing 12 months; detail uses opening-headcount rate, not M05's denominator |
| M13 | Attendance & leave trends | Company mode, selected month, all admitted groups |
| M22 | Team Productivity | Sprints ending in selected month; detail remains one team at a time |
| M09 | Payroll Cost & Reconciliation | Selected month, all authorized groups |
| M17 | Profit & Loss and Expenses | Selected month |
| M18 | Profit & Loss and Expenses | Selected month |
| M21 | Receivables & Cash Flow | Fixed 30 Sep snapshot; cash controls independently selected |

Native Streamlit buttons call `st.switch_page`; no placeholder URL exists.
The navigation entry point applies pending filter context after the old page's
widget cleanup and before destination widgets initialize. A non-widget return
month survives Streamlit's cleanup when the executive selector is absent.
Button help and the traceability expander describe partial synchronization.
The page additionally links to PQ-10 budget and department target detail.

All **eight** card actions and returns passed actual browser checks; supported
month/window state was verified after destination rendering. The remaining
Budget, Cross-Department, AI Signals and Definitions pages were also visited
successfully, with their existing charts rendered after scrolling into view.
Receipts: [eight links](evidence/pq15/light/browser_checks.json),
[other pages](evidence/pq15/light/existing_pages.json).

## 13. Privacy and security review

Caller capabilities, host-owned paths, credential rotation, 24-hour reporting
freshness, signed source/code manifests and signed historical disclosures apply
before values are returned. The service cannot be instantiated with a user-made
authority. A global current-AI block is not waived by these scoped source checks.

M01/M05 reuse workforce count/history protection; M13 reuses PQ-06 quantitative
and complementary checks; M09 reuses PQ-09 complete payroll blocks; M22 requires
every native constituent to have signed Done/eligible authorization. Department
target actuals come from PQ-10's established service. No employee records,
salary rows, contributor vectors, tokens, named risks or raw exports enter the UI.
Browser screenshots/PDFs contain authorized company aggregates only and are
identified as internal-review artifacts. Tests use isolated signed-history clones.

## 14. Automated tests and exact results

Focused command:

```powershell
.venv\Scripts\python.exe -m pytest tests/test_scorecard.py -q --junitxml=docs/evidence/pq15/focused_tests.xml
```

Result: **44 passed** in the final focused run (80.66 seconds). Covers all eight source/page
mappings; every configured source threshold for all four policy metrics;
equality/direction/missing values; explicit fixture-only amber boundaries;
zero/negative trend baselines; calendar transitions; exact money formatting;
authenticated actual-data integration; target records; unavailable history;
earliest-month per-metric history/authorization; governed DECIMAL precision;
safe HTML; detail context; missing department/numerator/payroll constituents.

Independent command:

```powershell
.venv\Scripts\python.exe scripts/verify_pq15.py
```

Result: **258 comparisons, zero mismatches**. The complete repository regression
passed **1,406 tests in 2,223.19 seconds (37 minutes 3 seconds)**, with zero
failures, errors or skips. This includes the 44 PQ-15 cases; the focused and full
counts overlap and must not be added. Receipt:
[regression_tests.xml](evidence/pq15/regression_tests.xml).

Full regression command:

```powershell
.venv\Scripts\python.exe -u -m pytest -q --junitxml=docs/evidence/pq15/regression_tests.xml
```

## 15. Browser checks and evidence locations

Run commands from the repository root. If the existing reporting verification
is older than 24 hours, use the established owner refresh first:

```powershell
.venv\Scripts\python.exe -m src.reporting_remediation --pq06-corrections
.venv\Scripts\python.exe -m src.budget_warehouse
```

These create a new current reporting generation and refresh its validated
target extension; prior generations/disclosure history and original sources
remain intact. The application uses existing requirements. Browser/PDF
verification additionally needs the project's Playwright/Chrome environment
and optional `pymupdf`/`pypdf` inspection packages; these were installed locally,
with no change to application dependency files.

Reproduce authenticated light and dark verification separately:

```powershell
$env:STREAMLIT_THEME_BASE='light'
$env:STREAMLIT_THEME_BACKGROUND_COLOR='#F5F6F8'
$env:STREAMLIT_THEME_SECONDARY_BACKGROUND_COLOR='#FFFFFF'
$env:STREAMLIT_THEME_TEXT_COLOR='#1F3864'
$env:STREAMLIT_THEME_PRIMARY_COLOR='#2E75B6'
.venv\Scripts\python.exe -m src.local_dashboard --port 8535 --reuse-credential
# In another terminal, after the server is ready:
.venv\Scripts\python.exe scripts/capture_pq15.py --url http://127.0.0.1:8535 --theme light
```

For dark verification, explicitly override the repository's configured light
colors as well as its base, then launch a separate loopback server:

```powershell
$env:STREAMLIT_THEME_BASE='dark'
$env:STREAMLIT_THEME_BACKGROUND_COLOR='#0E1117'
$env:STREAMLIT_THEME_SECONDARY_BACKGROUND_COLOR='#171F2E'
$env:STREAMLIT_THEME_TEXT_COLOR='#FAFAFA'
$env:STREAMLIT_THEME_PRIMARY_COLOR='#82B1FF'
.venv\Scripts\python.exe -m src.local_dashboard --port 8536 --reuse-credential
# In another terminal:
.venv\Scripts\python.exe scripts/capture_pq15.py --url http://127.0.0.1:8536 --theme dark --skip-links
```

Setting the base alone retains the explicit light colors from the repository
configuration and is not a valid dark verification. Browser checks cover
1440px desktop, 390px mobile, September/
July/earliest-month selection, overflow/clipping, report-text contrast, browser
errors, and A4 extraction/rendering. The light run additionally follows all eight
detail actions and returns; the dark run may use `--skip-links` after those
navigation checks pass. All runtime/database work is serialized.

Screenshots, PDF proofs and browser JSON belong in `docs/evidence/pq15/light/`
and `dark/`. Diagnostic logs and full authorized products stay ignored under
`data/logs/pq15/`. No access token is written into public evidence.

## 16. Changed files and implementation logic

| File | Change |
|---|---|
| `app.py` | Navigation entry and pending drill-through filter handoff; preserves every existing page/default |
| `pages/12_Executive_scorecard.py` | Authentication, month selector, authorized session cache, eight cards, actions and traceability |
| `src/scorecard_reporting.py` | Reusable governed rollup and service/privacy/target composition |
| `src/scorecard_metrics.py` | Official mappings, calendar months, trend/format/status helpers |
| `src/scorecard_ui.py` | Escaped card presentation and established detail-state mappings |
| `assets/scorecard.css` | Scoped light/dark, mobile and A4 print styling |
| `tests/test_scorecard.py` | Focused source-policy and integration tests |
| `scripts/verify_pq15.py` | Independent numerical oracle, all-metric audit and preservation checks |
| `scripts/capture_pq15.py` | Actual browser interaction, navigation, contrast and PDF proof |
| `phase-3/docs/task-documentation/pq15_acceptance_plan.md` | Acceptance criteria established before implementation |
| `docs/pq15_executive_scorecard.md` | This eighteen-section handoff |
| `docs/evidence/pq15/` | Genuine numerical, test, UI, print and preservation evidence |
| `README.md` | Scoped entry and reproduction link |

The current signed reporting generation was refreshed because its previous
verification exceeded the existing 24-hour limit. Prior generations remain byte
intact. PQ-10's current extension was rebuilt for that source generation;
its prior database/receipt bytes were preserved in ignored PQ-15 logs. No signed
core implementation changed; the new temporary view does not require rewriting
the signed source or bypassing its manifest. The new service hashes its own code.

## 17. Remaining limitations, risks and corrective actions

| Limitation | Consequence / corrective action |
|---|---|
| No company targets | Company traffic lights cannot be evaluated. Obtain approved company targets and aggregation/effective-period policy. |
| No official amber band | No genuine source-backed amber example can pass acceptance. Obtain explicit warning tolerances; do not adopt PQ-10 display choices as policy. |
| M21 only has a snapshot | Historical actuals/trends remain absent. Obtain periodic receivables snapshots or a separately governed reconstruction. |
| Prior M05 count-history restriction | Trend remains unavailable; preserve the guard and request approved coarser reporting if needed. |
| Sample delivery feed | Do not infer whole-company real-time output from M22. Replace only through the established governed ingestion. |
| M18 naming/formula | Dictionary calls net-profit margin “Operating margin”; explain it until the dictionary owner changes it. |
| Historical workforce disclosure restrictions | Some earliest-month M01/M05 actuals and comparisons remain protected even though raw historical inputs exist. The default month retains all eight observed values. |
| Global current-AI quality BLOCK | Remains internal review; no production certification, forecast accuracy or fresh risk claim. |
| Different detail filters/denominators | M05/M22/M21 context is explicit; detail values need not equal a different-grain headline. |
| Initial privacy validation cost | First query can take tens of seconds; authenticated session cache avoids repeating unchanged-month work. |
| Browser/OS differences | PDF proof establishes the tested Chromium environment, not every browser/printer combination. |

## 18. Final acceptance checklist and Git handoff

Final acceptance records distinguish verified implementation from source-policy
limitations. Review the final machine-readable acceptance, browser, test and
preservation receipts before accepting this task. Source-backed full company
traffic lights remain **PARTIAL** until company targets/amber policy exist;
inventing them is not an acceptable corrective action.

**Implementation verified for owner review; overall acceptance PARTIAL for
demonstrated source-policy limitations and unmeasured two-minute usability.**
The [machine-readable acceptance](evidence/pq15/acceptance.json) records **47
PASS / 3 PARTIAL** requirement verdicts and distinguishes empirical usability
as NOT VERIFIED. No software test failures remain.

Final preservation passed: **426 pre-existing tracked files checked**, with
only the intended `README.md`/`app.py` changes; **99 prior private artifacts
retained**, including byte-identical backups of the refreshed PQ-10 extension;
and **5,030 prior disclosure rows retained unchanged**. Original sources, the
original warehouse, prior reporting generations and prior public evidence remain.
`git diff --check` passed. The expected task-15 branch remains active, no files
are staged, and temporary verification servers are stopped.
Review-file hashes and local verification package versions are recorded in the
[artifact manifest](evidence/pq15/artifact_manifest.json); this is an integrity
receipt, not business certification.

Evidence keys: **A** = [acceptance plan](../phase-3/docs/task-documentation/pq15_acceptance_plan.md) and source audit
in sections 5–6; **N** = [258 numerical checks](evidence/pq15/verification.json);
**T** = [44 focused tests](evidence/pq15/focused_tests.xml);
**B** = [light browser](evidence/pq15/light/browser_checks.json) and
[dark browser](evidence/pq15/dark/browser_checks.json);
**P** = [print review](evidence/pq15/print_review.json);
**R** = [full regression](evidence/pq15/regression_tests.xml);
**S** = [preservation](evidence/pq15/preservation.json).

| Requirement | Verdict | Delivery and supporting evidence |
|---|---|---|
| P01 | PASS | Independent engineering, source audit, implementation and actual acceptance; A/N/T/B/P. |
| P02 | PASS | Repository/navigation/source/service/style/test inspection before implementation; A and sections 5/9. |
| P03 | PASS | Correct workspace and expected task-15 branch; clean initial worktree, read-only Git inspection; S. |
| P04 | PASS | Official overview/playbook/dictionaries/targets read; explicit prior acceptance plan; A. |
| P05 | PASS | Previous sources/pages/tests/history preserved; existing-page browser checks, R/S. |
| P06 | PASS | No branch, stage, commit, push, pull, merge, reset, PR or publication action; S. |
| P07 | PASS | All 28 official metric views audited for definitions, grain, units, coverage and privacy; eligibility JSON. |
| P08 | PASS | All 180 target rows/fields/directions and missing policies investigated; section 6/N. |
| P09 | PASS | Existing functional pages mapped and exercised; sections 12/15, B. |
| P10 | PASS | Eligibility matrix includes all 28 candidates, sources/coverage, target fields/rules and destinations. |
| P11 | PASS | Exactly eight official dictionary KPIs with balanced company coverage; T and section 3. |
| P12 | PASS | Eight one-sentence business justifications; section 3 and source mappings. |
| P13 | PASS | Five retained and three removed, with overlap/coverage/actionability tradeoffs; section 4. |
| P14 | PASS | Headline actuals exclusively governed views/reusable component rollup; N/T, section 5. |
| P15 | PASS | Validated `metrics.kpi_targets` is authoritative; no page SQL or invented company joins; N. |
| P16 | PASS | Correct stocks, components, windows, exact money and native privacy grains; N/T. |
| P17 | PARTIAL | Real directions/equality work. Official company targets and amber widths are absent; no fabricated traffic lights. |
| P18 | PASS | Configuration absence demonstrated and visibly unscored; section 6, N/B. |
| P19 | PASS | Exact prior calendar month per metric, pp/absolute changes, protected/zero cases; N/T/B. |
| P20 | PASS | Every card shows actual, target or its proven absence, trend or restriction, and text status; B/P. |
| P21 | PASS | Consistent INR cents, counts, percent and pp formatting with signed changes; T/B. |
| P22 | PASS | Real 18-month selector/latest-source default, refreshed actuals/targets/statuses/trends; N/B. |
| P23 | PASS | IDs, views, definitions, grains, source windows, target records/rules and destinations in expander; sections 5–6/12. |
| P24 | PASS | All eight real detail actions function through Streamlit navigation; B. |
| P25 | PASS | Supported month/window/sprint context and return verified; differing M05/M22/M21 detail semantics disclosed; B/section 12. |
| P26 | PASS | Existing navigation and Workforce default preserved; pending state applied after old-widget cleanup; app/source/B. |
| P27 | PARTIAL | Visual hierarchy and concise founder layout verified. Two-minute comprehension has no empirical user-study evidence. |
| P28 | PASS | Desktop two-row/four-column cards with readable consistent units; genuine desktop evidence. |
| P29 | PASS | Explicit light/dark configurations, PulseIQ typography/cards and measured contrast; B/section 10. |
| P30 | PASS | Scoped A4 landscape print CSS hides chrome/controls and retains essential content; P. |
| P31 | PASS | Actual Chromium output is one legible A4 page per theme, with margin/text checks and inspected renders; P. |
| P32 | PASS | Status colors have meaningful text; neutral company states and readable grayscale proofs; B/P. |
| P33 | PASS | Dynamic verified movement strip, unit-aware ranking and no causal claims; N/T/B. |
| P34 | PASS | Default has eight observed actuals; earlier gaps investigated as signed disclosure/snapshot limitations; N/T/section 17. |
| P35 | PASS | Desktop/mobile logical stacking with no report overflow or value/heading clipping; B. |
| P36 | PASS | Existing minimum-population, authorization, quantitative and count-history rules reused; T/N/S. |
| P37 | PASS | No forecasts populate actuals; source cutoff and fixed snapshot remain explicit; N/B. |
| P38 | PASS | Missing constituents, invalid periods/targets, duplicates, zero denominators and delayed/freshness states handled; T and existing source validation. |
| P39 | PASS | Existing DuckDB/Streamlit/services/dependencies reused; scoped modular code and no application dependency addition; section 9. |
| P40 | PASS | 44 focused policy/mapping/boundary/trend/format/source/security/navigation-contract cases; T. |
| P41 | PASS | Full repository regression: 1,406 passed, zero failures/errors/skips; all existing UI pages also exercised; R/B. |
| P42 | PASS | All eight September actuals plus targets/statuses/authorized prior values independently checked; 258 comparisons, zero mismatches; N. |
| P43 | PARTIAL | Source-derived green/red/equality/missing/higher/lower cases verified; amber is fixture-only because the source has no band; N/T. |
| P44 | PASS | Actual application exercised in both themes, desktop/mobile, three months and eight action/return pairs; B. |
| P45 | PASS | Genuine screenshots, PDFs, grayscale renders, browser JSON and independent reader proof retained; B/P. |
| P46 | PASS | README plus this report cover choices, tradeoffs, lineage, policies, navigation, printing and reproduction. |
| P47 | PASS | Source/self-review, compile checks, focused verification and scoped diff check; T/R/S. |
| P48 | PASS | This handoff has all eighteen requested sections. |
| P49 | PASS | Every requirement has an evidence-backed verdict; policy/usability limits separated from tested results. |
| P50 | PASS | Ordinary failures independently diagnosed/fixed; precise residual limits and commit/PR suggestions provided; no publication. |

The empirical two-minute usability claim is **NOT VERIFIED**. Missing official
company targets/amber bands are a demonstrated source-policy **PARTIAL**, not a
software failure and not a passing company health score.

Suggested conventional commit: `feat(scorecard): add governed executive company health review`

Suggested PR title: `Add executive company health scorecard with governed lineage`

Suggested five-point PR description:

- Add eight official company KPIs with month selection, comparable trends and exact lineage.
- Reuse authenticated disclosure services and native-grain department target checks.
- Explain missing company policies, receivables history and restricted comparisons explicitly.
- Add responsive light/dark presentation, real detail navigation and a verified A4 proof.
- Include independent numerical checks, focused/regression tests and preservation evidence.

Owner should inspect `git status --short` and review/stage only the listed PQ-15
files after independent acceptance. No branch creation/switch, staging, commit,
push, pull, merge, rebase, reset, PR creation or Git publication operation is
performed by this task. All changes remain uncommitted for the owner's review.
