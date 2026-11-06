# PQ-15 executive scorecard enhancement

## 1. Executive summary

Enhanced the approved eight-card design without adding charts, pages or tables.
Every card visibly follows **Value → Target → Trend → Status → Explore**.
Company status is neutral for all eight because no official company goal is
configured. Authorized department targets and budgets now show achieved/missed/
not-evaluated counts and actual-versus-target details for misses.

**Enhancement implementation: VERIFIED FOR OWNER REVIEW. Overall PQ-15:
PARTIAL — 47 PASS, 3 PARTIAL.** Missing official company policy and empirical
two-minute usability remain distinct from the completed software changes.
No first-time human usability test was conducted.

## 2. Exact files modified

Existing review files modified during this enhancement:

- `README.md`
- `assets/scorecard.css`
- `docs/pq15_executive_scorecard.md`
- `pages/12_Executive_scorecard.py`
- `scripts/capture_pq15.py`
- `scripts/verify_pq15.py`
- `src/scorecard_metrics.py`
- `src/scorecard_reporting.py`
- `src/scorecard_ui.py`
- `tests/test_scorecard.py`

New implementation/documentation files:

- `scripts/finish_pq15_enhancement.py`
- `docs/pq15_executive_enhancement.md`

New evidence files (the artifact manifest additionally lists its own reviewed inputs):

- `docs/evidence/pq15/enhancement/acceptance.json`
- `docs/evidence/pq15/enhancement/dark/browser_checks.json`
- `docs/evidence/pq15/enhancement/dark/executive_a4.pdf`
- `docs/evidence/pq15/enhancement/dark/executive_a4.png`
- `docs/evidence/pq15/enhancement/dark/executive_a4_grayscale.png`
- `docs/evidence/pq15/enhancement/dark/executive_desktop.png`
- `docs/evidence/pq15/enhancement/dark/executive_earliest.png`
- `docs/evidence/pq15/enhancement/dark/executive_july.png`
- `docs/evidence/pq15/enhancement/dark/executive_mobile.png`
- `docs/evidence/pq15/enhancement/dark/print_checks.json`
- `docs/evidence/pq15/enhancement/department_results.json`
- `docs/evidence/pq15/enhancement/focused_tests.xml`
- `docs/evidence/pq15/enhancement/light/browser_checks.json`
- `docs/evidence/pq15/enhancement/light/executive_2025-04-01_a4.pdf`
- `docs/evidence/pq15/enhancement/light/executive_2025-04-01_a4.png`
- `docs/evidence/pq15/enhancement/light/executive_2025-04-01_a4_grayscale.png`
- `docs/evidence/pq15/enhancement/light/executive_2026-07-01_a4.pdf`
- `docs/evidence/pq15/enhancement/light/executive_2026-07-01_a4.png`
- `docs/evidence/pq15/enhancement/light/executive_2026-07-01_a4_grayscale.png`
- `docs/evidence/pq15/enhancement/light/executive_a4.pdf`
- `docs/evidence/pq15/enhancement/light/executive_a4.png`
- `docs/evidence/pq15/enhancement/light/executive_a4_grayscale.png`
- `docs/evidence/pq15/enhancement/light/executive_desktop.png`
- `docs/evidence/pq15/enhancement/light/executive_earliest.png`
- `docs/evidence/pq15/enhancement/light/executive_july.png`
- `docs/evidence/pq15/enhancement/light/executive_mobile.png`
- `docs/evidence/pq15/enhancement/light/existing_pages.json`
- `docs/evidence/pq15/enhancement/light/period_print_checks.json`
- `docs/evidence/pq15/enhancement/light/print_checks.json`
- `docs/evidence/pq15/enhancement/metric_eligibility.json`
- `docs/evidence/pq15/enhancement/preservation.json`
- `docs/evidence/pq15/enhancement/print_review.json`
- `docs/evidence/pq15/enhancement/regression_tests.xml`
- `docs/evidence/pq15/enhancement/target_source_audit.json`
- `docs/evidence/pq15/enhancement/targeted_tests.xml`
- `docs/evidence/pq15/enhancement/verification.json`

- `docs/evidence/pq15/enhancement/artifact_manifest.json`

No original source, prior dashboard implementation, prior protected test or
historical evidence file was changed. Existing PQ-15 tests were extended;
assertions were updated for the deliberately changed presentation.

## 3. Before versus after

| Before | After |
|---|---|
| Value / basis / trend / target / status | Value / target / trend / status; Explore remains last |
| Seven neutral cards plus a scoped benchmark badge on M22 | Eight explicitly neutral company statuses; M22's official department results are separate |
| Attendance/task count totals without named misses | Counts plus only missed departments, including verified actual/target values |
| Annual attrition had no supporting monthly check summary | Separate M04 monthly checks; the M05 target field remains unconfigured |
| Payroll showed only company baseline/gap | Existing baseline/gap plus ten authorized budget-group outcomes and overspending details |
| MoM text without a consistent indicator | ▲ numerical increase, ▼ decrease, ↔ unchanged; business interpretation stays explicit |

M22's earlier derived 80% sample-feed benchmark and its lineage remain in the
definitions expander. It does not colour the company status. All company
actuals, raw trend calculations, source definitions and destinations remain
unchanged: 216 baseline fields reconcile across three months.

## 4. Eight visible card categories

| Card | Value | Target | Trend | Company status |
|---|---|---|---|---|
| M01 Headcount | 441 | Not configured | +14 MoM · context dependent | Neutral / Unscored |
| M05 Rolling annual attrition | 13.88% | Not configured for M05; M04 goal appears only inside its supporting section | MoM unavailable: exit count is privacy protected | Neutral / Unscored |
| M13 Attendance | 95.19% | Not configured; department goals separate | +0.94 pp MoM · improved | Neutral / Unscored |
| M22 Task completion | 85.63% | Not configured; department goals separate | -0.19 pp MoM · worsened | Neutral / Unscored |
| M09 Employer payroll cost | INR 55,519,621.87 | Not configured; budget baseline separate | +INR 6,123,701.63 MoM · context dependent | Neutral / Unscored |
| M17 Net profit | INR 14,985,979.13 | Not configured | INR -7,140,667.63 MoM · worsened | Neutral / Unscored |
| M18 Operating margin | 18.67% | Not configured | -8.49 pp MoM · worsened | Neutral / Unscored |
| M21 Overdue receivables | INR 27,110,866.00 | Not configured | MoM unavailable: no historical receivables snapshots | Neutral / Unscored |

The four category sections are visible without opening an expander. Department
achievement counts stay visible; if more than two departments miss, additional
authorized rows use a native compact disclosure inside the existing card. Only
missed departments are listed. No success lists or additional charts were added.

## 5. Attendance department results

**7 achieved; 2 missed; 1 not evaluated.**

Native department targets; D00 has no target. Protected actuals stay unevaluated.

| Department / authorized group | Actual | Target |
|---|---|---|
| Customer Support | 92.43% | 94.00% |
| Finance & Accounts | 88.87% | 94.00% |

Targets are source ratios converted to percent: 0.94 ⇒ 94%. Equality achieves
the target. The company rate includes D00, which has no target; none is imputed.

## 6. Task completion department results

**9 achieved; 0 missed; 1 not evaluated.**

Supplied sample task feed only; D10 has no applicable target or task team.

No authorized evaluated department misses its target in this month. Not-evaluated rows are not classified as failures.

Native tasks retain team-to-department mapping, non-cancelled eligibility,
whole-sprint end-month attribution and sample-feed limitations. D10 has neither
an applicable task target nor a task team and is not labelled a failure.

## 7. Monthly attrition supporting checks

**8 achieved; 0 missed; 2 not evaluated.**

Monthly exits / opening headcount; not an M05 target. Protected counts stay unevaluated.

No authorized evaluated department misses its target in this month. Not-evaluated rows are not classified as failures.

M04 is monthly exits / opening headcount ×100; lower is better and equality at
1% achieves the source target. M05 remains trailing annual exits / average
month-end headcount ×100, with no company target. No annualization of 1% or
direct comparison with M05 is performed. The M05 Target field contains no M04
goal. Its supporting section explicitly says M04 and monthly. Existing opening
population, small reconstructed exit-count and count-history restrictions remain.

## 8. Payroll department budget comparisons

**7 within budget; 3 over budget; 0 not evaluated.**

10 authorized reporting groups; Other departments pools D00 + D10. Budget baseline, not kpi_targets.

| Department / authorized group | Actual | Budget | Overspend |
|---|---|---|---|
| Engineering | INR 21,001,404.24 | INR 20,787,000.00 | INR 214,404.24 |
| Data & AI | INR 6,424,889.62 | INR 6,394,000.00 | INR 30,889.62 |
| Human Resources | INR 1,635,278.81 | INR 1,632,000.00 | INR 3,278.81 |

Company payroll remains INR 55,519,621.87; baseline
INR 56,161,000.00; actual minus budget
INR -641,378.13. Within budget includes
equality; overspend is positive `Actual − Budget`. The financial source is
`metrics.budget_payroll_dept_month`, not `kpi_targets`. Native D00/D10 salary
values are not separately disclosed. The authorized Other departments pool is
included exactly once in the ten-group reconciliation.

## 9. Remaining company target limitations

The original six-column `kpi_targets` source has 180 department-month records,
D01–D10 ×18 months, with 18 NULL task targets for D10. There are no explicit
company rows or goals for these eight headline definitions and no official
amber bands. Relevant official department goals are attendance ≥94%, tasks
≥80% and supporting monthly attrition ≤1%. Payroll budgets remain a separate
baseline. M01, M17, M18 and M21 have no supplied applicable goal.

The [fresh original-source audit](evidence/pq15/enhancement/target_source_audit.json)
checks both original/repository workbooks, the original/repository CSV, raw
ingestion, warehouse and reusable views. PQ-10's configurable amber widths
remain engineering display choices. This scorecard uses its existing authorized
service with `amber_scale=0`; no official amber threshold is fabricated.

## 10. Month-selector verification

The existing selector, options and default remain unchanged. Actuals, exact
calendar-month trends, source targets, supporting rows/counts/miss lists and
budget comparisons are rebuilt for the selected month. No future target is
reused. Native target checks are department-month; M22 uses whole sprint ends.

| Month | Attendance achieved/missed/NE | Tasks achieved/missed/NE | M04 achieved/missed/NE | Budget within/over/NE |
|---|---|---|---|---|
| 2026-09-01 | 7/2/1 | 9/0/1 | 8/0/2 | 7/3/0 |
| 2026-07-01 | 5/4/1 | 6/3/1 | 5/0/5 | 5/5/0 |
| 2025-04-01 | 6/4/0 | 5/4/1 | 5/0/5 | 8/2/0 |

These three representative months were exercised in both browser themes and
independently reconciled. Complete authorized rows and reasons are in
[department results](evidence/pq15/enhancement/department_results.json).
The source target audit covers all 18 source months. Historical cash snapshots
and protected attrition/headcount comparisons remain genuinely unavailable.

## 11. Eight-link navigation verification

All eight Explore actions and return paths passed in the real application.
Workforce, attendance and payroll preserve the selected month; annual attrition
opens its supported 12-month window; P&L uses the reporting month; tasks use
the ending sprints and a team-at-a-time detail page; receivables retains its
fixed snapshot and independent cash controls. Existing destinations, state keys,
page order and Workforce default are unchanged. Buttons remain below all card
content. Receipt: [navigation](evidence/pq15/enhancement/light/browser_checks.json).

## 12. Desktop/mobile and light/dark

Actual Chromium checks used 1440px desktop and 390px mobile with explicit light
and dark theme configurations. No page overflow, clipped value/heading or browser
error was reported. Complete missed lists were checked and additional rows were
opened through their disclosure control. Card ordering, two-row/four-column
desktop layout, responsive stacking, headings, colors and existing navigation
remain. Green/red appears only on evaluated department outcomes; neutral company
statuses have text labels. Numeric arrows do not imply improvement: payroll and
headcount changes remain context dependent.
Minimum measured screen-text contrast was {screen_contrast['light']:.3f}:1 in
light mode and {screen_contrast['dark']:.3f}:1 in dark mode.

Verification used fresh owned servers on 8545/8546. An existing server on 8535
was left running; its cached imported modules did not establish current-code
acceptance. Restart a long-running local app when reviewing imported code changes.

Receipts and screenshots: [light](evidence/pq15/enhancement/light/browser_checks.json),
[dark](evidence/pq15/enhancement/dark/browser_checks.json),
[desktop](evidence/pq15/enhancement/light/executive_desktop.png),
[mobile](evidence/pq15/enhancement/light/executive_mobile.png).

## 13. Updated A4 print evidence

The latest month prints as one A4 landscape page in each theme. July 2026 and
April 2025 additionally print as one page in light mode, covering protected and
missing actuals and larger missed-department lists. All eight values,
target fields, trends, neutral company statuses, reporting month and four
supporting achievement summaries remain. Print uses short attention-name lists
with an explicit additional-miss count; every authorized amount/list remains
available interactively. It shortens repeated formula/availability context, company budget
gap text and the explanatory movement-strip paragraph; the verified movement
values, company budget baseline, M04 monthly distinction, M18 naming/formula
explanation, M21 snapshot scope and M22 sample-feed scope remain.

Print-only spacing was corrected and empty button wrappers removed from flow;
the established value/status font sizes, A4 margins and screen layout remain.
The initial two-page output was rejected. Final PDFs, normal/grayscale renders
were inspected; two independent readers check page count, dimensions, margins
and minimum status text size. [Current PDF](evidence/pq15/enhancement/light/executive_a4.pdf),
[print proof](evidence/pq15/enhancement/print_review.json).
All four inspected PDFs have status text at least {status_font:.3f} points.

## 14. Automated tests and numerical verification

| Check | Exact final result | Receipt |
|---|---|---|
| Focused scorecard tests | 62 passed, 0 failures/errors/skips; 82.345 s | [JUnit](evidence/pq15/enhancement/focused_tests.xml) |
| Targeted scorecard/PQ-10/dashboard regression | 153 passed, 0 failures/errors/skips; 177.378 s | [JUnit](evidence/pq15/enhancement/targeted_tests.xml) |
| Complete repository regression | 1424 passed, 0 failures/errors/skips; 4058.065 s | [JUnit](evidence/pq15/enhancement/regression_tests.xml) |
| Independent numerical oracle | 589 comparisons, 0 mismatches; 3 months | [Numerical proof](evidence/pq15/enhancement/verification.json) |
| Original source / warehouse / coverage | 373 checks passed | [Source proof](evidence/pq15/enhancement/target_source_audit.json) |

Counts overlap; do not add them. Tests extend all previous PQ-15 cases and check
category ordering, source goals, directions/equality, missing/protected inputs,
unique populations, complete counts/misses, escaping and separate monthly/annual
semantics. A new HTML test initially compared a raw ampersand with correctly
escaped output; the assertion was corrected. The independent verifier initially
assumed M09 had a department column; its payroll oracle now uses the governed
M10 cost numerator, which the unchanged payroll service reconciles to M09,
never M10's per-employee rate. Initial failures remain in ignored logs; none is
represented as a completed pass.

Fresh full regression covers the final code. Earlier focused/targeted receipts
also document the source and presentation checks before print-only refinement.
All source calculations, equality rules and actuals are unchanged by printing.

## 15. Privacy and regression preservation

The existing authentication, signed-generation/source/code validation, quality
checks and disclosure ledger remain active. Supporting rows are exactly the
authorized PQ-10 result, not raw employee or salary records. Protected actuals
remain NULL and unevaluated; no miss list is inferred from restricted raw values.
The M04 reconstruction guard and M22 native task-cell proofs remain unchanged.

Preservation passed: 426 tracked files, 102
protected private artifacts unchanged, 5407
prior disclosure rows retained, 71 prior review files checked,
and 216 original company card fields unchanged. Previous dashboard
and test files are unchanged. Original evidence receipts are not overwritten.
Git HEAD/index and branch are unchanged, no files staged, and `git diff --check`
passed. [Preservation receipt](evidence/pq15/enhancement/preservation.json).

The eight links exercise seven prior page destinations; Budget, Cross-Department,
AI and Definitions were additionally revisited without exceptions, covering all
eleven preceding pages. [Existing pages](evidence/pq15/enhancement/light/existing_pages.json).
The actual global quality gate remains `BLOCK` for the current AI-feed limitation;
this remains authenticated internal review, not production certification.

## 16. Remaining issues and limitations

- Official company goals and amber policy are unavailable. Eight company status
  fields remain neutral; department successes do not make the company green.
- Privacy-protected M04/attendance values and absent task targets stay unevaluated.
  Not-evaluated counts are not failures and do not expose withheld percentages.
- Source actuals end September 2026. M21 has only the 30 September snapshot;
  M22 is a sample board. No forecast or invented historical comparison fills gaps.
- Empirical first-time two-minute comprehension remains NOT VERIFIED. Mobile
  cards stack and require scrolling. The reproducible human-testing procedure in
  the [earlier audit](pq15_final_acceptance_audit.md) remains applicable; this
  engineering/browser run is not a human study.

## 17. Requirement-by-requirement acceptance

All fifteen requested enhancement verification checks and three design/workflow/
documentation checks passed with the receipts
above. The full original PQ-15 remains **47 PASS / 3 PARTIAL**: P17 and P43 are
blocked by official source policy; P27's empirical component is unverified.

| Check | Verdict | Requirement and evidence |
|---|---|---|
| E01 | PASS | Four visible categories in the required order on eight cards: Browser DOM/order/visibility checks and focused HTML tests. |
| E02 | PASS | Official department targets equal source records: Original CSV/workbooks/raw/dw/metrics audit and independent oracle. |
| E03 | PASS | Achievement counts are complete and correct: Independent counts reconcile ten unique populations for each supporting summary. |
| E04 | PASS | Accurate missed departments and full authorized lists: Oracle list equality; browser verifies every row and expands additional misses. |
| E05 | PASS | Actual/target amounts match governed sources: Native M04/M13/M22 components and M10 cost numerator; budgets/targets from source CSV. |
| E06 | PASS | Higher/lower directions and equality: Existing source-bound boundary tests; zero discretionary tolerance. |
| E07 | PASS | Missing targets/actuals never produce false failure: NO_TARGET / NOT_EVALUATED preserved and counted separately from evaluated results. |
| E08 | PASS | M04 supporting checks are separate from M05: No M05 target; separate M04 heading, denominator, monthly goal and tests. |
| E09 | PASS | Budget comparisons are distinct from KPI targets: Separate budget title/source; Other departments pool retained. |
| E10 | PASS | Month selection refreshes all relevant fields: Sep/Jul 2026 and Apr 2025 numerical and browser checks. |
| E11 | PASS | Eight Explore links and supported context: Eight real destination/return pairs in the light browser receipt. |
| E12 | PASS | Prior PQ-01 through PQ-14 behavior preserved: Complete regression, eleven prior page destinations and protected-file hashes. |
| E13 | PASS | Desktop/mobile have no overflow: 1440px / 390px checks, labels/value clipping checks and inspected screenshots. |
| E14 | PASS | Light/dark readability: Explicit theme configurations, measured contrast and visual inspection. |
| E15 | PASS | One legible A4 landscape page: Actual Chromium PDFs, two readers, margins/status font and grayscale inspection. |
| E16 | PASS | Approved page structure and eight-card design preserved: Original headings/order/destinations, protected file hashes and genuine screenshots. |
| E17 | PASS | Git workflow and owner review boundary preserved: Unchanged HEAD/index/branch, zero staged files; no publication operations. |
| E18 | PASS | Complete eighteen-section handoff and exact evidence: Generated section-count assertion and current artifact manifest. |

Original P01–P50 assessment follows. Unchanged items retain their preserved
implementation evidence; current replacements are linked above. Abbreviations
A/N/T/R/B/P/S refer to plan/numerical/focused/regression/browser/print/preservation
receipts in the original handoff and earlier audit.

| Requirement | Verdict | Evidence / limit |
|---|---|---|
| P01 | PASS | Preserved/rechecked evidence: Preserved implementation evidence: Independent engineering, source audit, implementation and actual acceptance; A/N/T/B/P. |
| P02 | PASS | Preserved/rechecked evidence: Preserved implementation evidence: Repository/navigation/source/service/style/test inspection before implementation; A and sections 5/9. |
| P03 | PASS | Preserved/rechecked evidence: Preserved implementation evidence: Correct workspace and expected task-15 branch; clean initial worktree, read-only Git inspection; S. |
| P04 | PASS | Preserved/rechecked evidence: Preserved implementation evidence: Official overview/playbook/dictionaries/targets read; explicit prior acceptance plan; A. |
| P05 | PASS | Preserved/rechecked evidence: Preserved implementation evidence: Previous sources/pages/tests/history preserved; existing-page browser checks, R/S. |
| P06 | PASS | Preserved/rechecked evidence: Preserved implementation evidence: No branch, stage, commit, push, pull, merge, reset, PR or publication action; S. |
| P07 | PASS | Preserved/rechecked evidence: Preserved implementation evidence: All 28 official metric views audited for definitions, grain, units, coverage and privacy; eligibility JSON. |
| P08 | PASS | Preserved/rechecked evidence: 373 fresh source checks: original/repository CSV and workbooks, raw/dw/metrics equality; full denominator coverage audited. |
| P09 | PASS | Preserved/rechecked evidence: Preserved implementation evidence: Existing functional pages mapped and exercised; sections 12/15, B. |
| P10 | PASS | Preserved/rechecked evidence: Preserved implementation evidence: Eligibility matrix includes all 28 candidates, sources/coverage, target fields/rules and destinations. |
| P11 | PASS | Preserved/rechecked evidence: Preserved implementation evidence: Exactly eight official dictionary KPIs with balanced company coverage; T and section 3. |
| P12 | PASS | Preserved/rechecked evidence: Preserved implementation evidence: Eight one-sentence business justifications; section 3 and source mappings. |
| P13 | PASS | Preserved/rechecked evidence: Preserved implementation evidence: Five retained and three removed, with overlap/coverage/actionability tradeoffs; section 4. |
| P14 | PASS | Preserved/rechecked evidence: Preserved implementation evidence: Headline actuals exclusively governed views/reusable component rollup; N/T, section 5. |
| P15 | PASS | Preserved/rechecked evidence: Validated source targets retained; covered sample-feed benchmark uses exact eligible-task population, never an approved company goal. |
| P16 | PASS | Preserved/rechecked evidence: Preserved implementation evidence: Correct stocks, components, windows, exact money and native privacy grains; N/T. |
| P17 | PARTIAL | No official company goals or amber policy. All eight company statuses remain neutral; authorized department results are separate. |
| P18 | PASS | Preserved/rechecked evidence: Exact absent fields/keys and uncovered D00 population documented; benchmark and official goal statuses remain distinct. |
| P19 | PASS | Preserved/rechecked evidence: Preserved implementation evidence: Exact prior calendar month per metric, pp/absolute changes, protected/zero cases; N/T/B. |
| P20 | PASS | Every card visibly orders Value / Target / Trend / Company status / Explore; native supporting summaries remain separate. |
| P21 | PASS | Preserved/rechecked evidence: Preserved implementation evidence: Consistent INR cents, counts, percent and pp formatting with signed changes; T/B. |
| P22 | PASS | Preserved/rechecked evidence: Preserved implementation evidence: Real 18-month selector/latest-source default, refreshed actuals/targets/statuses/trends; N/B. |
| P23 | PASS | Preserved/rechecked evidence: Preserved implementation evidence: IDs, views, definitions, grains, source windows, target records/rules and destinations in expander; sections 5–6/12. |
| P24 | PASS | Preserved/rechecked evidence: Preserved implementation evidence: All eight real detail actions function through Streamlit navigation; B. |
| P25 | PASS | Preserved/rechecked evidence: Preserved implementation evidence: Supported month/window/sprint context and return verified; differing M05/M22/M21 detail semantics disclosed; B/section 12. |
| P26 | PASS | Preserved/rechecked evidence: Preserved implementation evidence: Existing navigation and Workforce default preserved; pending state applied after old-widget cleanup; app/source/B. |
| P27 | PARTIAL | Decision information improved and browser-verified; empirical first-time two-minute comprehension remains NOT VERIFIED. |
| P28 | PASS | Preserved/rechecked evidence: Preserved implementation evidence: Desktop two-row/four-column cards with readable consistent units; genuine desktop evidence. |
| P29 | PASS | Preserved/rechecked evidence: Preserved implementation evidence: Explicit light/dark configurations, PulseIQ typography/cards and measured contrast; B/section 10. |
| P30 | PASS | Preserved/rechecked evidence: Preserved implementation evidence: Scoped A4 landscape print CSS hides chrome/controls and retains essential content; P. |
| P31 | PASS | Preserved/rechecked evidence: Preserved implementation evidence: Actual Chromium output is one legible A4 page per theme, with margin/text checks and inspected renders; P. |
| P32 | PASS | Neutral company text and separate green/red department labels; inspected grayscale A4 proofs. |
| P33 | PASS | Preserved/rechecked evidence: Preserved implementation evidence: Dynamic verified movement strip, unit-aware ranking and no causal claims; N/T/B. |
| P34 | PASS | Preserved/rechecked evidence: Preserved implementation evidence: Default has eight observed actuals; earlier gaps investigated as signed disclosure/snapshot limitations; N/T/section 17. |
| P35 | PASS | Preserved/rechecked evidence: Preserved implementation evidence: Desktop/mobile logical stacking with no report overflow or value/heading clipping; B. |
| P36 | PASS | Preserved/rechecked evidence: Preserved implementation evidence: Existing minimum-population, authorization, quantitative and count-history rules reused; T/N/S. |
| P37 | PASS | Preserved/rechecked evidence: Preserved implementation evidence: No forecasts populate actuals; source cutoff and fixed snapshot remain explicit; N/B. |
| P38 | PASS | Preserved/rechecked evidence: Preserved implementation evidence: Missing constituents, invalid periods/targets, duplicates, zero denominators and delayed/freshness states handled; T and existing source validation. |
| P39 | PASS | Preserved/rechecked evidence: Preserved implementation evidence: Existing DuckDB/Streamlit/services/dependencies reused; scoped modular code and no application dependency addition; section 9. |
| P40 | PASS | 62 focused and 153 targeted tests passed; counts overlap. |
| P41 | PASS | Fresh complete regression: 1424 passed, zero failures/errors/skips. |
| P42 | PASS | 589 independent comparisons, zero mismatches; three months, native target actuals/counts/lists and budget variances. |
| P43 | PARTIAL | Strict source-backed met/missed/equality and unavailable cases verified. No real official amber case can be supplied. |
| P44 | PASS | Fresh explicit light/dark desktop/mobile, three months, complete expandable missed lists and eight real navigation/return pairs. |
| P45 | PASS | New screenshots, actual one-page A4 PDFs and two-reader print checks; historical receipts retained. |
| P46 | PASS | README, original handoff and this eighteen-section enhancement handoff updated with exact source results and limitations. |
| P47 | PASS | Focused/full tests, independent numerical checks, browser/print review, compile, diff hygiene and preservation passed. |
| P48 | PASS | Preserved/rechecked evidence: Preserved implementation evidence: This handoff has all eighteen requested sections. |
| P49 | PASS | All fifty original requirements reassessed, plus all fifteen requested enhancement verification checks. |
| P50 | PASS | Preserved/rechecked evidence: Preserved implementation evidence: Ordinary failures independently diagnosed/fixed; precise residual limits and commit/PR suggestions provided; no publication. |

## 18. Recommended commit message and PR description

Suggested commit: `feat(scorecard): surface authorized department target and budget outcomes`

Suggested PR title: `Make executive KPI targets and department attention areas explicit`

Suggested description:

> Executive cards now consistently show value, target, trend and company status.
> Attendance/task targets, supporting M04 monthly attrition checks and authorized
> payroll budget groups show outcome counts and only missed-department details.
> Company goals remain unconfigured and neutral; monthly targets never score
> annual attrition. Preserve existing values, privacy, navigation and layout,
> with compact verified one-page A4 output and updated numerical/browser/test
> evidence. Official company policy and empirical two-minute testing remain open.

These are suggestions only. All changes remain uncommitted and unstaged on
`task-15-executive-company-health-scorecard`. No branch creation/switch, stage,
commit, push, merge, rebase, reset or PR operation was performed. Owned
verification servers are stopped; the pre-existing 8535 server was not stopped.

Current [acceptance receipt](evidence/pq15/enhancement/acceptance.json) and
[artifact hashes](evidence/pq15/enhancement/artifact_manifest.json) bind the review
materials. They are verification evidence, not business policy certification.
