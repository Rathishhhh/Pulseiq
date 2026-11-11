# Phase 2 — People, Productivity & Cost Analytics

[Project guide](../README.md) · [Phase 1](../phase-1/README.md) · [Phase 3](../phase-3/README.md) · [Restructuring verification](../docs/repository-restructuring/REPORT.md)

Phase 2 turns Phase 1's validated warehouse, governed metrics and authenticated release services into operational people and cost analysis. Attendance and leave explain recorded availability; attrition distinguishes actual departures from historical risk; productivity describes sample-board delivery; payroll reconciles employer spending; budget and KPI views compare those actuals with supplied plans. The five pages share the same application and disclosure history.

All five implementations are present. Restricted outputs, sample coverage and missing targets remain explicit. Task reports retain historical test and branch statements; those describe the original checkpoints. The [current restructuring report](../docs/repository-restructuring/REPORT.md) records checks performed for this documentation change.

## Task and implementation map

| Task | Objective | Implementation | Documentation | Evidence |
| --- | --- | --- | --- | --- |
| PQ-06: Attendance & Leave Trends | Understand attendance, lateness, overtime and approved requests | [Page](../pages/3_Attendance_and_leave.py), [metrics](../src/attendance_metrics.py), [calendar](../src/attendance_calendar.py) | [Decisions, corrections and acceptance](docs/task-documentation/pq06_attendance_leave.md) | [Verification chronology](docs/task-documentation/pq06_attendance_leave.md#final-dashboard-correction-audit-26-october-2026); original browser outputs are local-only |
| PQ-07: Attrition Analytics | Separate observed exits from uncertain historical risk | [Page](../pages/4_Attrition.py), [reporting](../src/attrition_reporting.py), [snapshot](../src/attrition_snapshot.py) | [Methodology](docs/task-documentation/pq07_attrition.md) | [Historical-risk desktop](docs/evidence/screenshots/pq07_historical_20261027/attrition_desktop.png), [mobile](docs/evidence/screenshots/pq07_historical_20261027/attrition_mobile.png) |
| PQ-08: Team Productivity Dashboard | Review delivery and friction with fair comparison context | [Page](../pages/5_Team_productivity.py), [metrics](../src/productivity_metrics.py) | [Definitions and two-team audit](docs/task-documentation/pq08_team_productivity.md) | [Desktop](../docs/evidence/pq08/team_productivity_desktop.png), [mobile](../docs/evidence/pq08/team_productivity_mobile.png) |
| PQ-09: Payroll Cost Dashboard | Reconcile payroll and compare safe aggregate costs | [Page](../pages/6_Payroll.py), [reconciliation](../src/payroll_reconciliation.py) | [Payroll and later M10 policy alignment](docs/task-documentation/pq09_payroll_cost.md) | [Current M10 evidence](../docs/evidence/pq09/m10_policy/verification.json), [desktop](../docs/evidence/pq09/m10_policy/payroll_desktop.png) |
| PQ-10: Budget vs Actual & KPI Targets | Compare original plan, actual cost and supported operational targets | [Page](../pages/7_Budget_vs_actual.py), [warehouse extension](../src/budget_warehouse.py) | [Methodology](docs/task-documentation/pq10_budget_vs_actual.md), [final acceptance](docs/task-documentation/pq10_final_acceptance.md) | [Validation](../docs/evidence/pq10/acceptance/validation.json), [36-case audit](../docs/evidence/pq10/acceptance/noncomparable_36.csv) |

## Shared architecture and sources

```text
Preserved employee history + attendance + leave + tasks + payroll + plans
  -> Phase 1 validated reporting generation / unchanged governed SQL
  -> authenticated page-specific reporting adapters
  -> signed disclosure and financial-block checks
  -> metrics / Plotly charts / Streamlit controls
  -> separate numerical, test and browser evidence
```

The [official metric dictionary](../03_Data/csv/metric_dictionary.csv), [source data](../03_Data/csv/), [Phase 1 governance guide](../phase-1/docs/task-documentation/pq04_governed_metrics.md) and [shared remediation history](../docs/company_data_remediation.md) establish authority. Each task's `*_metrics.py`, `*_reporting.py` and `*_charts.py` modules separate arithmetic, authorized release and presentation. Read the latest correction/policy section in each task report before interpreting older restrictions.

## PQ-06: Attendance & Leave Trends

**Business objective.** Help managers inspect attendance, late arrivals, overtime and approved leave without confusing company-calendar context with employee exposure or approved requests with leave actually taken.

**Implementation and technologies.** Python/DuckDB [attendance_metrics.py](../src/attendance_metrics.py), [attendance_reporting.py](../src/attendance_reporting.py), [attendance_privacy.py](../src/attendance_privacy.py) and [attendance_calendar.py](../src/attendance_calendar.py) feed the [Streamlit page](../pages/3_Attendance_and_leave.py) and [Plotly chart module](../src/attendance_charts.py). [attendance_demo.py](../src/attendance_demo.py) provides a distinct synthetic mode. Correction provenance is retained in [reporting_corrections.py](../src/reporting_corrections.py).

**Sources, metrics and decisions.** Employee-month `fact_attendance_monthly`, `fact_leave`, employee history, leave types and `dim_date` supply the inputs. [M13](../sql/metrics/M13.sql) uses present plus half unpaid half-days divided by scheduled days; [M14](../sql/metrics/M14.sql) uses late arrivals divided by present days. Period rates divide summed components. Overtime hours are recorded attendance hours, not payroll-paid hours or overtime pay. Exact-status `Approved` leave duration is assigned to request start month and source-key department; cross-month requests are not distributed as daily consumption. Regional holiday applicability is absent, so calendar analysis stays at company level.

**Dashboard.** Date/department controls, KPI cards and eight visualizations show trends, late arrivals, overtime, approved leave and verified calendar context, with scoped numerical findings and restrictions. Leave/cost/date warnings are explained in the [task guide](docs/task-documentation/pq06_attendance_leave.md). Filters do not authorize a restricted company total merely because a narrower department-month value can be released.

**Verification, evidence and outcome.** [test_attendance.py](../tests/test_attendance.py), [test_attendance_app.py](../tests/test_attendance_app.py), [test_attendance_privacy.py](../tests/test_attendance_privacy.py), [test_attendance_final.py](../tests/test_attendance_final.py) and [test_pq06_corrections.py](../tests/test_pq06_corrections.py) cover formulas, calendars, correction evidence, presentation and privacy. [verify_pq06.py](../scripts/verify_pq06.py), [verify_pq06_final.py](../scripts/verify_pq06_final.py) and [capture_pq06_final.py](../scripts/capture_pq06_final.py) provide independent numerical/browser procedures. The task report records 2,191 independent comparisons and a historical 1,020-test checkpoint; these are not a fresh execution claim. Existing screenshots and detailed browser receipts remain in ignored local `data/logs/pq06_final/visual/` and related PQ-06 log directories named in the report. No versioned PQ-06 screenshot bundle is supplied; a fresh clone must reproduce captures rather than expect those local files.

**Limitations.** Company-wide metrics can remain restricted. Recorded maternity durations are retained where holiday deductions lack an authoritative policy. Regional holidays and individual schedules cannot be inferred. [prediction_research.py](../src/prediction_research.py) and [test_prediction_research.py](../tests/test_prediction_research.py) document a separate research baseline; it is not an approved deployed prediction model or a current-risk feed.

## PQ-07: Attrition Analytics

**Business objective.** Identify observed departure patterns and expose source-supplied historical risk responsibly, without treating predicted exits as actual events or ranking named employees.

**Implementation and technologies.** The [page](../pages/4_Attrition.py), [metrics](../src/attrition_metrics.py), [reporting](../src/attrition_reporting.py), [historical snapshot adapter](../src/attrition_snapshot.py) and [charts](../src/attrition_charts.py) reuse Streamlit, Plotly, DuckDB, CompanyService and retained disclosure proofs.

**Sources and governed measures.** [M03 exits](../sql/metrics/M03.sql), [M04 monthly attrition](../sql/metrics/M04.sql), employee SCD history and monthly headcount support actuals. Multi-month rates use `100 × sum(exits) / sum(opening headcount)`, an exposure-weighted monthly measure, distinct from M05 rolling annual attrition. Calendar tenure bands are evaluated at exit, not from current employee attributes. [M27](../sql/metrics/M27.sql) supports only the separately validated September 30, 2026 historical cohort here: 425 records, with five older records excluded from that snapshot.

**Dashboard and decisions.** Three KPI cards and six actual-attrition charts cover monthly and department exits/rates, tenure at exit and voluntary/other exits. A separate orange historical-risk chart carries **Predicted, not certain** and its date. Default actual scope is October 2025–September 2026. Protected months remain gaps; authorized complementary groups may be pooled only with a valid disclosure proof. M03 minimum is five, M04 opening population and M27 minimum are ten. No identities, scores or personal reasons enter the payload.

**Verification and outcomes.** [test_attrition.py](../tests/test_attrition.py), [verify_pq07.py](../scripts/verify_pq07.py) and [capture_pq07.py](../scripts/capture_pq07.py) cover arithmetic, historical attribution, inference protection and actual browser behavior. The [task report](docs/task-documentation/pq07_attrition.md) records 57 exits and 1.1676% weighted monthly attrition for its default historical scope, three reconciled findings, 154 independent checks and the final focused-test chronology. Review [original actual dashboard](docs/evidence/screenshots/pq07_attrition_20261027/attrition_desktop.png), [later historical-risk desktop](docs/evidence/screenshots/pq07_historical_20261027/attrition_desktop.png) and [later mobile](docs/evidence/screenshots/pq07_historical_20261027/attrition_mobile.png) as separate checkpoints.

**Limitations.** Current accepted risk predictions remain empty, DQ-C11 remains `NOT_EVALUATED` in the documented context and the global gate remains `BLOCK`. The task does not train a model or refresh historical prediction timestamps. Tenure charts show the distribution of departures, not tenure-specific attrition rates.

## PQ-08: Team Productivity Dashboard

**Business objective.** Review delivery reliability and recorded friction while avoiding misleading comparisons of story points or reference team sizes as universal productivity measures.

**Implementation and technologies.** [productivity_metrics.py](../src/productivity_metrics.py), [productivity_reporting.py](../src/productivity_reporting.py), [productivity_charts.py](../src/productivity_charts.py) and the [page](../pages/5_Team_productivity.py) implement Python/DuckDB calculations, authenticated release and six Plotly visualizations.

**Sources, metrics and decisions.** Validated `fact_task`, `dim_team` and `dim_sprint` support [M22 completion](../sql/metrics/M22.sql), [M23 on-time delivery](../sql/metrics/M23.sql), [M24 completed points](../sql/metrics/M24.sql) and [M25 cycle time](../sql/metrics/M25.sql). Blocked, reopened and unfinished-overdue counts are supplemental factual measures. Cycle time uses calendar days between started/completed dates for Done tasks; overdue unfinished work uses the documented September 30 source cutoff. Fixed team × sprint cells and signed partition proofs prevent unsafe subtraction. Employment identity history is not guessed from task creation dates.

**Dashboard.** Team and sprint controls update cards and sprint charts; comparison charts explicitly retain all authorized teams in the selected sprints and highlight the selected team. The default is Platform Core, Sprints 33–38. Three recalculated findings distinguish delivery, friction and endpoint changes. Work mix and reference team size provide context without claiming historical FTE normalization or health ranking.

**Verification and outcomes.** [test_productivity.py](../tests/test_productivity.py), [verify_pq08.py](../scripts/verify_pq08.py) and [capture_pq08.py](../scripts/capture_pq08.py) cover arithmetic, thresholds, partition overlap/tampering and rendering. The [task guide](docs/task-documentation/pq08_team_productivity.md) supplies a fully worked Platform Core versus Payments & Billing source comparison for Sprint 38. Existing [desktop](../docs/evidence/pq08/team_productivity_desktop.png) and [mobile](../docs/evidence/pq08/team_productivity_mobile.png) screenshots remain at their producer's established path.

**Limitations.** Task records are a sample feed; story points are locally estimated and unsuitable for direct cross-team output ranking. Current dimension sizes do not establish historical staffing. Correlation among delays, blocked work and reopens does not identify causes.

## PQ-09: Payroll Cost Dashboard

**Business objective.** Explain gross payroll, employee take-home pay and employer cost, reconcile official monthly reference totals, and compare department/role aggregates without revealing individual salaries.

**Implementation and technologies.** [payroll_metrics.py](../src/payroll_metrics.py), [payroll_reporting.py](../src/payroll_reporting.py), [payroll_reconciliation.py](../src/payroll_reconciliation.py), [payroll_charts.py](../src/payroll_charts.py) and the [page](../pages/6_Payroll.py) use DuckDB, Python Decimal, signed evidence, Streamlit and Plotly.

**Sources and governed measures.** Validated payroll items, payroll runs, effective employee/role history and ledger postings supply [M07 gross](../sql/metrics/M07.sql), [M08 net](../sql/metrics/M08.sql), [M09 employer cost](../sql/metrics/M09.sql) and [M10 employer cost per employee](../sql/metrics/M10.sql). M10 is department-month employer cost / distinct paid employees. A multi-month selected-period ratio is explicitly an extension using distinct people across that selection. The finance grouping pools D00+D10 as Other departments; roles remain within approved fixed financial blocks.

**Decisions and dashboard.** Four cards, monthly trends, department comparisons, role analysis, exact monthly M10 tables and reconciliation share the selected scope. The later October 29 M10 policy alignment supersedes earlier count-only refusals: minimum five and complete safe salary blocks remain mandatory; individual cent-transfer witnesses demonstrate salary ambiguity while permitting authorized denominators. Read the report's leading current-policy section before its historical limitations. The source-backed June INR 18,450 paired posting correction is explained, not achieved by inserting a balancing entry.

**Verification and outcomes.** [test_payroll.py](../tests/test_payroll.py), [verify_pq09.py](../scripts/verify_pq09.py) and [capture_pq09.py](../scripts/capture_pq09.py) check money, grain, historical role attribution, salary inference and browser behavior. The [M10 receipt](../docs/evidence/pq09/m10_policy/verification.json) and [task report](docs/task-documentation/pq09_payroll_cost.md) record the later 28,008 comparisons with no mismatch and 10/10 default department-group ratios. Review [desktop](../docs/evidence/pq09/m10_policy/payroll_desktop.png), [mobile](../docs/evidence/pq09/m10_policy/payroll_mobile.png), [filtered month](../docs/evidence/pq09/m10_policy/payroll_department_month.png) and [roles](../docs/evidence/pq09/m10_policy/payroll_roles_desktop.png). Earlier [evidence](../docs/evidence/pq09/) remains intact.

**Limitations.** Official monthly company reference totals do not imply official department reference totals. Unresolved source identities and duplicate business keys remain excluded from validated reporting with evidence retained. Unsafe under-five monetary blocks/complements remain protected. External validation-vault paths in historical commands are owner-specific; they are not dependencies supplied by a fresh clone. Use existing authorized signed reconciliation evidence where supported.

## PQ-10: Budget vs Actual & KPI Targets

**Business objective.** Compare employer spending against the original budget and show which operational target comparisons are supported, restricted or missing.

**Implementation and technologies.** [budget_warehouse.py](../src/budget_warehouse.py) builds the additive `data/pq10.duckdb` extension. [budget_metrics.py](../src/budget_metrics.py), [budget_reporting.py](../src/budget_reporting.py), [budget_privacy.py](../src/budget_privacy.py), [budget_charts.py](../src/budget_charts.py) and the [page](../pages/7_Budget_vs_actual.py) combine exact financial arithmetic, governed inputs and Streamlit/Plotly presentation.

**Sources, metrics and decisions.** [budget_payroll_dept_month.csv](../03_Data/csv/budget_payroll_dept_month.csv), [kpi_targets.csv](../03_Data/csv/kpi_targets.csv), validated M09 and governed attendance/overtime/attrition/task inputs define the comparisons. Variance is actual − budget: positive means overspend. Aggregate percentage uses total variance / total budget; zero/missing budgets do not supply meaningful percentages. The D00+D10 financial pool is one group; department KPI targets retain their original grain. Monthly attrition targets refer to M04, not M05 rolling annual attrition. Baseline scenarios are hypothetical, never approved revisions.

**Dashboard.** Month/department controls drive budget and actual cards, monthly comparison, overspend ranking, four KPI families, a status matrix, detailed source/target tables and two evidence-based recommendations. Protected and no-target observations are excluded from evaluated denominators. The [final acceptance report](docs/task-documentation/pq10_final_acceptance.md) explains all 36 originally non-comparable pool cases and the 13 comparisons safely restored, without exposing protected attrition counts.

**Verification and outcomes.** [test_budget.py](../tests/test_budget.py), [verify_pq10.py](../scripts/verify_pq10.py), [audit_pq10_acceptance.py](../scripts/audit_pq10_acceptance.py) and [capture_pq10.py](../scripts/capture_pq10.py) cover arithmetic, source mapping, repeated-query inference and browser selections. The [validation receipt](../docs/evidence/pq10/acceptance/validation.json), [36-row audit](../docs/evidence/pq10/acceptance/noncomparable_36.csv), [desktop](../docs/evidence/pq10/acceptance/budget_desktop.png), [mobile](../docs/evidence/pq10/acceptance/budget_mobile.png) and [KPI matrix](../docs/evidence/pq10/acceptance/kpi_status_matrix.png) support the documented 5,055 comparisons and historical 1,172-test full checkpoint. Of 360 default department-month-KPI observations, 310 were evaluated, 41 protected and nine lacked targets.

**Limitations.** Missing task targets/appropriate task-grain actuals remain unavailable. No approved budget revision history exists. The rejected private-cohort inference prototype remains quarantined rather than published. The global AI-feed quality restriction and production-access limitations are unchanged by successful financial reconciliation.

## Verification procedures

Follow the [root installation and reporting preparation](../README.md#run-locally). From the **repository root**:

```powershell
.venv\Scripts\python.exe -m pytest -q tests/test_attendance.py tests/test_attendance_app.py tests/test_attendance_privacy.py tests/test_attendance_final.py tests/test_pq06_corrections.py
.venv\Scripts\python.exe -m pytest -q tests/test_attrition.py tests/test_productivity.py
.venv\Scripts\python.exe -m pytest -q tests/test_payroll.py tests/test_budget.py
```

Independent verifier entry points are linked in each task section. Inspect their arguments and documented output policy before use; some append signed disclosures or write established evidence files. Run database/ledger work and browser checks serially. Browser captures require [development dependencies](../requirements-dev.txt), an authorized local app and locally available browser tooling. Use new output locations where supported and preserve prior receipts. Full-suite commands and this change's actual results are in the [root verification guide](../README.md#verification) and [restructuring report](../docs/repository-restructuring/REPORT.md).

## Documentation placement and phase outcome

The six task/acceptance narratives are in `docs/task-documentation/`; four original PQ-07 screenshots are in `docs/evidence/screenshots/`. PQ-08–PQ-10 producer-dependent evidence remains in root `docs/evidence/`, with direct links above. Runtime logs and private ledger histories remain in their established ignored locations. No existing report was moved into a Phase 2 `reports/` directory, so no empty reports folder was created.

Together these tasks provide source-traceable operational actuals, honest uncertainty and privacy-aware cost/target comparisons for Phase 3's financial and executive views. They do not establish production approval or causal business outcomes.
