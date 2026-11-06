# PQ-15 final department-status and A4 correction

## 1. Executive summary

The correction is verified for owner review. Overall original PQ-15 acceptance remains **PARTIAL: 47 PASS / 3 PARTIAL**. Department achievements and budget exceptions now lead the cards; factual observations replace repetitive company-status badges. No company health score or new policy is inferred. The mandatory A4 requirement is **PASS**: four actual live-browser PDFs each contain one landscape A4 page, reviewed as rendered images, including September and longer-list July. Empirical first-time two-minute usability remains **NOT VERIFIED**.

## 2. Modified files

- `tests/test_scorecard.py`
- `docs/pq15_executive_scorecard.md`
- `assets/scorecard.css`
- `pages/12_Executive_scorecard.py`
- `src/scorecard_ui.py`
- `scripts/capture_pq15.py`
- `README.md`
- `scripts/verify_pq15.py`
- `scripts/finish_pq15_correction.py`
- `docs/pq15_final_correction.md`
- `docs/evidence/pq15/correction/`

Only the listed presentation, verification, tests and documentation changed in this correction. CompanyScorecardService, its arithmetic module, PQ-10, governed SQL, source data and prior public evidence are unchanged.

## 3. Before and after

Previously every card emphasized “Target: Not configured” and “Company status: Neutral · Unscored.” Cards now show applicable source department targets or clearly labeled payroll budgets. M13/M22 lead with **Department target status**; M05 separately labels **Department monthly attrition targets (M04)**. M09 leads with **Department budget performance**. M01/M17/M18/M21 show factual observations or movements in neutral ink. The page-level policy disclosure appears once and precise source lineage remains in the existing trace expander. All cards retain Value → Target → Trend → Status → Explore.

## 4. All eight cards and target availability

| KPI | September actual | Applicable target / reference | Primary status |
|---|---|---|---|
| M01 Headcount | 441 | No staffing target | Workforce movement: +14 employees vs previous month; context dependent. |
| M05 Rolling annual attrition | 13.88% | No annual goal; supporting M04 monthly ≤1% | 8 achieved / 0 missed / 2 not evaluated |
| M13 Attendance | 95.19% | Official department attendance ≥94% | 7 achieved / 2 missed / 1 not evaluated |
| M22 Task completion | 85.63% | Official department task completion ≥80%; sample feed | 9 achieved / 0 missed / 1 not evaluated |
| M09 Employer payroll cost | INR 55,519,621.87 | Payroll budget INR 56,161,000; 10 authorized groups | 7 within / 3 over budget / 0 not evaluated |
| M17 Net profit | INR 14,985,979.13 | No profit target | Profit decreased by INR 7,140,667.63 vs previous month. |
| M18 Operating margin | 18.67% | No margin target; net profit/revenue | Margin decreased by 8.49 percentage points vs previous month. |
| M21 Overdue receivables | INR 27,110,866.00 | No overdue ceiling; fixed 30 Sep snapshot | Overdue exposure: INR 27,110,866.00 unpaid past due at 30 Sep 2026. |

No explicit official company goal exists for any of the eight headline KPIs. Department percentages are never treated as company goals or averaged across uncovered populations. Different configured targets render as a numerical range, with precise policy in exception rows. There is no fabricated headcount, annual attrition, profit, margin or collections goal.

## 5. September department achievement

**M13 · Attendance**

**7 achieved; 2 missed; 1 not evaluated.**

Native department targets; D00 has no target. Protected actuals stay unevaluated.

| Department / authorized group | Actual | Target |
|---|---|---|
| Customer Support | 92.43% | 94.00% |
| Finance & Accounts | 88.87% | 94.00% |

**M22 · Task completion**

**9 achieved; 0 missed; 1 not evaluated.**

Supplied sample task feed only; D10 has no applicable target or task team.

No authorized evaluated department misses its target in this month. Not-evaluated rows are not classified as failures.

**Supporting M04 · Monthly attrition (separate from M05)**

**8 achieved; 0 missed; 2 not evaluated.**

Monthly exits / opening headcount; not an M05 target. Protected counts stay unevaluated.

No authorized evaluated department misses its target in this month. Not-evaluated rows are not classified as failures.

September results are queried from governed sources, not embedded in product code. Counts include neutral missing/protected rows. All evaluated task departments achieved their target; D10 remains not evaluated, never a failure. M04 is monthly exits/opening headcount, lower is better; multiplying the monthly goal by 12 is not an approved annual aggregation rule because its denominator and population differ from M05; its ≤1% policy never scores M05 annual exits/average closing headcount.

## 6. Exact attention details and budgets

**7 within budget; 3 over budget; 0 not evaluated.**

10 authorized reporting groups; Other departments pools D00 + D10. Budget baseline, not kpi_targets.

| Department / authorized group | Actual | Budget | Overspend |
|---|---|---|---|
| Engineering | INR 21,001,404.24 | INR 20,787,000.00 | INR 214,404.24 |
| Data & AI | INR 6,424,889.62 | INR 6,394,000.00 | INR 30,889.62 |
| Human Resources | INR 1,635,278.81 | INR 1,632,000.00 | INR 3,278.81 |

Budget actuals use employer cost (gross + employer PF/ESI), the selected month and the same authorized reporting groups. **Other departments continues to pool D00 + D10**. The company variance is INR −641,378.13; it does not erase the three department overspends. Overspends display descending INR variance; the first two show immediately and additional authorized rows expand interactively. The print sheet retains first-two names, actuals, budgets and overspends, and explicitly indicates the additional exception. Rate exceptions are ordered by same-metric percentage-point shortfall and retain actual/target percentages in print. Comparisons use unrounded authorized values.

## 7. Numerical and source verification

Fresh [independent oracle](evidence/pq15/correction/verification.json): **589 comparisons, zero mismatches**, September/July 2026 and April 2025. Native M04/M13/M22 components, goals, directions, missing/protected statuses, counts and full miss lists reconcile; payroll uses governed M10 cost numerators against matching native budgets and preserves the financial pool. **373 source-audit checks passed** in the [current source audit](evidence/pq15/correction/target_source_audit.json).

Original target CSV: `E:\Fobes skill\official working kit\03_Data\csv\kpi_targets.csv`; SHA-256 `9dbc8d191155e1455ed3569dad4f5f5f54eb226656d0115bdbd8197a6a80e15f`. Six exact fields: month, department_id, attendance_rate_target, overtime_share_target_pct, attrition_monthly_target_pct, task_completion_target_pct. **180 rows, D01–D10 × 18 months, April 2025–September 2026; no company or D00 row.** Attendance=0.94, M04=1%, tasks=80% for D01–D09; D10 has 18 NULL task goals. The remaining official field is M11 overtime: at most 0.5% for D01-D05/D10 and 3% for D06-D09; M11 is outside the eight headline cards. Budgets contain 198 rows, all D00–D10 ×18 months. Original/repository CSV and workbook cells, raw.kpi_targets, dw.kpi_targets and metrics.kpi_targets agree. Original overview/playbook/templates/SQL and workbook sheet headers/configuration text were examined; no additional company/amber policy was found in the supplied materials.

Official rules: M13/M22 actual≥target achieves; M04 actual≤target achieves; equality achieves. Budget actual≤budget is within budget; actual>budget is overspend. Missing goals or protected actuals are not evaluated. PQ-10 discretionary display bands remain untouched and disabled in PQ-15 with amber_scale=0. Its supported comparisons are reused. M13 has uncovered D00 scheduled-day denominators, so a whole-company target cannot be derived. M22's denominator-weighted 80% benchmark covers only the supplied task feed and stays in traceability, not as a company compliance badge.

## 8. Automated tests

Fresh [focused receipt](evidence/pq15/correction/focused_tests.xml): **64 passed**, zero failures/errors/skips (83.891s). Fresh [full regression](evidence/pq15/correction/regression_tests.xml): **1426 passed**, zero failures/errors/skips (2734.802s). Focused tests are included in the full total. New assertions cover factual signals, changing/multiple policies, M04/M05 separation, exact printed exceptions, escaping and additional-list notices. Existing tests remain intact; presentation expectations were updated for the requested behavior.

## 9. Browser and navigation

The real locally authenticated Streamlit application was launched on dedicated ports 8555/8556 with the existing owner credential preserved. All eight Explore actions and return-month context passed. Three selected months were checked against independently captured products. Both themes reported zero browser errors and eight meaningful status sections in the original order. Four earlier pages (Budget, Cross-department, AI, Definitions) passed current live checks. [Light browser receipt](evidence/pq15/correction/light/browser_checks.json); [prior-page receipt](evidence/pq15/correction/light/existing_pages.json).

## 10. Mobile, themes and executive usability

1440px desktop and 390px mobile were exercised in explicit light/dark configurations. Minimum measured contrast: light 6.58:1; dark 9.23:1. Values/headings have no clipping or horizontal overflow; complete additional exceptions open in the existing native expandable list. [Light desktop](evidence/pq15/correction/light/executive_desktop.png), [mobile](evidence/pq15/correction/light/executive_mobile.png), [dark desktop](evidence/pq15/correction/dark/executive_desktop.png), [dark mobile](evidence/pq15/correction/dark/executive_mobile.png).

Expert inspection confirms the selected month in the header, separate department outcomes in the summary, exact missed departments/overspends, signed numerical trends with justified interpretation, and consistently located Explore buttons. This is **not** an empirical first-time-user study. Reproduce a human test with a person unfamiliar with PulseIQ: open September, start a 120-second timer, give no coaching, and ask them to identify the month, describe overall observations without claiming company target compliance, name the principal attention areas, distinguish improved/worsened KPIs, and open the correct detail page. Record elapsed time, verbatim answers, errors and whether all five tasks finished within two minutes. Repeat with July and a second first-time viewer; retain anonymized observations before changing NOT VERIFIED.

## 11. Actual single-page A4 proof

**PASS: exactly one physical A4 landscape page per verified case**, at 100% scale with headers/footers off and 10mm margins. Generated using the actual live dashboard, not a separate report template. [September PDF](evidence/pq15/correction/light/executive_a4.pdf), [rendered A4 screenshot](evidence/pq15/correction/light/executive_a4.png), [grayscale](evidence/pq15/correction/light/executive_a4_grayscale.png). [July PDF with longer exception lists](evidence/pq15/correction/light/executive_2026-07-01_a4.pdf), [July rendered screenshot](evidence/pq15/correction/light/executive_2026-07-01_a4.png). Also April 2025 and dark September were printed and reviewed.

All eight cards retain their name/value/target/trend/status and first-two full exception details, with explicit additional-exception notices. Month, executive summary and scope remain visible. Controls, expanders and Explore buttons are hidden in print. Padding and whitespace were reduced, and the duplicate movement strip is hidden only in print; its trends remain in every card and the executive summary. Primary print text increased to 8.25 pt. Values, targets, trends and statuses were retained. PDF text remains inside printable margins; live print geometry confirms no card overlap/clipping. Rendered color and grayscale pages were visually inspected for legibility and flow. [Two-reader review](evidence/pq15/correction/print_review.json); [visual inspection record](evidence/pq15/correction/visual_review.json). CSS and automated page counts alone were not accepted as proof.

## 12. Regression, privacy and preservation

426 tracked files and 102 protected private artifacts were checked. All 5407 prior disclosure rows remain. 240 card-field comparisons preserve prior actuals, previous values, trends, official target/status fields, destinations, definitions, formulas and department products across three months. Company services/source SQL, signed generations, target extension and owner credential are byte-identical. Historical public evidence is unchanged. [Preservation receipt](evidence/pq15/correction/preservation.json). Temporary owned servers were stopped; the pre-existing application process was left untouched. HEAD, index and branch are unchanged; no staging/publication operations occurred.

## 13. Genuine remaining limitations

Source policy: no explicit official company target for any headline KPI and no official amber band. These requirements remain **PARTIAL due to unavailable official configuration**, even though the department-status correction is implemented. Source coverage: tasks are a supplied sample; D00 attendance lacks a goal; payroll remains a source baseline, not an invented approved revision. Privacy: some M04/M05/headcount comparisons remain restricted. Receivables: only the 30 September snapshot exists, so historical values/MoM cannot be fabricated. M18 retains the official name with net profit/revenue including interest. Global quality gate remains **BLOCK** because of the current AI-feed limitation; applicable actual-metric scopes pass. Source evaluation timestamp remains `2026-11-06T03:36:17.970436+00:00`; audit assembly timestamps do not redate the source. Empirical usability remains NOT VERIFIED.

## 14. Requirement-by-requirement acceptance

The [current acceptance matrix](evidence/pq15/correction/acceptance.json) assesses all fifty original requirements: **47 PASS / 3 PARTIAL** (P17 company goal policy, P27 empirical usability, P43 official amber case). All twenty correction checks C01–C20 pass, including mandatory one-page print proof. Passing department goals is never reported as company KPI compliance. The original requirements are not silently upgraded because presentation improved.

| Correction check | Status |
|---|---|
| C01 Eight original cards/order and 4-by-2 desktop layout | PASS |
| C02 Value / Target / Trend / meaningful Status / Explore on every card | PASS |
| C03 Source-backed numerical department targets; variable policies use a range | PASS |
| C04 Attendance counts and exact missed departments | PASS |
| C05 Task counts, no-miss statement and sample-feed scope | PASS |
| C06 M04 monthly counts/goals separate from M05 annual value | PASS |
| C07 Payroll budget counts and ranked authorized overspends | PASS |
| C08 Missed names, actuals, targets and budget variances | PASS |
| C09 Higher/lower inclusive official comparison rules | PASS |
| C10 Missing/protected populations remain unevaluated | PASS |
| C11 No fabricated company targets, amber or factual traffic lights | PASS |
| C12 Month changes refresh actuals, goals, trends, lists and summary | PASS |
| C13 All eight real Explore links and return context | PASS |
| C14 Desktop/mobile and explicit light/dark readability | PASS |
| C15 Actual one-page A4 September output visually inspected | PASS |
| C16 Longer-list July output one page with exception values and more notice | PASS |
| C17 Grayscale readability; no overlap/clipping; controls hidden | PASS |
| C18 Prior dashboards and full regression preserved | PASS |
| C19 Authentication, privacy, sources and lineage preserved | PASS |
| C20 Branch/HEAD/index unchanged; nothing staged or published | PASS |


## 15. Suggested review metadata

Suggested commit: `fix(scorecard): prioritize department outcomes and preserve single-page A4`

Suggested PR title: `Make executive department outcomes primary with verified A4 output`

Suggestions only. All work remains **uncommitted and unstaged** on `task-15-executive-company-health-scorecard` for owner review. No commit, push, merge, rebase, reset, branch switch or PR operation was performed.
