# PQ-08 — Team Productivity

The **Team Productivity** navigation page reports the authenticated **Cleaned Company Data** task-board feed. It covers 16 teams and 38 sprints, from 7 April 2025 through 18 September 2026. The default is Platform Core, Sprints 33–38 (29 June–18 September 2026). This is a company-provided **sample task-board feed**, not a live board or a measure of all company output.

## Official requirement coverage

| Official Day 8 requirement | Status | Implementation and evidence |
| --- | --- | --- |
| Velocity, cycle time and on-time metric views | Pass | Existing, unchanged governed M24, M25 and M23; native component reconciliation before release. |
| Cancelled-task policy | Pass | Cancelled work does not enter unfinished/delivery-failure counts; visible dashboard definitions and counts. |
| Charts by team and sprint | Pass | Six charts below, with numbers, tooltips and supporting tables. |
| Sprint selector | Pass | Chronological multiselect across all 38 sprints; single, multiple, disjoint and empty selections checked. |
| Blocked and reopened work | Pass | Separate KPI cards and recorded-friction series; reopened tasks count once. |
| Two teams checked by hand | Pass | Explicit source-component arithmetic for Platform Core and Payments & Billing, Sprint 38, below. |
| Three team-health findings | Pass | Exactly three scoped numerical findings on the page; default findings below. |
| Fair comparisons | Pass | No cross-team velocity ranking; reference staffing, work mix and sprint length shown. |
| Screenshots | Pass | Actual authenticated desktop and mobile captures linked below. |
| Working dashboard | Pass | Browser inspection and automated verification described below. |

The official playbook also asks for **overdue work**: this appears in the recorded-friction chart and supporting values. Optional burndown is not implemented.

## Definitions and source treatment

The immutable reporting generation supplies `reporting.fact_task`, `reporting.dim_team`, `reporting.dim_sprint` and `reporting_metrics.m23/m24/m25`. The adapter reconciles each native team × sprint numerator, denominator and value to those views before reporting. It does not alter metric SQL or build a warehouse or prediction model.

| Measure | Exact rule |
| --- | --- |
| Velocity, M24 | Sum `story_points` for distinct accepted tasks currently `Done`, attributed to the task's assigned sprint. The card sums completed points across the selected sprints **within one team**. |
| Cycle time, M25 | Sum `(completed_date − started_date)` calendar days for Done tasks ÷ number of Done tasks. Pool sums and counts across sprints; do not average sprint means. |
| On-time rate, M23 | Done tasks completed on/before sprint end ÷ all Done tasks × 100. Contracted due dates equal sprint end. Neither unfinished nor cancelled tasks are part of this denominator. |
| Completion, M22 context | Done tasks ÷ all non-cancelled tasks × 100. Used for single-sprint findings; cancelled work is not counted as “not done.” |
| Blocked | Number of non-cancelled tasks with recorded status `Blocked`. No blocked duration or historical transition is inferred. |
| Reopened | Number of non-cancelled tasks with supplied `reopened_count > 0`, counted once regardless of whether the count is 1 or 2. A reopened Done task contributes velocity/cycle once. This is a count of tasks, not reopen events. |
| Overdue unfinished | Status neither Done nor Cancelled and due date before **30 September 2026**, the documented source cutoff. Independently validated against the supplied `is_overdue_at_cutoff` flag. Sprint grouping describes assignment, not historical overdue status. |

All 28,868 original source tasks are preserved: **28,848 accepted + 20 quarantined**. The 20 comprise 12 completion-before-start records and eight Done records missing completion dates. Independent source arithmetic confirms that these are exactly the excluded task identifiers. The supplied `cycle_time_days` is not used in place of date arithmetic. Missing/invalid inputs fail source validation; zero-denominator, missing-source and privacy restrictions have distinct statuses and are never replaced with zero.

Task identity is verified, but assignment-effective employee history is unresolved. All accepted task employee keys are null for that documented reason. Team and sprint attribution uses the direct contracted keys; no employee/SCD version is inferred from created, started or completed dates. No task or employee identifiers, names, individual scores or assignee details are sent to the page.

## Filters, authorization and disclosure history

Existing CompanyService authentication, immutable-generation/source verification and 24-hour verification freshness apply on every request. The adapter requires scoped DQ-C04, C09 and C13 PASS; it retains the global quality gate and does not confer production certification. Unrelated current AI-feed limitations remain unchanged.

The official M22, M23 and M25 minimum is **five tasks**, independently checked against workbook and deployed metadata. M23/M25 use **Done tasks** as contributors. All 608 real native cells qualify; the minimum Done population is eight. M24's dictionary minimum is `n/a` and its scope is restricted internal reporting; this page additionally requires five assigned tasks before releasing cell observations.

The signed existing disclosure ledger stores a task-specific fixed-partition proof in its existing atom table. This does not add task identifiers to employment-count equations. Every reporting request is a union of whole **team × sprint** cells, with no assignee, work-type, status or task filters. If a cell fails a measure's threshold, every total containing that cell withholds that measure. Thus a released total cannot be subtracted from other released cells to recover its protected value. Source, membership or approval changes to an already recorded atom fail closed; overlapping atoms are rejected. Prior signed employment/attendance/attrition disclosures and original rows are retained.

The tests explicitly cover four tasks, four Done tasks among ten assigned tasks, qualified zero-Done populations, missing source, all seven unions of a three-cell partition containing a protected cell, overlap/source/mask changes, unknown callers/filters and signed-history replay. A positive non-cancelled population below five withholds the entire cell: releasing assigned and cancelled counts would otherwise reconstruct the protected M22 denominator, and Done divided by that remainder could expose its rate. The test uses four eligible plus six cancelled tasks and checks both the native cell and its union with a safe cell. All actual company cells remain reportable. These protections use the existing signed-history machinery without adding a privacy database or changing earlier privacy modules.

The team selector scopes the KPI cards and sprint charts. The two team-comparison charts deliberately show **all authorized teams in the same selected sprints**, with the selected team highlighted; the dashboard states that scope. Sprint filters affect all six charts. Empty selections show an instruction, without fabricated values.

## Default numerical results

Platform Core, Sprints 33–38:

| KPI | Exact calculation | Display |
| --- | --- | --- |
| Completed points | 1,169 Done story points | **1,169** |
| Cycle time | 1,569 calendar days ÷ 327 Done tasks = 4.7981651376 | **4.8 days** |
| On-time delivery | 302 ÷ 327 × 100 = 92.3547400612% | **92.4%** |
| Blocked tasks | 11 recorded Blocked | **11** |
| Reopened tasks | 11 distinct non-cancelled tasks with ≥1 reopen | **11** |

There are 372 assigned tasks, including 10 cancelled and 362 non-cancelled; 35 non-cancelled tasks are unfinished/overdue at the source cutoff. Work mix is 164 Feature, 115 Bug, 59 Chore and 34 Spike tasks.

## Two-team independent source verification

**Scope:** Sprint 38, 7–18 September 2026; 10 working days, 12 inclusive calendar days. Source CSV task rows are evaluated independently of the dashboard functions and governed SQL, using accepted identifiers and independently rederived quarantine rules. The unrounded dashboard values reconcile below; cards round cycle/rate to one decimal place. This is source arithmetic, not a second call to the same reporting calculation.

| Check | Platform Core — manual source | Platform Core — dashboard | Payments & Billing — manual source | Payments & Billing — dashboard |
| --- | ---: | ---: | ---: | ---: |
| Assigned tasks | 64 | 64 | 57 | 57 |
| Done tasks | 57 | 57 | 41 | 41 |
| Velocity: Done story-point sum | 202 | 202 | 157 | 157 |
| Cycle-day sum | 285 | 285 | 155 | 155 |
| Cycle time, calendar days | 285/57 = 5.000000 | 5.000000 | 155/41 = 3.780488 | 3.780488 |
| On-time numerator | 52 | 52 | 40 | 40 |
| On-time denominator | 57 | 57 | 41 | 41 |
| On-time rate | 52/57 × 100 = 91.228070% | 91.228070% | 40/41 × 100 = 97.560976% | 97.560976% |
| Blocked | 2 | 2 | 3 | 3 |
| Reopened tasks | 2 | 2 | 1 | 1 |
| Cancelled | 1 | 1 | 3 | 3 |
| Non-cancelled denominator | 63 | 63 | 54 | 54 |
| Overdue unfinished at cutoff | 6 | 6 | 13 | 13 |

Fair comparison: Platform Core's reference size is 35 and Payments & Billing's is 34; these dimension snapshots are **not historical staffing/FTE denominators**. Sprint 38 work mixes are respectively Feature/Bug/Chore/Spike **27/18/11/8** and **28/17/8/4**. Although Platform Core has 202 completed points versus 157, those local estimation scales are not comparable output units. Payments has higher on-time delivery (97.56% versus 91.23%) and lower cycle time (3.78 versus 5.00 days), but also more recorded overdue unfinished work (13 versus 6). These observations justify investigation, not a health ranking or a causal conclusion. Highest velocity with most reopens does **not** establish better team health.

## Exactly three default business findings

1. **Delivery reliability:** Platform Core delivered **302/327 Done tasks on time (92.35%)**, compared with **3,708/4,013 (92.40%)** across all teams in the same six sprints, a **−0.04 percentage-point** difference. Its reliability is close to that pooled reference; point volume alone cannot establish health.
2. **Recorded friction:** Among **362 non-cancelled tasks**, **11** are blocked, **11** have a reopen and **35** were unfinished/overdue at 30 September 2026. The signals can overlap and identify work to investigate; they do not establish the reason for delay.
3. **Within-team endpoints:** Platform Core completed **209 points in Sprint 33** versus **202 in Sprint 38**, while cycle time moved from **4.53 to 5.00 calendar days**. These endpoint observations need workload context and do not prove a sustained trend or a change in team health.

These three findings are recalculated for the selected team and sprints. A single-sprint selection substitutes a scoped completion/points observation for the endpoint comparison; protected observations are not invented to fill a finding.

Rates and percentage-point differences are calculated from unrounded components, then rounded independently for display.

## Chart inventory and verification

| Chart | Source / business information | Verified default values and availability |
| --- | --- | --- |
| Completed points by sprint | M24 components, selected team; within-team delivery | Sprints 33–38: **209, 163, 203, 163, 229, 202**. All six observations authorized. |
| On-time delivery by sprint | M23; completed-work deadline reliability | **95.00%, 89.80%, 93.33%, 90.48%, 93.22%, 91.23%**. All six authorized. |
| Cycle time by sprint | M25; calendar-day elapsed completion | **4.53, 5.22, 4.67, 4.86, 4.61, 5.00 days**. All six authorized. |
| Recorded delivery friction | Task status/reopen count/cutoff rule | Blocked **4/2/1/1/1/2**; reopened **0/3/4/0/2/2**; overdue **9/4/5/7/4/6**. Zeros are recorded zeros. |
| Team delivery reliability | Pooled M23 components by team, same sprints | All **16 teams**; selected Platform Core **92.35%**, Payments & Billing **94.04%** (unrounded source evidence is authoritative). |
| Team cycle time | Pooled M25 components by team, same sprints | All **16 teams**; Platform Core **4.7982 days**; the source evidence carries all unrounded values. |

All charts have numerical tooltips and accessible supporting values. Default observations also have data labels. For selections longer than eight sprints, dense trend labels give way to numerical tooltips and the values table. Chronological dates, horizontal team names and mobile stacking prevent overlapping text. Both browser sizes check actual Plotly arrays against independent source results; the captures are not mock-ups.

## Verification and reproducibility

Run from the project root with the existing environment and a current authorized generation:

```powershell
.venv\Scripts\python.exe -m pytest tests/test_productivity.py -q --junitxml=data/logs/pq08/focused.xml
.venv\Scripts\python.exe scripts/verify_pq08.py
.venv\Scripts\python.exe scripts/capture_pq08.py
```

The capture utility uses the existing Edge/Playwright tooling and the current owner credential without rotating or exporting it. A local server uses the existing authentication architecture. It checks default and Payments/Sprint 38 values, empty selection, both filters, all chart arrays, numerical findings, accessible values, label collisions, mobile stacking, overflow and browser errors.

Completed verification on **28 October 2026**:

| Run | Collected | Passed | Failed | Errors | Skipped | Exit code | Duration |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Focused PQ-08 | 23 | 23 | 0 | 0 | 0 | 0 | 19.109 seconds |
| Complete regression | 1,071 | 1,071 | 0 | 0 | 0 | 0 | 2,091.143 seconds |

The focused tests are included in the full suite; their counts are not added together. The interrupted 27 October runs are excluded from passing evidence. The final code hashes match the frozen implementation tested by the completed regression. No existing test was modified.

Independent CSV calculations passed **8,240 numerical comparisons**, covering all **608 team × sprint cells**, each team's full-period aggregate, default and single/disjoint-sprint selections, and all team-comparison observations in the checked scopes. The source split is **28,868 original = 28,848 accepted + 20 quarantined**, with independent verification of the exclusion rules.

Actual authenticated browser checks passed at **1440-pixel desktop** and **390-pixel mobile** widths. All six chart arrays match the independent evidence; all five cards, exactly three findings, team/sprint/empty selections and supporting values work. There are **zero detected numerical-label collisions, zero horizontal page overflow and zero uncaught JavaScript errors**. Mobile charts stack vertically. The completed screenshots were also visually inspected.

Overnight authorization expiration was resolved through the existing documented `src.reporting_remediation --pq06-corrections` procedure, without changing pipeline code, timestamps on source records or the quality rules. The new private generation has identical source hashes and the same reporting quality result: **13 PASS / 0 FAIL / 0 ERROR / 1 NOT_EVALUATED**, global **BLOCK**. The existing current AI-feed gate remains unchanged; this is dependency-scoped authenticated internal task reporting.

Preservation checks confirm unchanged bytes for the original datasets/workbook, original database, all earlier reporting generations, credentials, original metric SQL and previous implementation files, both protected files and the Git index. All **723 prior employment disclosures, 308 prior quantitative atoms, 888 reproofs and 162 leave partitions** remain unchanged. Runtime use appended **14 authorized employment disclosures** under the fresh generation and **608 task atoms**; the complete retained ledger validates against its signed receipt. No disclosure history was deleted or reset.

Local machine evidence is under ignored `data/logs/pq08/`: `focused.xml`, `regression.xml`, their exit-code JSON files, `independent.json`, `browser/checks.json`, `preservation.json` and `final_results.json`. Generated databases, exports, logs, caches and credentials are not source deliverables.

## Screenshot evidence

- [Desktop, 1440 pixels](../../../docs/evidence/pq08/team_productivity_desktop.png)
- [Mobile, 390 pixels](../../../docs/evidence/pq08/team_productivity_mobile.png)

## Boundaries

This implements PQ-08 only. Previous dashboard calculations and charts, source/warehouse records, metric SQL, authentication, prior disclosure history and the two protected files are preserved. No new dependency, model, ETL pipeline, warehouse migration, optional burndown or PQ-09 feature is introduced. No Git write operation is performed. Production certification, live task-board integration, historical staffing/capacity and individual assignment-effective history remain outside this dashboard's supported evidence.

## Source deliverables

Modified existing files:

- `app.py` — adds the Team Productivity navigation entry.
- `README.md` — adds one factual PQ-08 result row and documentation link.

New files:

- `pages/5_Team_productivity.py`
- `src/productivity_metrics.py`
- `src/productivity_reporting.py`
- `src/productivity_charts.py`
- `tests/test_productivity.py`
- `scripts/verify_pq08.py`
- `scripts/capture_pq08.py`
- `phase-2/docs/task-documentation/pq08_team_productivity.md`
- `docs/evidence/pq08/team_productivity_desktop.png`
- `docs/evidence/pq08/team_productivity_mobile.png`

The two scripts are reproducible verification utilities. The two PNGs are required screenshot deliverables. Files under `data/logs/pq08/` are local verification artifacts; private disclosure-ledger/receipt updates are runtime authorization state, not files to stage. The pre-existing changes to `docs/company_data_remediation.md` and `docs/evidence/pq04_b6_summary.json` are unrelated and remain untouched.
