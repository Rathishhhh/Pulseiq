# PQ-10 — Budget vs Actual & KPI Targets

> Initial implementation record. The [final acceptance audit](pq10_final_acceptance.md)
> supersedes the KPI coverage and privacy conclusions below. It restores 13 D10
> comparisons, separates source targets from financial pooling, and distinguishes
> M04's explicit ten-person minimum from derived M03 reconstruction protection.
> Test counts and screenshots below describe the initial implementation; current
> acceptance evidence is under `docs/evidence/pq10/acceptance/`.

## Scope and operating boundary

PQ-10 adds an authenticated management page to the existing Streamlit application. It uses the current signed company reporting generation and the corrected PQ-09 payroll population. It neither revises a governed metric nor changes a prior task's source data, warehouse, disclosure policy or evidence. The original generation remains sealed. Global quality `BLOCK` for the unrelated current AI feed is retained; this is dependency-scoped internal review, not production certification.

Official sources reviewed: `E:/Fobes skill/official working kit/00_START_HERE.html`, `01_Project_Overview.html`, and `02_Task_Playbook.html` (PQ-01–PQ-20); the allowlisted `metric_dictionary`, `dq_checks_catalog`, budget and target sheets in `03_Data/PulseIQ_Dataset.xlsx` and their CSV exports. No Validation Vault or answer-key file was opened. Existing signed PQ-09 company reference evidence is reused.

## Source audit

| Source | Rows | Departments | Months | Nulls / anomalies |
|---|---:|---|---|---|
| `budget_payroll_dept_month` | 198 | D00–D10 (11) | Apr 2025–Sep 2026 (18) | No missing budget, duplicate department-month or orphan department/date |
| `kpi_targets` | 180 | D01–D10 (10) | Apr 2025–Sep 2026 (18) | 18 blank task targets, all D10; other target fields complete |

Both sources were present in raw ingestion but absent from `dw` and `reporting`. The loader independently checks CSV/workbook/raw-ingestion agreement, exact decimal representation, field order, primary-key uniqueness, month-start dates, dimension/date references, nonnegative budgets and valid target ranges. It preserves a blank task target as NULL. It does not coerce an absent budget or target to zero.

D00 Executive Office has payroll and budgets but no source target row. D10 Legal & Compliance has attendance, overtime and attrition targets but no task target or team. D00/D10 are members of the existing fixed **Other departments** reporting pool; every member's budget and actual is included once. A D10 target cannot stand in for the complete pool. The source target table remains inspectable, including D10's configured targets.

The data contains numerical targets, not amber tolerances, approval history, budget revisions or a hiring-freeze decision/date. No such facts are inferred from an underspend.

## Architecture and data flow

1. Existing PQ-01 raw ingestion and the signed current reporting generation supply provenance and validated dimensions.
2. `python -m src.budget_warehouse` publishes an additive `data/pq10.duckdb` extension. `dw.budget_payroll_dept_month` and `dw.kpi_targets` have department-month primary keys and exact DECIMAL fields; reusable `metrics` views expose each source independently. `audit.pq10_load` records coverage and source generation. Loading replaces the two current tables transactionally, without accumulating duplicates.
3. The existing `dq_storage` append-only schema stores separately named `PQ10-SOURCE-*` checks, versions and idempotent source-validation runs. They supplement the official C01–C14 engine; they do not claim to be a new official check or override its global gate. Invalid sources raise row-specific errors and cannot publish a validated receipt.
4. `data/pq10.json` signs the extension hash, source CSV hashes, source-generation/database identity and loader code hash with the existing host key. Every service request verifies them. Original signed generations, credentials and reference receipts remain intact.
5. `CompanyBudgetService` authenticates through `CompanyService`, uses `CompanyPayrollService` for authorized money, `CompanyAttendanceService` for authorized M13 monthly values, PQ-07's reconciled components and the same signed count guard for M04, and PQ-08's native task loading/permission/reservation functions for M22. M11 reads the existing governed numerator and denominator.
6. `budget_metrics.py` provides reusable financial arithmetic, target comparisons, aggregation and recommendations. `budget_charts.py` formats authorized aggregate results. `pages/7_Budget_vs_actual.py` renders the product; the only application integration change is its navigation entry.

The original database remains independently queryable. For example:

```sql
-- Connect to data/pq10.duckdb (privileged local warehouse access).
SELECT * FROM metrics.budget_payroll_dept_month;
SELECT * FROM metrics.kpi_targets;
SELECT * FROM dq.dq_results;
```

The UI caches one aggregate product per authenticated session to make display-only reruns responsive. Authentication, source/generation receipts and signed-ledger integrity are checked before reuse. No employee records or credentials enter the aggregate cache.

The cache validation lives inside the authenticated reporting service. Pages have no DuckDB/pandas imports or warehouse/raw queries. The first complete regression caught an early placement of the ledger-integrity check in the page (1,169 passed, one architecture failure). The check was moved into `CompanyBudgetService.validate_cache`; the existing isolation test was preserved, and authorized/unauthorized/cache-code-change behavior is tested. Financial calculations and disclosure decisions were unchanged by this correction.

## Financial definitions

Actual is **M09 employer cost**, not gross or net pay. Valid payroll uses historical `employee_key` attribution; the same four invalid records remain excluded (two exact duplicates and two unresolved employee references).

- **Variance = actual − budget**: positive is overspend, negative underspend, zero exactly on budget.
- **Variance % = variance / budget × 100**.
- Period values sum monthly actual and budget, then recompute the variance and percentage. Monthly percentages are never averaged.
- A zero budget retains its exact INR difference and overspend/underspend/on-budget classification, with undefined percentage. Missing budget has `MISSING_BUDGET` and undefined dependent values. Missing actual also propagates rather than producing an incomplete total.
- Ranking defaults to descending INR variance. The separate percentage control changes the ranking basis; it does not change the budget, actual or recommendations' financial-priority basis.
- Money uses Decimal arithmetic and rounds to cents only for display, with ROUND_HALF_UP.

## KPI target methodology

| KPI | Governed actual | Source target units | Direction | Default amber width |
|---|---|---|---|---:|
| Attendance, M13 | (present days + 0.5 × unpaid half days) / scheduled days | Fraction, converted ×100 for comparison | Higher better | 1 percentage point |
| Overtime share, M11 | overtime pay / **full employer cost** ×100 | Percentage points; 0.5 means 0.5% | Lower better | 0.1 percentage point |
| Monthly attrition, M04 | monthly exits / opening headcount ×100 | Percentage points | Lower better | 0.1 percentage point |
| Task completion, M22 | Done / non-cancelled tasks ×100 | Percentage points | Higher better | 5 percentage points |

Official documents specify target values and directions, but no amber widths. The widths above are transparent, conservative **display choices**, configurable with a multiplier from 0 to 5. Zero gives strict comparisons. Green meets the target, amber misses by no more than the width (inclusive), red misses by more. Every colour has a textual status. NULL target is never green or red. An unavailable actual is never scored as failure or success.

M22 remains officially team × sprint. Its explicitly labelled PQ-10 department-month extension maps `dim_team.department_id` and assigns each **whole sprint to its end month**. It sums Done and non-cancelled task counts across applicable teams/sprints before division; it never averages team percentages. Native minimum masks propagate. Cancelled tasks are excluded. The sample feed is not asserted to represent the full live board.

Multi-month scorecards count monthly department-KPI statuses. They do not fabricate a period target or average monthly rates. All configured targets remain in the inspection table. A selected-month scorecard shows actual and target together in percent. An empty KPI selection gives 0 evaluated comparisons while financial reporting remains available.

## Privacy review

**Official source requirements:** historical employee attribution (PQ-02); dictionary/DQ-C14 minima (M09/M11/M13: 5 employees; M04: 10 employees; M22: 5 tasks at native team-sprint grain); aggregate reporting, suppression of small groups and protection of individual payroll.

**Existing project and explicit user security requirements:** owner authentication, approved aggregate access, signed artifact/history verification, and database access only through reporting services. The last rule is enforced by the unchanged `tests/test_workforce_dashboard.py::test_dashboard_modules_have_no_warehouse_or_raw_access`. These controls are distinguished from metric-dictionary requirements; no dictionary source is claimed for the service-isolation rule.

**Additional safeguards retained and reused:** fixed department and role monetary partitions and protected complements from PQ-09; PQ-06 quantitative attendance witnesses; PQ-07's signed historical count guard and M03 five-exit protection; PQ-08 native task permission masks; signed artifact/history verification. PQ-10 does not reintroduce the obsolete M10 employment-count uncertainty veto. All ten financial groups display budget and actual.

**Narrow implementation:** M04 invokes the same reconciled PQ-07 inputs and count policy only for the requested monthly departmental rate. It does not run unrelated tenure, risk or exit-category products. This avoids unnecessary disclosure requests and latency without changing a metric or prior task's behavior. Zero exits can produce an exact zero rate only for a qualifying >=10 opening population. New releases are appended to the existing signed count history.

**Why an M04 restriction can remain:** M04 plus an already known opening headcount reconstructs M03 exits. In a synthetic department with opening headcount 20 and one exit, publishing 5% discloses `20 × 5 / 100 = 1` exit, below M03's five-person threshold. A larger reporting department alone does not cure the restricted numerator. The default contains 27 such protected/non-authorized monthly attrition comparisons among targeted groups; their affected department/month and controlling reason are recorded in the machine verification evidence without publishing the withheld count or rate. A broader period/pool can be useful in PQ-07, but cannot substitute for a monthly target comparison. Existing history can also restrict a positive exit release.

**Additional M11 safeguard:** an overtime rate plus released employer cost recovers total overtime pay. A known single paying employee would then have their overtime compensation disclosed. Require either no paying contributors (valid zero for a qualifying group) or at least five paying contributors. The denominator still contains **all** verified earners and employer cost; no positive-pay filter changes the metric. This safeguard does not suppress any of the default 90 group-month M11 actuals. No paying identity/count is sent to the browser.

**Missing targets are source coverage, not privacy suppression:** the Other departments pool has no comparable complete-group target for any of the four KPIs. It contributes 36 unscored default comparisons. It retains available authorized actuals where permitted. No target is invented for D00, and D10's target is not assigned to a different population. Small native task populations and absent teams/sprints are explicitly distinguished.

The initial audit found **27/27 with a positive exit population below five**, and **zero default restrictions caused only by the additional historical guard**. This is not an explicit five-exit M04 rule: the final audit separately demonstrates reconstruction of the M03 count for every row, including at the displayed precision. A privileged reviewer can reproduce the affected native department-month set without selecting individual records or exact small counts:

```sql
SELECT department_id, month_start_date,
       'M03 exit population below five' AS controlling_requirement
FROM reporting.fact_headcount_monthly
WHERE department_id BETWEEN 'D01' AND 'D09'
  AND month_start_date BETWEEN DATE '2026-01-01' AND DATE '2026-09-01'
  AND headcount_start >= 10 AND exits BETWEEN 1 AND 4;
-- 27 affected department-months; compare with verification.json privacy_audit.
```

Neither M13's existing quantitative safeguard nor M22's native task safeguard withholds a targeted default actual. All 90 group-month M11 actuals are authorized; only the nine Other departments observations lack a complete-group target. The 36 no-target observations are separated from the 27 protected actuals in both denominators and explanations.

In the initial pooled implementation across **all 18 months**, all 180 authorized financial group-months, 180 attendance actuals and 180 overtime actuals were available. Task actuals existed for all 162 named department-months; the 18 pooled observations had no applicable team. The original M04 restrictions comprised 61 positive exit populations below five (a derived reconstruction safeguard) and three pooled opening populations below ten (the explicit M04 minimum). The historical solver caused zero further restrictions. The final audit separates native target comparisons from these retained pooled actuals.

Filters select only complete authorized department groups, complete months, and KPI types. There is no employee, role, individual-payroll export or arbitrary SQL path. Built-in table inspection contains authorized aggregates only.

## Default executive interpretation

January–September 2026:

| Measure | INR |
|---|---:|
| Source payroll budget | 456,396,000.00 |
| Actual M09 employer cost | 454,911,413.80 |
| Variance | −1,484,586.20 |
| Variance % | −0.3252846651% |

All ten existing financial groups have actual values. Four are over budget. Customer Support is highest by INR overspend (356,642.50; 1.4092642352%), followed by Human Resources (349,468.13; 2.5471438047%). The distinction between magnitude and percentage is visible in the ranking control. The default KPI comparison has 244 green, 23 amber and 30 red results out of 297 evaluated comparisons; 36 have no comparable target and 27 protected actuals are excluded from evaluation.

The source company gross (448,695,299.91), net (395,522,854.46), employer cost (454,911,413.80) and cost per employee (951,697.52) remain unchanged. PQ-10 uses employer cost for financial variance and reconciles exactly to PQ-09 under matching filters. Company-month official reference comparisons continue to use the unchanged signed PQ-09 receipt; a departmental source check is not described as an official departmental answer key.

Recommendations are recalculated for the two largest positive INR variances in the selection. They identify department, budget, actual, overspend, percentage, Finance/HR ownership, hypotheses to investigate and monthly follow-up measures. If fewer than two positive overspends exist, the dashboard gives only the applicable recommendations. It never invents an overspending department.

Default actions:

1. **Customer Support:** actual INR 25,663,642.50 against INR 25,307,000.00 budget; overspend INR 356,642.50 (1.4093%). Seven of nine months overspend; June is the largest monthly gap at INR 120,683.97. Five monthly KPI comparisons are red. Finance and HR should start the payroll-to-plan bridge with June, test staffing/pay-mix/baseline timing hypotheses, and protect delivery while investigating. Measure the next two monthly INR variances and the associated KPI statuses against the original baseline; track any approved revision separately.
2. **Human Resources:** actual INR 14,069,468.13 against INR 13,720,000.00 budget; overspend INR 349,468.13 (2.5471%). Seven of nine months overspend; March is the largest monthly gap at INR 128,554.39. Six monthly KPI comparisons are red. The HR cost owner and Finance should reconcile March's monthly bridge and confirm funded positions and any documented freeze before revising the baseline. Assign an owner and monthly cost forecast; measure the next two monthly gaps together with delivery/attendance outcomes. No hiring event or pay increase is asserted as an established cause.

## Hiring-freeze interpretation

Keep the original **source baseline**, without asserting a documented approval. Label underspend as a mathematical result, not proof of efficiency. Investigate funded positions, approved vacancies, hiring decisions and service/output outcomes with Finance and HR. The provided source has no freeze date or approved revised budget.

An optional, explicitly hypothetical budget-reduction sensitivity panel displays the original budget, user-selected scenario baseline and actual-minus-scenario variance. It neither changes official comparisons nor asserts a freeze or approval. No forecast, hire event, vacancy count, salary increase or revised budget is invented.

## Acceptance evidence

Verification results, hand calculations, test commands and browser evidence are finalized below after execution. Runtime logs remain in ignored `data/logs/pq10`; only aggregate evidence and selected screenshots belong in `docs/evidence/pq10`.

### Independent hand calculations

These cases use original CSV budgets and independently selected, valid historically attributed source payroll records (four excluded records are separately checked). Decimal arithmetic is separate from the reporting helpers. Dashboard percentages are also checked before display rounding.

| Department / month | Source budget INR | Valid actual INR | Hand actual − budget INR | Hand variance % | Dashboard variance INR | Exact difference INR | Result |
|---|---:|---:|---:|---:|---:|---:|---|
| Engineering / Mar 2026 | 17,135,000.00 | 18,392,959.45 | +1,257,959.45 | +7.34146162824628% | +1,257,959.45 | 0.00 | PASS |
| Engineering / Jan 2026 | 18,266,000.00 | 18,070,071.07 | −195,928.93 | −1.07264277893354% | −195,928.93 | 0.00 | PASS |
| Customer Support / Jan 2026 | 2,472,000.00 | 2,581,584.59 | +109,584.59 | +4.43303357605178% | +109,584.59 | 0.00 | PASS |

`scripts/verify_pq10.py` completed **4,778 independent comparisons with zero mismatches** across default, all 18 months, single month, one department-month, two departments/two months, and strict target settings. Checks include source monthly budget/actual/variance/percentage, period and company rollups, source target units, independent component SQL for all four KPIs, directional boundaries, the excluded population and preserved PQ-09 totals. Formula comparisons tolerate at most 1e-12 percentage points for existing floating-point M13 representations; financial amounts compare exactly. Source and reporting facts—not dashboard results—supply independent expectations.

The dedicated PQ-10 run passed **52 tests, 0 failures, 0 errors, 0 skipped**, exit **0**. After correcting the service boundary, the final expanded targeted run passed **89 tests, 0 failures, 0 errors, 0 skipped**, exit **0**, including all 37 original dashboard regression tests.

```powershell
.venv\Scripts\python.exe -u -m pytest tests/test_budget.py -q --junitxml=data/logs/pq10/targeted.xml
.venv\Scripts\python.exe -u -m pytest tests/test_budget.py tests/test_workforce_dashboard.py -q --junitxml=data/logs/pq10/targeted_final.xml
.venv\Scripts\python.exe -u scripts/verify_pq10.py
.venv\Scripts\python.exe -u scripts/capture_pq10.py
```

An initial regression attempt was stopped after 37 seconds because the independent verifier still held the shared ledger; it is not counted as a completed regression. Final regression runs separately from browser and numerical processes. Earlier focused runs exposed a rollup iterator bug, an incomplete clone reference fixture and a test assumption that overtime targets were uniform; these were corrected rather than weakening prior tests.

### Files and integration boundaries

| File | Purpose |
|---|---|
| `src/budget_warehouse.py` | Exact, source-validated, repeatable additive warehouse; existing DQ storage and signed provenance |
| `src/budget_metrics.py` | Financial arithmetic, target directions/boundaries, rollups, status summaries and numerical recommendations |
| `src/budget_reporting.py` | Authentication, authorized source adapters, privacy, reconciliation and host-only cache validation |
| `src/budget_charts.py` | Four executive charts and selected-data findings |
| `pages/7_Budget_vs_actual.py` | Six executive cards, filters, four charts, KPI cards/matrix/monthly actuals, exact tables, actions and baseline scenario |
| `app.py` | One navigation entry; no prior page changed |
| `tests/test_budget.py` | PQ-10 validation and edge cases, real-company reconciliation, privacy, auth/cache behavior and rendering |
| `scripts/verify_pq10.py` | Independent CSV/SQL/Decimal verification across six selections |
| `scripts/capture_pq10.py` | Installed-Chrome desktop/mobile acceptance, exact traces, tables, filter and recommendation checks |
| `.gitignore` | Keeps the host-bound runtime `data/pq10.json` receipt out of Git |
| `README.md` | Scoped PQ-10 summary, local preparation command and report/evidence links |
| `phase-2/docs/task-documentation/pq10_budget_vs_actual.md` | This report |
| `docs/evidence/pq10/verification.json` | Aggregate numerical, test, browser, source/privilege review and preservation evidence |
| `docs/evidence/pq10/budget_desktop.png` | Full 1440px dashboard |
| `docs/evidence/pq10/budget_mobile.png` | Full 390px dashboard |
| `docs/evidence/pq10/department_ranking.png` | Financial-priority ranking |
| `docs/evidence/pq10/kpi_status_matrix.png` | All four status columns and all ten groups |
| `docs/evidence/pq10/financial_verification_table.png` | Exact authorized financial values |
| `docs/evidence/pq10/department_month.png` | Filtered Customer Support / April 2025 page |

Generated runtime files are ignored: `data/pq10.duckdb`, `data/pq10.json`, and `data/logs/pq10/`. Existing reporting services append authorized disclosure proofs to the existing signed runtime history where a new query requires one; old records are retained. No source data, prior task module/test, owner credential or historical report is replaced. No Git write operation is performed.

### Rendered dashboard acceptance

The final installed-Chrome run passed at **1440px desktop and 390px phone** after a fresh server start using the existing owner credential. It checked six executive cards, four populated charts, all ten default financial groups, exact chart traces against independent results, two financial tables, monthly KPI and source-target tables, empty department selection, one department/month, empty KPI selection, one KPI selection, and the complete generated recommendation text. Browser console/page errors: **zero**. Chart label clipping, page overflow and phone metric clipping: **none**. Full-height desktop/mobile screenshots and the matrix were visually inspected. Wide phone tables scroll internally; the page itself does not overflow.

The page includes a monthly budget/actual comparison, monthly variance, paired department comparison, INR/percentage ranking control, four KPI progress cards, a compact status matrix, selected-month actual/target inspection, exact aggregate tables, three selected-data findings, two financial-priority management actions and an explicit hiring-freeze interpretation/scenario panel. All financial amounts are query-driven; the source baseline remains intact.

### Remaining limitations

- No approval history, freeze date, approved budget revision or causal explanation is present in the supplied data. Hypothetical baseline reductions are scenarios only.
- The supplied task feed is a sample, mapped by whole sprint end month; it is not a company-wide live-board certification.
- D00 has no targets; D10 has no task target/team. The existing pooled population cannot inherit D10's targets alone.
- M04 cannot expose small exit counts through an otherwise large department's rate. The affected months and official reasons are enumerated in the evidence. No additional historical safeguard suppresses a further valid value in this dataset.
- Amber widths are configurable display choices, not source-supplied thresholds.
- Global AI quality remains `BLOCK` / current feed `NOT_EVALUATED`. Organizational SSO and production publication remain outside this internal-review task.

### Final regression and acceptance

The final complete regression passed **1,170 tests, 0 failures, 0 errors, 0 skipped**, exit **0**. JUnit duration: **2,416.455 seconds**; pytest's console reports 2,416.48 seconds. Command:

```powershell
.venv\Scripts\python.exe -u -m pytest -q --junitxml=data/logs/pq10/full_final.xml
```

The expanded targeted run passed **89/89**, exit **0**, including the unchanged isolation test that had failed in the earlier complete run. Independent verification passed **4,778 comparisons / zero mismatches**, exit **0**. The final desktop/mobile browser capture exited **0**, with zero console/page errors. The earlier full result (1,169 passed / one architecture failure, exit 1) and the initial interrupted attempt remain in the ignored logs and are not presented as passes.

Preservation passed: all **217 baseline files** remain present. Among those baseline files, only the authorized `app.py` navigation entry and README addition changed. The separately reviewed `.gitignore` diff is one runtime-receipt exclusion. Original sources, prior modules/tests/reports/evidence, the signed reporting database, owner credential and Git index remain unchanged. The signed ledger fingerprint and all four history-table counts are identical before and after full regression: 1,117 disclosures, 1,096 quantitative atoms, 1,596 reproofs and 216 leave partitions. `git diff --check` returned **0**.

| Acceptance requirement | Final result |
|---|---|
| Budget and target warehouse/metric integration | PASS — 198/180 rows; repeatable typed loads, keys, source agreement and DQ history |
| Exact financial variances, signs and period aggregation | PASS — exact INR arithmetic; zero/missing budgets explicitly handled |
| All four governed KPI comparisons | PASS — normalized units, source-specific targets, native task mapping and monthly status summaries |
| Transparent traffic lights | PASS — directional boundaries tested; discretionary amber widths labelled/configurable |
| Financial-priority ranking | PASS — all ten authorized groups; separate percentage sorting |
| Three independent hand checks | PASS — all exact differences INR 0.00 and percentage differences zero |
| Two actionable recommendations | PASS — Customer Support and HR, with costs, monthly evidence, hypotheses, owners/actions and follow-up measures |
| Hiring-freeze interpretation | PASS — original baseline retained; absent approval/freeze facts not invented; hypothetical scenario separated |
| Dashboard content and filtering | PASS — six executive cards, four charts, four KPI cards, matrix, monthly values, exact tables and consistent filters |
| Privacy and authentication | PASS — official minima, protected complements and service-only database access retained; no individual payload |
| Financial reconciliation | PASS — default M09 exactly INR 454,911,413.80; matching-period PQ-09 difference INR 0.00; full 18-month reference status MATCH |
| Automated and independent validation | PASS — 89 focused, 1,170 full, 4,778 independent comparisons |
| Rendered desktop/mobile | PASS — actual 1440px/390px checks, six screenshots, zero browser errors/overflow/card clipping |
| Preservation and change scope | PASS — baseline, signatures, credentials and prior tasks preserved; files/hashes in machine evidence |
| Git/manual review boundary | PASS — required branch; no staging, commit, push, merge, rebase, reset or branch switch |

**Acceptance assessment:** complete for authenticated internal demonstration and manual code review on `pq-10-budget-vs-actual`. The source limitations above remain explicit; no production certification, approved budget revision, freeze event or full-project completion is claimed. See [machine-readable verification](../../../docs/evidence/pq10/verification.json), [desktop](../../../docs/evidence/pq10/budget_desktop.png), [mobile](../../../docs/evidence/pq10/budget_mobile.png), [ranking](../../../docs/evidence/pq10/department_ranking.png), [matrix](../../../docs/evidence/pq10/kpi_status_matrix.png), and [exact values](../../../docs/evidence/pq10/financial_verification_table.png).
