# PQ-15 final acceptance investigation

Audit date: 6 November 2026. **Overall acceptance: PARTIAL.** This report
supersedes the implementation handoff's blanket treatment of applicable targets.
It preserves the distinction between explicit official company goals, source
department goals, derived population benchmarks, and budget baselines.

The investigation found one correction: M22's supplied sample task feed has
complete department-target coverage. Its source-derived benchmark is 80% under
the documented denominator-weighted rule below. The card now displays that
benchmark and its met/missed status. There are still **zero explicit official
company targets for the eight KPIs**, no official amber bands, and no empirical
first-time-user usability test.

## Eight-KPI target availability

The period is April 2025–September 2026 unless a snapshot is specified. An
official company goal must apply to the actual KPI definition, period and
population; a similarly named source field does not suffice.

| KPI | Explicit official company target | Relevant source configuration at another grain | Valid aggregation and implemented result |
|---|---|---|---|
| M01 Headcount | Missing | No headcount target field or hiring-plan target table in the supplied kit | No target to sum; remains unscored. Counts and their changes are context dependent. |
| M05 Rolling annual attrition | Missing | M04 monthly department attrition target: ≤1%, 180 rows | Incompatible definition: monthly exits/opening headcount versus trailing exits/average closing headcount. Neither averaging monthly rates nor multiplying 1% by 12 creates an official M05 target. Even a derived annual allowed-exit benchmark would require all twelve months' opening-headcount components and complete target coverage including D00; D00 has no monthly target. Remains unscored. |
| M13 Attendance | Missing for the complete company population | ≥0.94 ratio = ≥94%, 180 department-month targets for D01–D10 | For a completely covered population, the equivalent benchmark is `SUM(scheduled_days × target_ratio) / SUM(scheduled_days)`. D00 has positive scheduled days in all 18 company months and no target. No valid complete-company benchmark can be formed. Native department checks are retained; no renormalization that drops D00. |
| M22 Task completion | No explicit approved whole-company goal | ≥80%, 162 targets: D01–D09 ×18 months. D10's 18 task targets are NULL; D00 has no row | **Valid derived sample-feed benchmark: ≥80%.** All represented task departments are D01–D09. All positive eligible-task denominators are covered in every month. Use the eligible-task-weighted rule below; show met/missed for the supplied feed only. This does not certify complete company delivery coverage. |
| M09 Employer payroll cost | No `kpi_targets` goal | Payroll budgets: 198 department-month amounts, all D00–D10 ×18 months | Additive INR budgets can be summed across the same departments/month as employer cost. September baseline INR 56,161,000.00; actual minus baseline INR −641,378.13. Existing companion comparison is correct and retained. A budget baseline is not evidence of an approved revision or a company health tolerance. |
| M17 Net profit | Missing | No profit target field or supplied profit-plan table | No configured target; remains unscored. Higher is better governs trend interpretation only. |
| M18 Operating margin | Missing | No margin target field or supplied margin-plan table | No configured target or denominator-weighted target policy; remains unscored. The official definition is net profit/revenue, including interest income. |
| M21 Overdue receivables | Missing | No overdue-balance ceiling or collections target | Remains unscored. The actual is a 30 September 2026 snapshot; no prior snapshot exists for MoM comparison. Zero is not an implied official target. |

### Exact evidence and search boundary

Reproduction: `.venv\Scripts\python.exe scripts/audit_pq15_targets.py`.
The [machine source audit](evidence/pq15/final_audit/target_source_audit.json)
contains original paths, SHA-256 hashes, all source-field values/NULL keys,
workbook sheet inventories and headers, configuration-text inspection, warehouse
schemas, official metric definitions, and all 18 months of denominator coverage.

The original file is
`E:\Fobes skill\official working kit\03_Data\csv\kpi_targets.csv`, SHA-256
`9dbc8d191155e1455ed3569dad4f5f5f54eb226656d0115bdbd8197a6a80e15f`.
It equals the [repository CSV](../03_Data/csv/kpi_targets.csv) byte for byte.
Its header (line 1) is exactly:

```text
month,department_id,attendance_rate_target,overtime_share_target_pct,attrition_monthly_target_pct,task_completion_target_pct
```

Lines 2–181 contain exactly 180 unique month/department keys, D01–D10 ×18
months. There is no `ALL`, `COMPANY`, D00, annual-attrition, headcount, profit,
margin, overdue-balance, amber, warning-width, weight, approval, or company-policy
field. D10's task field is empty in lines 11, 21, …, 181, exactly 18 NULLs.
Attendance, overtime and monthly attrition have no NULL target fields.

Both original and repository workbook `kpi_targets` sheets agree on every key,
numeric value and NULL with the CSV. Every sheet name/header was inspected;
README, data dictionary, metric dictionary, contracts, DQ catalogue and target
configuration cells were searched for target/status rules. The original overview,
playbook, starter SQL/scripts and working templates were also inspected. They
require targets and traffic lights but supply no additional KPI bands or company
goal policy. AI anomaly-model thresholds, DQ tolerances and privacy minimum-group
thresholds are unrelated to KPI health bands.
These findings describe the supplied kit and checkout; they do not establish
that a company owner has no policy outside these materials.

The [data dictionary](../03_Data/csv/data_dictionary.csv), lines 329–334,
describes only the same six target columns. Its generic department description
mentions D00–D10; actual keys contain ten departments, not eleven. The
[metric dictionary](../03_Data/csv/metric_dictionary.csv) distinguishes M04's
monthly denominator from M05's annual denominator. Neither file supplies amber
thresholds. [Team mappings](../03_Data/csv/dim_team.csv) cover 16 teams in
D01–D09 only; no D00/D10 task population is silently discarded from M22.

The source audit also compares every key/value/NULL in the original CSV with
the current signed generation's `raw.kpi_targets`, PQ-10 `dw.kpi_targets`, and
reusable `metrics.kpi_targets`. All three agree. `src/budget_warehouse.py`
independently validates schema, uniqueness, dates, decimal ranges, dimension
references, workbook/raw agreement and signed generation/source integrity.
No target was lost during ingestion, warehouse construction or lookup.
The governed SQL was also inspected directly: [M04](../sql/metrics/M04.sql)
uses opening headcount, [M05](../sql/metrics/M05.sql) uses a complete calendar
12-month window, [M13](../sql/metrics/M13.sql) exposes scheduled-day components,
and [M22](../sql/metrics/M22.sql) exposes distinct eligible tasks per team/sprint
with `SAMPLE_TASK_FEED` scope and provisional availability. Those components,
not displayed percentages, establish the aggregation rules above.

## Official rules, derived rules and missing thresholds

The source provides numeric target values and metric dictionary directions:

| Source metric | Unit conversion | Meets target, including equality | Misses target | Official amber width |
|---|---|---|---|---|
| M13 attendance | Source ratio ×100 to percent | Actual ≥94% | Actual <94% | Absent |
| M22 task completion | Source already percent | Actual ≥80% | Actual <80% | Absent |
| M04 monthly attrition | Source already percent | Actual ≤1% | Actual >1% | Absent |
| M11 overtime | Source already percent; D01–D05/D10 0.5%, D06–D09 3% | Actual ≤department target | Actual >department target | Absent |

Those are supported directional comparisons, not a supplied three-band colour
specification. PQ-15 uses text plus green for met and red for missed, with zero
discretionary tolerance. Missing target ⇒ `NO_TARGET`; a supplied target with
an unavailable/protected actual ⇒ `NOT_EVALUATED`. Neither is a success or failure.
No overall company score or composite weighting rule is supplied.

PQ-10's [comparison function](../src/budget_metrics.py) is reusable at a
compatible grain: it compares actual and target in percent, respects direction
and equality, and separates missing target from missing actual. Its default
amber widths are **1 pp attendance, 0.1 pp overtime, 0.1 pp monthly attrition,
5 pp tasks**, with a configurable 0–5 multiplier. The PQ-10 page and methodology
explicitly call these engineering display choices. They are existing software
rules, not missing code and not official source policy. PQ-15 correctly reuses
the authenticated native comparisons with `amber_scale=0`. Copying the default
amber values into an "official" executive policy would be incorrect.

### Defensible M22 aggregation

For every disjoint team/sprint cell ending in the selected month, let `n` be
non-cancelled eligible tasks and `t` its department's source target percent:

```text
Actual percent = 100 × SUM(Done tasks) / SUM(n)
Derived sample-feed benchmark percent = SUM(n × t) / SUM(n)
```

Every positive `n` must have a finite valid source target. A missing mapping,
missing/invalid weight, missing positive-weight target or zero total denominator
produces no derived benchmark. Zero-weight departments require no invented
target. This is a ratio-of-components rule; department or team percentages are
never averaged equally. It aggregates required Done-task equivalents across
the same population as the actual. All covered department targets are currently
80%, so the result is exactly 80% in all 18 months. Meeting the aggregate
benchmark does not prove every department meets its own goal; the existing
department checks remain visible.

This rule is an explicitly documented analytical derivation, **not a newly
discovered official company policy**. The card says "Sample-feed benchmark"
and "no official company goal". Its benchmark status is separate from the
unchanged official `target=None`, `status=NO_TARGET` fields and zero evaluated
official company goals. No M04 target is mapped to M05, no D10 target is assigned
to the D00+D10 financial pool, and no official amber status is produced.

## Corrections and preservation

- Corrected the overly broad assumption that absence of an explicit company row
  prevents every applicable target comparison. M22 now shows the completely
  covered sample feed's source-derived 80% benchmark and strict met/missed status.
- Added a coverage-checked denominator-weighted helper and tests for unequal
  weights, uncovered populations, NULL/nonfinite/invalid targets and weights,
  zero denominators, and honest scope. No company goal or amber threshold is
  synthesized.
- Updated target traceability and summary copy to explain the limited benchmark.
  Actuals, trends, eight cards, ordering, navigation, styling, print CSS, and all
  prior dashboard implementations remain intact.
- Added output-directory arguments to existing verification/capture scripts so
  new audit evidence does not overwrite the original implementation receipts.
  Existing tests remain; their blanket "all rendered cards unscored" assertions
  now distinguish seven unscored cards from the one scoped benchmark comparison.

## Remaining source limitations

Seven selected actual populations have no applicable complete-company target;
M22 has a usable sample benchmark but no approved whole-company goal. Official
amber widths, severity ranking, composite company-score weights and approval
history are absent. These require an owner-provided policy with metric ID,
population, period, units, direction and threshold semantics. They cannot be
resolved by changing SQL or selecting a permissive colour.

Source actuals end September 2026. M21 remains snapshot-only. M22 represents a
sample task board, not guaranteed complete company delivery. Some historical
headcount/attrition values or comparisons remain withheld by the signed
disclosure guard. Current AI freshness keeps the global quality gate `BLOCK`;
the scorecard's unrelated governed actuals are available for authenticated
internal review. None of these limitations was weakened for acceptance.

## Executive usability reassessment

This is an engineering walkthrough and browser inspection. **No first-time
human participant was tested, so two-minute comprehension is NOT VERIFIED.**

For the default September view, a supported reading is: net profit remains
positive at INR 14,985,979.13 but falls INR 7,140,667.63 MoM; margin falls
8.49 pp to 18.67%. Attendance improves 0.94 pp to 95.19%, while Customer
Support (92.43%) and Finance & Accounts (88.87%) miss their native 94% targets.
Sample-feed task completion falls 0.19 pp to 85.63% while meeting its derived
80% benchmark. Headcount rises 14 and payroll rises INR 6,123,701.63; those
changes need operating context. Overdue balances are INR 27,110,866.00 at the
fixed snapshot, with no supported MoM change or official severity threshold.
These are supported observations, not an official overall health rating or a
claim that a first-time participant discovered them within two minutes.

| First-time-viewer objective | Observable support and September interpretation | Finding |
|---|---|---|
| Identify reporting month | Labelled selector plus "September 2026" report heading; month changes update all supported content | Supported by browser checks; human discovery time unmeasured |
| Understand overall performance | Eight actuals, prior values, directions and a prominent explanation that overall health is unscored. Positive profit does not imply every KPI is healthy | Evidence can be read; overall target-based judgement is blocked by missing policy |
| Identify attention areas | Profit and margin deterioration appear in the movement strip; attendance card retains below-target department counts. Overdue exposure is visible but has no official severity threshold | Supported for observed changes and native misses; no fabricated cross-unit priority score |
| Identify improvements/deterioration | Attendance improves; task completion, profit and margin worsen. Headcount/payroll increases are context dependent. Protected attrition prior and absent receivables history say MoM unavailable | Supported by actual text/value checks; human comprehension unmeasured |
| Locate investigation links | Every card has a labelled Explore action; eight action/return pairs retain supported period context; target detail links to PQ-10 | Supported by navigation checks; unaided human click choice unmeasured |

The task benchmark can be met while task completion deteriorates MoM; status
and trend answer different questions. Profit and margin describe related
performance and should not be counted as two independent causes. The movement
strip compares absolute changes within rates, INR and counts; it is not an
official business-severity ranking. A first-time viewer's understanding of
these distinctions is part of the pending human test.
The attention strip follows all eight cards. On the 390px mobile layout those
cards stack, so reaching that strip requires several scrolls; it is not all
visible in the initial viewport. This is a discoverability limitation to test,
not evidence of failed responsive rendering or a reason to redesign the
accepted layout during this audit. The human procedure must record viewport
and must not extrapolate a desktop result to mobile.

### Reproducible 120-second human test

1. Recruit a founder/manager who has never seen this dashboard or its handoff.
   Record prior finance/HR analytics experience. Do not use its implementer as
   the first-time participant. Use authorized access and the default September
   month; let loading finish before starting the timer.
2. Give only this prompt: "Using this page, tell me the reporting month, what
   you can conclude about company performance, two areas to investigate, one
   KPI that improved and one that deteriorated, and open the detail page for
   one area you chose." No tutorial, hints or coaching during the 120 seconds.
3. Record elapsed time to each answer and first correct detail click, verbatim
   answers, wrong clicks, requests for help, and whether the user mistakes the
   sample benchmark for an official whole-company rating. Optional think-aloud
   comments must not become hints. Stop the timed portion at 120 seconds.
4. Predeclare success: correct month; a supported performance statement that
   acknowledges the absent overall target-based rating; two source-supported
   concerns (e.g. profit/margin deterioration, native attendance misses, or
   collection exposure with its missing severity policy acknowledged); correct
   comparable improvement/deterioration; and a relevant detail page reached,
   all unaided within 120 seconds. Record each objective separately. An
   incomplete task or an invented company rating fails that objective.
5. After timing, ask what was unclear and whether targets, trends and scoped
   benchmarks were distinguishable. Save anonymized results, date, viewport,
   selected month, generation and exact reviewed artifact hash. A single
   successful participant is evidence for that participant only; do not infer
   a general completion rate without more independent participants.

No result has been entered for this procedure.

## Updated verification

All results below were run after the correction. Counts overlap and must not
be added together. The original 1,406-test / 258-comparison receipts remain
unaltered historical evidence; the fresh results below supersede them.

| Verification | Exact result | Receipt |
|---|---|---|
| Original-source / warehouse / coverage audit | 373 checks passed, zero failures; all 18 source months | [Source audit](evidence/pq15/final_audit/target_source_audit.json) |
| Targeted scorecard + PQ-10 + existing dashboard tests | 147 passed; 0 failed/errors/skipped; 176.194 s | [JUnit](evidence/pq15/final_audit/targeted_tests.xml) |
| Complete repository regression | 1418 passed; 0 failed/errors/skipped; 2243.623 s | [JUnit](evidence/pq15/final_audit/regression_tests.xml) |
| Independent numerical oracle | 264 comparisons, zero mismatches; Sep/Jul 2026 and Apr 2025 | [Numerical evidence](evidence/pq15/final_audit/verification.json) |
| Browser checks | Both themes, 1440px desktop / 390px mobile, three reporting months; zero browser errors; eight detail links/returns | [Light](evidence/pq15/final_audit/light/browser_checks.json), [dark](evidence/pq15/final_audit/dark/browser_checks.json) |
| A4 output | One A4 landscape page per theme; all eight IDs, values, trends and statuses; text inside printable margins; minimum status text 7.875 pt | [Two-reader print proof](evidence/pq15/final_audit/print_review.json), [current A4 PDF](evidence/pq15/final_audit/light/executive_a4.pdf) |
| Other dashboards | Budget, cross-department, AI and definitions revisited; no exception/browser error | [Existing pages](evidence/pq15/final_audit/light/existing_pages.json) |
| Preservation | 426 tracked files checked; 102 private artifacts unchanged; 5407 prior disclosure rows retained; 216 original card fields unchanged; prior PQ-15 public evidence unchanged | [Preservation](evidence/pq15/final_audit/preservation.json) |
| Compile / diff hygiene | Compile check passed; `git diff --check` passed; no staged files | [Final receipt](evidence/pq15/final_audit/acceptance.json) |

The minimum measured screen-text contrast is
6.581:1 in light mode and
9.227:1 in dark mode.
Print, desktop and mobile renders were inspected. None of these automated or
engineering checks is a first-time-user empirical usability test.

Reproduce serially (do not overlap ledger writers, browser sessions or cloning):

```powershell
.venv\Scripts\python.exe scripts/audit_pq15_targets.py
.venv\Scripts\python.exe -m pytest tests/test_scorecard.py tests/test_budget.py tests/test_workforce_dashboard.py -q --junitxml=docs/evidence/pq15/final_audit/targeted_tests.xml
.venv\Scripts\python.exe scripts/verify_pq15.py --output docs/evidence/pq15/final_audit --logs data/logs/pq15_final_audit
.venv\Scripts\python.exe scripts/capture_pq15.py --output docs/evidence/pq15/final_audit --product-dir data/logs/pq15_final_audit
.venv\Scripts\python.exe scripts/capture_pq15.py --url http://127.0.0.1:8536 --theme dark --skip-links --output docs/evidence/pq15/final_audit --product-dir data/logs/pq15_final_audit
.venv\Scripts\python.exe scripts/verify_pq15.py --print-review --output docs/evidence/pq15/final_audit
.venv\Scripts\python.exe -m pytest -q --junitxml=docs/evidence/pq15/final_audit/regression_tests.xml
```

Browser commands require the authenticated local launcher with the existing
credential and explicit theme settings, as documented in the implementation
handoff. Stop owned servers before finalizing with
`scripts/finish_pq15_audit.py`. Preserve historical receipts when choosing output
paths. Refresh signed source reporting only if its genuine validity checks
require it; this audit did not change the reporting generation or source data.

## Updated acceptance by requirement

**47 PASS; 3 PARTIAL.** P17 and P43 remain blocked by unavailable official
source policy. P27's visual/engineering portion is supported, while its
empirical two-minute portion is **NOT VERIFIED**. No unavoidable data limitation
is counted as a fully satisfied traffic-light requirement. Unchanged entries
below retain their original implementation evidence; fresh receipts above
cover the correction and its regressions.

Original evidence abbreviations: A = acceptance plan, N = numerical checks,
T = focused tests, R = regression, B = browser, P = print, S = preservation.
Their original receipts are linked in the
[implementation handoff](pq15_executive_scorecard.md); current replacements
where applicable are linked in the verification table above.

| Requirement | Current verdict | Evidence and limit |
|---|---|---|
| P01 | PASS | Preserved implementation evidence: Independent engineering, source audit, implementation and actual acceptance; A/N/T/B/P. |
| P02 | PASS | Preserved implementation evidence: Repository/navigation/source/service/style/test inspection before implementation; A and sections 5/9. |
| P03 | PASS | Preserved implementation evidence: Correct workspace and expected task-15 branch; clean initial worktree, read-only Git inspection; S. |
| P04 | PASS | Preserved implementation evidence: Official overview/playbook/dictionaries/targets read; explicit prior acceptance plan; A. |
| P05 | PASS | Preserved implementation evidence: Previous sources/pages/tests/history preserved; existing-page browser checks, R/S. |
| P06 | PASS | Preserved implementation evidence: No branch, stage, commit, push, pull, merge, reset, PR or publication action; S. |
| P07 | PASS | Preserved implementation evidence: All 28 official metric views audited for definitions, grain, units, coverage and privacy; eligibility JSON. |
| P08 | PASS | 373 fresh source checks: original/repository CSV and workbooks, raw/dw/metrics equality; full denominator coverage audited. |
| P09 | PASS | Preserved implementation evidence: Existing functional pages mapped and exercised; sections 12/15, B. |
| P10 | PASS | Preserved implementation evidence: Eligibility matrix includes all 28 candidates, sources/coverage, target fields/rules and destinations. |
| P11 | PASS | Preserved implementation evidence: Exactly eight official dictionary KPIs with balanced company coverage; T and section 3. |
| P12 | PASS | Preserved implementation evidence: Eight one-sentence business justifications; section 3 and source mappings. |
| P13 | PASS | Preserved implementation evidence: Five retained and three removed, with overlap/coverage/actionability tradeoffs; section 4. |
| P14 | PASS | Preserved implementation evidence: Headline actuals exclusively governed views/reusable component rollup; N/T, section 5. |
| P15 | PASS | Validated source targets retained; covered sample-feed benchmark uses exact eligible-task population, never an approved company goal. |
| P16 | PASS | Preserved implementation evidence: Correct stocks, components, windows, exact money and native privacy grains; N/T. |
| P17 | PARTIAL | Source-blocked: no explicit company goals or official amber policy. Native strict checks and derived M22 sample benchmark are verified. |
| P18 | PASS | Exact absent fields/keys and uncovered D00 population documented; benchmark and official goal statuses remain distinct. |
| P19 | PASS | Preserved implementation evidence: Exact prior calendar month per metric, pp/absolute changes, protected/zero cases; N/T/B. |
| P20 | PASS | Eight actual/target/trend/status cards preserved; seven unscored cards plus one clearly scoped sample benchmark status. |
| P21 | PASS | Preserved implementation evidence: Consistent INR cents, counts, percent and pp formatting with signed changes; T/B. |
| P22 | PASS | Preserved implementation evidence: Real 18-month selector/latest-source default, refreshed actuals/targets/statuses/trends; N/B. |
| P23 | PASS | Preserved implementation evidence: IDs, views, definitions, grains, source windows, target records/rules and destinations in expander; sections 5–6/12. |
| P24 | PASS | Preserved implementation evidence: All eight real detail actions function through Streamlit navigation; B. |
| P25 | PASS | Preserved implementation evidence: Supported month/window/sprint context and return verified; differing M05/M22/M21 detail semantics disclosed; B/section 12. |
| P26 | PASS | Preserved implementation evidence: Existing navigation and Workforce default preserved; pending state applied after old-widget cleanup; app/source/B. |
| P27 | PARTIAL | Engineering/browser walkthrough supports five objectives; first-time human two-minute test NOT VERIFIED; reproducible procedure supplied. |
| P28 | PASS | Preserved implementation evidence: Desktop two-row/four-column cards with readable consistent units; genuine desktop evidence. |
| P29 | PASS | Preserved implementation evidence: Explicit light/dark configurations, PulseIQ typography/cards and measured contrast; B/section 10. |
| P30 | PASS | Preserved implementation evidence: Scoped A4 landscape print CSS hides chrome/controls and retains essential content; P. |
| P31 | PASS | Preserved implementation evidence: Actual Chromium output is one legible A4 page per theme, with margin/text checks and inspected renders; P. |
| P32 | PASS | Preserved implementation evidence: Status colors have meaningful text; neutral company states and readable grayscale proofs; B/P. |
| P33 | PASS | Preserved implementation evidence: Dynamic verified movement strip, unit-aware ranking and no causal claims; N/T/B. |
| P34 | PASS | Preserved implementation evidence: Default has eight observed actuals; earlier gaps investigated as signed disclosure/snapshot limitations; N/T/section 17. |
| P35 | PASS | Preserved implementation evidence: Desktop/mobile logical stacking with no report overflow or value/heading clipping; B. |
| P36 | PASS | Preserved implementation evidence: Existing minimum-population, authorization, quantitative and count-history rules reused; T/N/S. |
| P37 | PASS | Preserved implementation evidence: No forecasts populate actuals; source cutoff and fixed snapshot remain explicit; N/B. |
| P38 | PASS | Preserved implementation evidence: Missing constituents, invalid periods/targets, duplicates, zero denominators and delayed/freshness states handled; T and existing source validation. |
| P39 | PASS | Preserved implementation evidence: Existing DuckDB/Streamlit/services/dependencies reused; scoped modular code and no application dependency addition; section 9. |
| P40 | PASS | Fresh targeted tests: 147 passed, including scorecard, PQ-10 and dashboard regressions; weighted coverage edge cases added. |
| P41 | PASS | Fresh complete regression: 1418 passed, zero failures/errors/skips; original tests preserved. |
| P42 | PASS | Fresh independent oracle: 264 comparisons, zero mismatches, three months; derived benchmark/status included. |
| P43 | PARTIAL | Source-backed directional/equality/missing cases pass. Official amber cases remain source-blocked; configurable PQ-10 bands are not official. |
| P44 | PASS | Fresh light/dark desktop/mobile and three-month captures; eight navigation/return pairs; four additional dashboards checked. |
| P45 | PASS | Fresh screenshots, actual one-page A4 PDFs, grayscale proofs and two-reader margin/font checks; historical evidence preserved. |
| P46 | PASS | Updated handoff/README and final audit include eight-KPI matrix, exact source proof, correction, limitations and human procedure. |
| P47 | PASS | Scoped source review, compile check, targeted/full regression, independent oracle, browser/print and preservation checks completed. |
| P48 | PASS | Preserved implementation evidence: This handoff has all eighteen requested sections. |
| P49 | PASS | All fifty requirements reassessed; official policy blockers and empirical usability limit explicitly separated from passing behavior. |
| P50 | PASS | Preserved implementation evidence: Ordinary failures independently diagnosed/fixed; precise residual limits and commit/PR suggestions provided; no publication. |

The [machine acceptance receipt](evidence/pq15/final_audit/acceptance.json)
records the same fifty verdicts and exact verification counts. The
[audit artifact manifest](evidence/pq15/final_audit/artifact_manifest.json)
records current review-file hashes; the original implementation manifest and
historical evidence remain unchanged.

All changes are **uncommitted and unstaged** on
`task-15-executive-company-health-scorecard`. No commit, push, merge, PR,
branch switch or other Git publication operation was performed. Temporary local
servers are stopped. The owner can review the scoped correction and receipts;
complete acceptance still requires official policy and a recorded human test.
