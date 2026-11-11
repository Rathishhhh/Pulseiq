# Phase 3 — Finance, Intelligence & Executive Analytics

[Project guide](../README.md) · [Phase 1](../phase-1/README.md) · [Phase 2](../phase-2/README.md) · [Restructuring verification](../docs/repository-restructuring/REPORT.md)

Phase 3 combines the earlier governed people/cost foundation with ledger finance, receivables, department comparisons, historical AI signals and executive review. PQ-11 establishes P&L and expense interpretation; PQ-12 separates receivables from observed cash movement; PQ-13 aligns department-month measures; PQ-14 labels historical flags and supplied forecasts honestly; PQ-15 assembles eight governed KPIs with detail navigation and A4 output.

All five implementations are present. Completion of implementation does not remove missing source references, privacy restrictions or partial acceptance requirements. Existing evidence supports historical internal review, not production certification. The latest documented PQ-15 runtime fix supersedes the older root README's unresolved-import warning; [its report](../docs/pq15_runtime_import_fix.md) and [receipt](../docs/evidence/pq15/runtime/acceptance.json) retain the exact provenance.

## Task and implementation map

| Task | Objective | Implementation | Documentation | Evidence |
| --- | --- | --- | --- | --- |
| PQ-11: P&L & Expense Analytics | Explain profitability and spending without double counting | [Page](../pages/8_Profit_and_loss.py), [SQL](../sql/dashboard/profit_loss.sql), [metrics](../src/profit_loss_metrics.py) | [Task report](docs/task-documentation/pq11_profit_loss.md), [source audit](docs/task-documentation/pq11_financial_source_audit.md) | [Financial checks](../docs/evidence/pq11/verification.json), [blocked reference tie-out](../docs/evidence/pq11/financial_tie_out.csv) |
| PQ-12: Invoices, Receivables & Cash Flow | Prioritize collections and explain scoped cash movement | [Page](../pages/9_Receivables_and_cash_flow.py), [SQL](../sql/dashboard/receivables.sql), [reporting](../src/receivables_reporting.py) | [Methodology and acceptance](docs/task-documentation/pq12_receivables_cash_flow.md) | [Verification](../docs/evidence/pq12/verification.json), [exact financial comparisons](../docs/evidence/pq12/financial_checks.csv) |
| PQ-13: Cross-Department Impact View | Compare people, cost and activity at a consistent grain | [Page](../pages/10_Cross_department.py), [SQL](../sql/dashboard/cross_department.sql), [metrics](../src/cross_department_metrics.py) | [Task and later independent audit](../docs/pq13_cross_department.md) | [Reference reconciliation](../docs/evidence/pq13/reconciliation.json), [later acceptance](../docs/evidence/pq13/quality_review/acceptance.json) |
| PQ-14: AI Signals Dashboard | Expose review leads and forecast uncertainty without invented accuracy | [Page](../pages/11_AI_signals.py), [metrics](../src/ai_signals_metrics.py), [reporting](../src/ai_signals_reporting.py) | [Rules, source audit and limitations](docs/task-documentation/pq14_ai_signals.md) | [Acceptance](../docs/evidence/pq14/acceptance.json), [forecast errors CSV](../docs/evidence/pq14/forecast_errors.csv) |
| PQ-15: Executive Company Health Scorecard | Give executives eight traceable headline measures and drill-through | [Page](../pages/12_Executive_scorecard.py), [reporting](../src/scorecard_reporting.py), [UI](../src/scorecard_ui.py) | [Original handoff](../docs/pq15_executive_scorecard.md), [latest runtime correction](../docs/pq15_runtime_import_fix.md) | [Latest acceptance](../docs/evidence/pq15/runtime/acceptance.json), [A4 PDF](../docs/evidence/pq15/runtime/light/executive_a4.pdf) |

## Architecture and review boundaries

```text
Validated payroll / ledger / invoices / payments / bank / people / task facts
  + separately retained historical anomaly and prediction feeds
  -> unchanged governed metrics and reusable dashboard SQL
  -> authenticated signed reporting services and disclosure checks
  -> finance / department / AI pages
  -> executive KPI assembly -> eight cards -> detailed pages + A4 print
```

The [warehouse ER diagram](../docs/pq02_star_schema.md) and [Phase 1 metric architecture](../phase-1/docs/task-documentation/pq04_governed_metrics.md#scope-and-architecture) apply here. Each analytical page reads approved aggregates through reporting adapters. Independent verifier scripts rederive source arithmetic; they are not runtime dependencies on private answer keys. Original source exports, original warehouse and signed history remain separate from corrected private reporting generations.

## PQ-11: P&L & Expense Analytics

**Business objective.** Make revenue, profit, expense categories and vendor spending explainable to finance reviewers without mixing ledger totals with bill detail or forcing an unavailable headline reconciliation.

**Implementation and technologies.** Python/Decimal, DuckDB [profit_loss.sql](../sql/dashboard/profit_loss.sql), [profit_loss_metrics.py](../src/profit_loss_metrics.py), [profit_loss_reporting.py](../src/profit_loss_reporting.py), [profit_loss_charts.py](../src/profit_loss_charts.py) and the [Streamlit page](../pages/8_Profit_and_loss.py) implement the governed financial presentation.

**Sources, metrics and technical decisions.** `fact_ledger`, `dim_account`, `fact_expense` and vendor dimensions supply financial postings and bill attribution. [M16](../sql/metrics/M16.sql) uses service-revenue detail accounts 4001–4004; interest account 4900 remains separate. [M17](../sql/metrics/M17.sql) derives net profit from revenue/expense postings; [M18](../sql/metrics/M18.sql) is net profit / service revenue despite the dictionary's Operating margin name. Expense detail accounts are used without heading totals. Expense bills map to existing ledger spending and are not added again. Negative adjustments remain visible.

**Dashboard.** A selected month controls financial cards, P&L, category totals/change, top-ten vendors, three findings, three hypotheses and tie-out download; the trend is explicitly full history, April 2025–September 2026. The [source audit](docs/task-documentation/pq11_financial_source_audit.md) explains the paired June payroll posting correction and independent corroboration.

**Verification and supported outcome.** [test_profit_loss.py](../tests/test_profit_loss.py), [verify_pq11.py](../scripts/verify_pq11.py), [audit_pq11_financial_source.py](../scripts/audit_pq11_financial_source.py) and [capture_pq11.py](../scripts/capture_pq11.py) cover exact source math, ledger/bill mapping, privacy, preservation and browser presentation. Existing [verification](../docs/evidence/pq11/verification.json), [source comparison](../docs/evidence/pq11/financial_source_comparison.csv), [test chronology](../docs/evidence/pq11/test_results.json), [desktop](../docs/evidence/pq11/profit_loss_desktop.png), [mobile](../docs/evidence/pq11/profit_loss_mobile.png) and [dark screenshot](../docs/evidence/pq11/dark/profit_loss_desktop.png) support the task report. Later display-correction screenshots remain in [final_corrections](../docs/evidence/pq11/final_corrections/). Historical numerical verification reports 19,858 comparisons with zero mismatches; that is distinct from the current restructuring regression.

**Limitations.** The source workbook README contains row counts, not official revenue/expense/profit reference amounts. The [headline tie-out](../docs/evidence/pq11/financial_tie_out.csv) remains `BLOCKED` with absent reference/difference fields. Internal arithmetic passing does not satisfy that missing reference. Bill/vendor populations cover attributed expenses, not every ledger cost. The current AI-feed quality restriction is separate.

## PQ-12: Invoices, Receivables & Cash Flow

**Business objective.** Explain outstanding customer balances, due-date ageing, observed settlement behavior and a reviewable collections queue, while keeping cash movement within the evidence actually supplied.

**Implementation and technologies.** [receivables.sql](../sql/dashboard/receivables.sql), [receivables_metrics.py](../src/receivables_metrics.py), [receivables_reporting.py](../src/receivables_reporting.py), [receivables_charts.py](../src/receivables_charts.py) and the [page](../pages/9_Receivables_and_cash_flow.py) use DuckDB, Decimal, authenticated reporting and Plotly.

**Sources, metrics and decisions.** Invoice, invoice-payment, client, bank-statement and ledger facts are evaluated at the fixed **September 30, 2026** snapshot. Payment events aggregate to invoice grain before joins. Open statuses are exactly `SENT`, `OVERDUE`, `PARTIALLY_PAID`; balances retain documented negative/carried-in cases rather than silently disappearing. Age buckets include not due, 1–30, 31–60, 61–90 and 90+ days; day 90 belongs to 61–90. [M21](../sql/metrics/M21.sql) anchors overdue reconciliation. [M20](../sql/metrics/M20.sql) remains a governed DSO definition and is distinct from observed fully settled-invoice days-to-pay.

**Dashboard.** Outstanding/overdue cards, ageing, client payment behavior versus agreed terms, overdue exposure, collections priorities and monthly customer receipts versus identifiable bank outflows support review. Client filters scope receivables/collections and matching receipts; unallocated company outflows are not implied to be client costs. The cash-period control is separate from the fixed ageing cutoff.

**Verification and outcomes.** [test_receivables.py](../tests/test_receivables.py), [verify_pq12.py](../scripts/verify_pq12.py) and [capture_pq12.py](../scripts/capture_pq12.py) cover exact status rules, bucket edges, payment aggregation, balances, settlement dates, bank movement and UI behavior. [Financial comparisons](../docs/evidence/pq12/financial_checks.csv), [verification JSON](../docs/evidence/pq12/verification.json), [test summary](../docs/evidence/pq12/test_results.json), [focused XML](../docs/evidence/pq12/focused_tests.xml) and [historical full regression XML](../docs/evidence/pq12/regression_tests.xml) support the documented 9,509 source comparisons. Inspect [light desktop](../docs/evidence/pq12/light/receivables_desktop.png), [client scope](../docs/evidence/pq12/light/receivables_client.png), [mobile](../docs/evidence/pq12/light/receivables_mobile.png), [dark desktop](../docs/evidence/pq12/dark/receivables_desktop.png) and [browser receipt](../docs/evidence/pq12/light/browser_checks.json).

**Limitations.** No opening cash, complete internal-transfer coverage, client allocation of all outflows or full accounting cash-flow statement is established. Observed payment speed uses verified fully settled invoices; partial/inconsistent records do not acquire invented settlement dates. Snapshot receivables cannot supply an arbitrary historical trend.

## PQ-13: Cross-Department Impact View

**Business objective.** Compare workforce scale, payroll, overtime, leave and attrition at department-month grain, exposing co-occurrence for investigation without claiming causation or multiplying independent fact tables.

**Implementation and technologies.** The [reusable SQL](../sql/dashboard/cross_department.sql) aggregates facts separately before joining. [cross_department_metrics.py](../src/cross_department_metrics.py), [cross_department_reporting.py](../src/cross_department_reporting.py), [cross_department_charts.py](../src/cross_department_charts.py) and the [page](../pages/10_Cross_department.py) supply authenticated DuckDB/Plotly analysis. The [task report](../docs/pq13_cross_department.md) remains at its original path because the page explicitly refers users to it.

**Sources, measures and decisions.** Headcount, payroll, attendance, approved leave and employee history yield 891 department-month keys, with 198 keys having payroll/attendance coverage in the documented source window. Older activity/cost fields stay null. The ten financial reporting groups preserve Other departments pooling. M01 headcount, M09 employer cost and M04 attrition retain their definitions; overtime cost is recorded payroll `overtime_pay`, already included in employer cost. Leave retains the PQ-06 request-start convention and uses ending headcount for its per-person comparison. Range attrition uses summed components, not averaged rates.

**Dashboard.** Month/range and group controls update cards, a bubble comparison, a labelled department-axis alternative when attrition is identical/protected, exact monthly/comparison tables, numerical findings and authorized CSV export. Small or inferable rates remain protected, and unavailable older values remain gaps.

**Verification and supported outcome.** [test_cross_department.py](../tests/test_cross_department.py), [verify_pq13.py](../scripts/verify_pq13.py), [reconcile_pq13.py](../scripts/reconcile_pq13.py) and [capture_pq13.py](../scripts/capture_pq13.py) separate source, release, authorized reference and browser checks. [Reference reconciliation](../docs/evidence/pq13/reconciliation.json), [comparison CSV](../docs/evidence/pq13/department_comparison.csv), [independent audit](../docs/evidence/pq13/independent_audit/verification.json) and [later acceptance](../docs/evidence/pq13/quality_review/acceptance.json) support the documented 2,376 applicable reference matches. Later [light desktop](../docs/evidence/pq13/quality_review/light/cross_department_desktop.png), [mobile](../docs/evidence/pq13/quality_review/light/cross_department_mobile.png), [dark desktop](../docs/evidence/pq13/quality_review/dark/cross_department_desktop.png) and [chart detail](../docs/evidence/pq13/quality_review/light/comparison_chart_desktop.png) retain presentation evidence after the initial implementation.

**Limitations.** The authorized reference has no leave fields; no leave-reference match is asserted. Optional task fields have source/quarantine coverage qualifications documented in the audit. Correlation does not prove operational impact or causation. Local private reference paths are not bundled prerequisites for ordinary dashboard use.

## PQ-14: AI Signals Dashboard

**Business objective.** Help reviewers prioritize historical anomaly leads and understand the supplied forecast outlook while distinguishing estimated exposure, uncertainty, current-feed eligibility and measurable accuracy.

**Implementation and technologies.** [ai_signals_metrics.py](../src/ai_signals_metrics.py), [ai_signals_reporting.py](../src/ai_signals_reporting.py), [ai_signals_charts.py](../src/ai_signals_charts.py) and the [page](../pages/11_AI_signals.py) reuse Python/DuckDB, CompanyService and Plotly. No new model training or forecast engine is claimed. [M26](../sql/metrics/M26.sql), [M27](../sql/metrics/M27.sql) and [M28](../sql/metrics/M28.sql) retain their official definitions; historical exposure ranking is a separately labelled review measure.

**Sources and decisions.** Retained `reporting_history.fact_anomaly` contains 405 historical flags: 184 payroll flags with estimated INR 31,421,239.07 exposure and 221 attendance flags without monetary estimates. Missing exposure is not zero or confirmed loss. The accepted forecast feed contains 72 records for October 2026–March 2027, trained through September 2026; known actuals end September 2026. Original `lower_80`/`upper_80` endpoints are labelled **80% range**, with no invented statistical interpretation or calibration.

**Dashboard.** Category controls update historical exposure ranking, counts, tables and narrative. Independent forecast controls choose metric, authorized scope, model/vintage and display period; solid actuals and dashed forecasts retain gaps and an observed cutoff. The error table/download records `AWAITING_ACTUAL`. Every AI chart visibly displays **AI-generated, for human review**. Historical attrition risk links back to PQ-07's protected product.

**Verification and outcomes.** [test_ai_signals.py](../tests/test_ai_signals.py), [verify_pq14.py](../scripts/verify_pq14.py) and [capture_pq14.py](../scripts/capture_pq14.py) cover input semantics, errors, privacy grouping, disclosures, chart labels, exports and themes. [Acceptance](../docs/evidence/pq14/acceptance.json), [numerical receipt](../docs/evidence/pq14/verification.json), [forecast error CSV](../docs/evidence/pq14/forecast_errors.csv), [focused XML](../docs/evidence/pq14/focused_tests.xml), [desktop](../docs/evidence/pq14/light/ai_signals_desktop.png), [mobile](../docs/evidence/pq14/light/ai_signals_mobile.png), [dark](../docs/evidence/pq14/dark/ai_signals_desktop.png) and [error table](../docs/evidence/pq14/light/forecast_error_table.png) support the documented 436 independent matches and source-limited implementation acceptance.

**Limitations.** There are zero matched forecast/actual months, so observed MAE/MAPE/coverage remain unavailable. Point error is forecast − actual; APE requires a genuine nonzero actual. Current anomaly/risk feed restrictions and the global gate `BLOCK` remain. Historical flags do not establish coverage of all operational transactions.

## PQ-15: Executive Company Health Scorecard

**Business objective.** Give executives a concise, inspectable monthly health view with direct access to supporting dashboards and a usable one-page print, without inventing company goals or compliance thresholds.

**Implementation and technologies.** [scorecard_metrics.py](../src/scorecard_metrics.py), [scorecard_reporting.py](../src/scorecard_reporting.py), [scorecard_ui.py](../src/scorecard_ui.py), [scorecard.css](../assets/scorecard.css) and the [Streamlit page](../pages/12_Executive_scorecard.py) compose previously governed actuals, targets where valid, prior periods and navigation. [app.py](../app.py) integrates the page. Read the [original handoff](../docs/pq15_executive_scorecard.md), [source/target audit](../docs/pq15_final_acceptance_audit.md), [enhancement](../docs/pq15_executive_enhancement.md), [department-status/A4 correction](../docs/pq15_final_correction.md), then [runtime import correction](../docs/pq15_runtime_import_fix.md).

**Governed inputs and decisions.** Eight headline metrics are M01 headcount, M05 rolling annual attrition, M13 attendance, M22 sample-task completion, M09 employer payroll cost, M17 net profit, M18 dictionary-named operating margin and M21 overdue receivables. Supporting department target checks retain M04 monthly attrition separately from M05 and departmental payroll budgets separately from operational `kpi_targets`. M18 is net profit / service revenue, not conventional EBIT margin. No company goals or official company amber bands are supplied, so availability/factual states replace unsupported company compliance claims. M21 retains its fixed snapshot and unavailable MoM trend.

**Dashboard.** Month selection updates the eight cards' Value, Target/availability, Trend, Status and Explore destination, supporting department achievement/exception details and executive summary. Desktop uses two rows of four cards; mobile and themes retain readability. Print styling supports a one-page A4 landscape scorecard. Eight Explore links preserve relevant month context.

**Verification and outcomes.** [test_scorecard.py](../tests/test_scorecard.py) covers arithmetic, target semantics, navigation, formatting and real Streamlit page initialization, including a stale cached UI module. [verify_pq15.py](../scripts/verify_pq15.py), [audit_pq15_targets.py](../scripts/audit_pq15_targets.py) and [capture_pq15.py](../scripts/capture_pq15.py) provide independent source, browser and actual-print procedures. Latest [runtime acceptance](../docs/evidence/pq15/runtime/acceptance.json), [page-initialization XML](../docs/evidence/pq15/runtime/page_initialization_tests.xml), [full historical XML](../docs/evidence/pq15/runtime/regression_tests.xml) and [numerical receipt](../docs/evidence/pq15/runtime/verification.json) record 1,428 historical full-suite passes and 589 independent numerical matches. These are archived results, separate from the present regression.

Inspect [light desktop](../docs/evidence/pq15/runtime/light/executive_desktop.png), [mobile](../docs/evidence/pq15/runtime/light/executive_mobile.png), [dark desktop](../docs/evidence/pq15/runtime/dark/executive_desktop.png), [September A4 PDF](../docs/evidence/pq15/runtime/light/executive_a4.pdf), [July A4 PDF](../docs/evidence/pq15/runtime/light/executive_2026-07-01_a4.pdf), [print review](../docs/evidence/pq15/runtime/print_review.json) and [browser receipt](../docs/evidence/pq15/runtime/light/browser_checks.json). The original [acceptance plan](docs/task-documentation/pq15_acceptance_plan.md) remains explicitly pre-implementation evidence.

**Runtime correction and remaining limitations.** The documented ImportError arose from a long-lived worker retaining an older UI module without `summary_html`; the narrowly scoped reload guard and real-page tests resolved that case. The runtime-fix receipt reports PASS, including the previously failing server. Overall original acceptance still has three PARTIAL requirements: missing approved company goals, missing official amber policy and unmeasured two-minute first-time usability. The fix does not certify those requirements or production access.

## Reproduce and verify

Use the [root setup guide](../README.md#run-locally) and execute from the **repository root**:

```powershell
.venv\Scripts\python.exe -m pytest -q tests/test_profit_loss.py tests/test_receivables.py
.venv\Scripts\python.exe -m pytest -q tests/test_cross_department.py tests/test_ai_signals.py
.venv\Scripts\python.exe -m pytest -q tests/test_scorecard.py
```

The task sections link each independent verifier and browser capture. Inspect arguments first: tools may append disclosure history or write existing default outputs. Serialize database/ledger access and captures, preserve signed history and use new output directories where supported. Do not rebuild or re-date historical evidence merely to make it appear current. Development browser dependencies are in [requirements-dev.txt](../requirements-dev.txt); the local-owner launcher remains private. The [restructuring report](../docs/repository-restructuring/REPORT.md) gives the actual full-suite and initialization results for this change.

## Documentation placement and phase outcome

Five safe task/audit/plan documents reside in `docs/task-documentation/`. The cross-department report and five runtime/tool-dependent PQ-15 narratives remain in root `docs/`. All PQ-11–PQ-15 evidence bundles remain at their established root `docs/evidence/` paths because producers, consumers and historical artifact manifests depend on them; they are directly indexed above. No safe existing Phase 3 evidence/report bundle was relocated, so empty `evidence/` and `reports/` folders were not created.

Together these tasks deliver an integrated historical finance/intelligence/executive review path with source-backed arithmetic and visible limits. Phase 4 (PQ-16–PQ-20, Go-Live and Final Submission) is planned and unimplemented; its detailed requirements await the official task scope. No Phase 4 directory or functionality is introduced here.
