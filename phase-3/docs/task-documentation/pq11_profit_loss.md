# PQ-11 — Profit & Loss and Expense Analytics

Acceptance date: 2 November 2026. Scope: PQ-11 only. Branch: `pq-11-profit-loss-expenses`. No Git mutations or publication were performed.

## A. Executive implementation summary

The authenticated Streamlit page implements monthly service revenue, ledger expenses, net profit, profit percentage, expense categories, category movements, top-10 vendors, a selected-month P&L, downloadable financial tie-out, exactly three numerical findings and three explicitly unproven hypotheses. It uses actual validated company data, the existing M16–M18 definitions and the existing application launcher/navigation.

**Implementation is available for internal review. Official README financial reconciliation is BLOCKED:** the supplied workbook's `README` sheet contains record counts, but no revenue, expense or profit reference amounts, financial reporting period or reference currency. Missing references and differences remain blank, never zero or MATCH. The separate current-AI-feed quality BLOCK remains in effect. This is not production certification or a 100/100 claim.

## B. Requirement-by-requirement acceptance

Evidence abbreviations: **N** = [independent financial verification](../../../docs/evidence/pq11/verification.json); **S** = [source audit](../../../docs/evidence/pq11/source_audit.json); **B** = [browser checks](../../../docs/evidence/pq11/browser_checks.json), [dark checks](../../../docs/evidence/pq11/browser_dark_checks.json); **T** = [test results](../../../docs/evidence/pq11/test_results.json); **P** = [preservation](../../../docs/evidence/pq11/preservation.json). Final checklist: **34 PASS / 0 FAIL / 5 BLOCKED**, with all five blocked items concerning missing financial headline references.

| Acceptance item | Status | Evidence |
| --- | --- | --- |
| Correct source tables used | PASS | S; reporting ledger/accounts/bills/vendors |
| Account hierarchy understood | PASS | S; five headings, 42 detail accounts |
| Group accounts not double-counted | PASS | N, T; heading exclusion and derived-parent fixture |
| Joins do not inflate totals | PASS | N; 501 individual bill links; unique identities |
| Financial sign conventions verified | PASS | S, N; debit minus credit, negative adjustments retained |
| Governed metric logic implemented | PASS | M16–M18 plus connection-local SQL extensions |
| Monthly revenue correct | PASS | N; all 18 months |
| Monthly expenses correct | PASS | N; all 18 months |
| Monthly profit correct | PASS | N; official M17 and exact income/expense bridge |
| Margin percentage correct | PASS | N; ratio of summed components, zero-safe |
| Category totals correct | PASS | N; complete ledger and bill populations reconciled separately |
| Top-10 vendor ranking correct | PASS | N, B; deterministic rank and full-bill denominator |
| Selected-month P&L correct | PASS | N, T, B; exported rendered values checked |
| Authoritative README figures located | BLOCKED | README inspected; financial figures absent |
| Reference financial scope understood | BLOCKED | No reference period or financial definition supplied |
| Revenue headline tie-out completed | BLOCKED | Missing financial reference |
| Expense headline tie-out completed | BLOCKED | Missing financial reference |
| Profit headline tie-out completed | BLOCKED | Missing financial reference |
| Differences investigated | PASS | S, N; missing evidence distinguished from numerical mismatch |
| Reconciliation evidence produced | PASS | [76-row financial tie-out](../../../docs/evidence/pq11/financial_tie_out.csv) |
| Streamlit page integrated | PASS | app.py navigation; T, B |
| Financial KPI cards working | PASS | Four exact selected-scope KPIs; T, B |
| Monthly financial chart working | PASS | Three traces; full-history scope labelled; B |
| Expense category chart working | PASS | All selected ledger categories; B |
| Vendor chart working | PASS | Top 10, sorted by amount; B |
| Month selector working | PASS | Four individual months plus all-month scope; B |
| P&L table working | PASS | Five financial lines; exported values verified; B |
| Three findings displayed | PASS | Dynamic margin and vendor observations; T, B |
| Three hypotheses included | PASS | All three opened in actual browser; B |
| Professional desktop layout verified | PASS | 1440px screenshots and visual inspection |
| Mobile layout verified | PASS | 390px screenshots, filters, CSV values, no page overflow |
| Dark/light compatibility maintained | PASS | Explicit light/dark server themes; B |
| Focused tests executed | PASS | T; completed JUnit XML |
| Full regression executed | PASS | T; 1,214 completed tests, zero failures/errors/skips, exit 0 |
| Independent numerical checks completed | PASS | N; 19,858 comparisons, zero mismatches |
| Previous dashboards preserved | PASS | P; all 1,172 pre-existing tests pass within the 1,214-test suite |
| Documentation updated | PASS | This report and README |
| Required evidence captured | PASS | Screenshots, tie-out, numerical/source/browser evidence |
| No unauthorized Git operations | PASS | Read-only status/branch/diff/ls-files; no staging/commit/push |

## C. Source-data audit

| Table | Grain/key | Rows | Use |
| --- | --- | ---: | --- |
| fact_ledger | Journal line / line_id | 6,784 | Authoritative accrual P&L |
| dim_account | Account / account_code | 47 | Names, classifications, heading/detail and parent mapping |
| fact_expense | Expense bill / expense_id | 501 | Vendor spending and bill-category control, before GST |
| dim_vendor | Vendor / vendor_id | 30 | Actual fictional vendor names |

The reporting period is **April 2025–September 2026**, 18 real months. Dates come from ledger `posting_period`/`entry_date` and bill `expense_date`, not payment dates. Date keys and accounting months are independently checked. INR is documented in the data dictionary; the facts have no per-row currency column. The financial feeds have dictionary definitions and published warehouse grains, but no dedicated column-level financial `data_contracts` entries; ingestion acceptance is not represented as an additional source certification.

The hierarchy contains five non-postable headings and 42 details, including five income details and 19 expense details. The warehouse's verified `parent_account_code` normalizes source strings such as `5000.0` to `5000`. Cycles, missing parents, children of detail accounts and contradictory account classifications fail explicitly.

All 1,789 P&L journal lines are used; 4,995 balance-sheet lines are outside the P&L. There are zero heading postings in the real ledger, zero duplicate physical keys, zero unmapped bill vendors/categories and zero bill-to-ledger exceptions. All 501 bills are retained, including 23 unpaid bills. Their missing paid dates, payment modes and payment entry IDs are legitimate. The ledger has 5,688 blank cost centres; company P&L totals do not require a department mapping and do not discard these lines. Five blank parent values belong to roots. Required amount/date/key inputs are populated.

The ledger includes a **March 2026 INR 1,800,000 professional-fee accrual** and its **April INR -1,800,000 reversal**. Both remain in their posting periods. The earlier source-backed June payroll correction remains in the existing reporting generation: independent payroll-run/component calculation corroborates a **-INR 18,450** adjustment to one original 5001 debit; PQ-11 does not change any financial record or manufacture a balancing entry. Original inputs and previous generations remain intact.

The [final independent financial source audit](pq11_financial_source_audit.md) reproduces the original workbook's higher June expenses and traces the exact difference to the pre-existing paired correction of **JL-005614 (5001 debit)** and **JL-005643 (2100 credit)** in **JE-002094 / PR-2026-06**. It documents original and validated values, direct workbook payroll corroboration, unchanged historical periods, vendor-bill controls and the targeted 45-test result. It supplements this acceptance checkpoint without replacing its original evidence.

## D. Architecture and implementation

`Preserved CSV/workbook → existing ETL/warehouse → source-evidenced reporting generation → reporting_metrics.M16/M17/M18 → PQ-11 connection-local governed views → authenticated reporting service → Streamlit/Plotly`.

The SQL extensions are `pq11_account_month`, `pq11_financial_month`, `pq11_expense_category_month`, `pq11_bill_category_month` and `pq11_vendor_month` in `sql/dashboard/profit_loss.sql`. They are temporary views deployed on a read-only connection; they do not modify the signed reporting database or introduce another metric framework. Monetary grouping remains exact DuckDB DECIMAL. Python composes scopes, ranks and presentation records; it does not redefine M16 or M17. The official M18 ratio is checked against the exact components, and selected-period percentages use a ratio of sums.

`CompanyProfitLossService` requires the existing host `CompanyService`, a valid caller, fresh signed artifacts and signed disclosure history. It requires financial/source checks C01, C02, C03, C04, C08, C12, C13 and C14 to PASS. Missing source/identity/period/amount or official-metric disagreement fails closed. The source is accessed through parameterized month predicates. The payload contains only company financial aggregates, vendor/category names and counts; no employee identifiers, submitter/approver identities, individual payroll or credentials are returned.

Existing M16–M18 have no employee minimum in the metric dictionary. Vendor identities are legitimate fictional vendor names. Workforce/privacy rules remain unchanged. Category-level company payroll totals do not add an employee, department or role drill-down. A [read-only salary privacy extension audit](../../../docs/evidence/pq11/privacy_extension.json) checks the existing approved role/month blocks: a paired cent transfer in fixed/gross/net/employer pay keeps all prior payroll aggregates, employee counts and every new company-month ledger category/P&L value fixed. Other account components are unchanged. Where a financial pool spans source departments, separately released native overtime rates remain fixed at zero. This extends the existing protected gross/net/employer-pay witness; it does not invent a positive-recipient minimum for legitimate company ledger categories.

## E. Financial definitions

| Measure | Authoritative definition |
| --- | --- |
| Signed journal amount | debit − credit |
| Service revenue, M16 | −SUM(signed amount), detail accounts 4001–4004; excludes GST |
| Other income | −SUM(signed amount), interest account 4900 |
| Expenses | SUM(signed amount), detail expense accounts 5xxx |
| Net profit, M17 | −SUM(signed amount), detail 4xxx and 5xxx |
| Net profit percentage, M18 | net profit / service revenue × 100; undefined at zero revenue |
| Vendor expenditure | SUM(amount_excl_gst), bill month and vendor; includes unpaid bills |
| Category/vendor share | selected category/vendor amount / entire corresponding selected population × 100 |

The metric dictionary labels M18 “Operating margin” but defines its numerator as **net profit including interest**. The page states **Net profit / service revenue** to make that source definition explicit; it does not call this gross margin. The financial bridge is **service revenue + other income − expenses = net profit**.

Only detail accounts enter aggregation; heading totals are derived. For September 2026, expense children total **INR 65,615,715.87**. The displayed expense total is that amount once. Adding the derived 5000 heading again would incorrectly produce **INR 131,231,431.74**. A fixture deliberately posts INR 9,999 to each heading and proves neither can inflate revenue, expenses or profit.

Bills overlap the ledger: every bill links to exactly one `EXPENSE` journal category line, on the same date, for the same pre-GST amount. Payable, GST and payment legs are not additional expenses. Bills are used for vendor attribution, never added to ledger expenditure. Ledger-only costs and adjustments explain the remaining population difference.

No monetary acceptance tolerance is needed for the independent calculations: all monetary differences are exactly zero. A future headline tie-out tolerance is **INR 0.01**, consistent with two-decimal journal amounts, but cannot be evaluated without a reference. Official M18 uses floating-point division: its maximum representation residual versus independent Decimal is **3.08566621672e-15 percentage points**, below the explicit 1e-12 pp comparison tolerance. This residual is disclosed rather than described as exact floating-point equality. P&L/component ratio calculations reconcile exactly in Decimal; Plotly alone receives presentation floats.

## F. Verified financial results

All amounts are INR. The independent verifier checks every available month and the combined scope.

| Period | Service revenue | Other income | Expenses | Net profit | Profit / service revenue |
| --- | ---: | ---: | ---: | ---: | ---: |
| Apr 2025 | 71,075,300.00 | 0.00 | 64,761,237.08 | 6,314,062.92 | 8.883625% |
| Mar 2026 | 74,883,800.00 | 237,672.00 | 59,644,117.23 | 15,477,354.77 | 20.668495% |
| Apr 2026 | 83,447,700.00 | 0.00 | 71,999,728.50 | 11,447,971.50 | 13.718738% |
| Jun 2026 | 81,787,200.00 | 400,322.00 | 65,229,001.35 | 16,958,520.65 | 20.734932% |
| Sep 2026 | 80,268,200.00 | 333,495.00 | 65,615,715.87 | 14,985,979.13 | 18.669883% |
| All 18 months | 1,259,204,600.00 | 1,725,452.00 | 1,036,246,464.42 | 224,683,587.58 | 17.843295% |

Each month's P&L components and every category/vendor amount, share and ranking are independently compared with original CSV/Decimal calculations. Selected-period monetary and Decimal-ratio differences are zero. Category month-over-month changes are also independently checked, including categories without postings in one complete ledger month.

## G. README reconciliation

The authoritative source is **03_Data/PulseIQ_Dataset.xlsx → README**, not the repository README. Its headline section is at rows 15–27: row 21 gives 6,784 journal lines and row 22 gives 743 invoices/501 bills; it supplies no financial headline. The workspace workbook is byte-identical to the supplied official working-kit workbook; see [reference source check](../../../docs/evidence/pq11/reference_source_check.json). Inspection accessed README only for references and did not open locked validation materials.

| Metric, all 18 months | Independently calculated | README reference | Absolute difference | Status |
| --- | ---: | --- | --- | --- |
| Service revenue | INR 1,259,204,600.00 | Not supplied | Not evaluable | BLOCKED |
| Other income | INR 1,725,452.00 | Not supplied | Not evaluable | BLOCKED |
| Expenses | INR 1,036,246,464.42 | Not supplied | Not evaluable | BLOCKED |
| Net profit | INR 224,683,587.58 | Not supplied | Not evaluable | BLOCKED |

The [complete 76-row tie-out](../../../docs/evidence/pq11/financial_tie_out.csv) contains these four measures for 18 individual months and the combined period. Reference/difference fields are blank, with explicit BLOCKED reasons and INR 0.01 potential tolerance. Source-ledger, category, vendor and official-metric reconciliation PASS are separate controls; none is substituted for the unavailable README comparison. Finance must supply authoritative amounts, dates, currency and definitions before this core acceptance item can pass.

## H. Expense and vendor verification

All-period categories sum to **INR 1,036,246,464.42**. Vendor bills and bill categories independently sum to **INR 168,245,930.00**; all 501 bill links match without multiplication. The **INR 868,000,534.42** difference is the ledger population outside bills, including payroll, depreciation, bank charges and manual adjustments. It is not an unmatched-vendor loss.

All 30 vendor mappings are unique and matched. Ranking first sums all selected bills per vendor, then sorts by amount descending with vendor ID as the deterministic tie-break. Shares divide by **all selected bills**, not the top-10 subtotal. Unknown mappings are retained as explicit “Unmapped vendor [ID]” or category labels; unsafe duplicate identities fail before a join. Fixtures prove both behaviors.

Across all 18 months, Skyline Realty Holdings leads with **INR 16,879,440.00** (10.03% of bill spending). The top 10 total **INR 102,423,100.00**, or 60.88% of the entire bill population. September rankings differ correctly with the month filter. Category movements expose spending changes: April 2026 incentives/bonus increased **INR 9,467,647.06** versus March; salaries increased **INR 3,630,082.51**. These are recorded account changes, not proof of an underlying operational cause.

## I. Dashboard implementation

The page defaults to September 2026. Its month selector also supports all 18 months. Four KPI cards, the P&L, category/vendor views, category movements, reconciliation and exactly three findings follow the selected scope. The monthly chart intentionally retains full April 2025–September 2026 history and says so directly. Prior-month comparisons require consecutive available months; no comparison is fabricated for the first period or a gap.

Three interactive Plotly charts provide exact hovers: monthly revenue/expenses/profit; sorted ledger categories with amount/share/rank; sorted top-10 vendors with names, amounts, full-population shares and ranks. Supporting tables retain all vendors and category changes. Five P&L lines distinguish amounts from percentages. CSV download retains missing reference fields. The reasoning section contains three collapsible hypotheses and their evidence needs.

Styling is scoped to PQ-11, with readable captions, transparent chart/card surfaces in both themes, wrapped category/vendor labels, four uncrowded trend date labels and mobile card stacking. Tables support internal horizontal scrolling on phones, with a visible explanation and an exact CSV alternative for the tie-out. No shared stylesheet was rewritten.

## J. Three financial findings

These reproduce the default September dashboard's three selected-scope observations:

1. **Margin weakened:** August–September 2026 service revenue fell **INR 1,191,200.00** and net profit/service revenue fell **27.16% → 18.67%**, a decline of **8.49 pp**. Compare cost growth and adjustments before assigning a pricing/efficiency explanation.
2. **Vendor concentration:** Marina Business Park LLP led September bill spending at **INR 2,074,800.00**, **21.31%** of September's **INR 9,737,570.00** bills before GST. This identifies a contract to review; it does not prove overpricing.
3. **Vendor scope is limited:** September's top 10 vendors accounted for **INR 8,534,250.00**, **87.64%** of bills, against **INR 65,615,715.87** total ledger expenses. Salaries & Wages alone were **INR 49,168,204.89**. Management must review workforce/ledger costs alongside vendor concentration rather than treating top-10 spend as company expenditure.

## K. Three financial hypotheses

These explain how revenue could grow while margin falls; they are not asserted causes. March–April 2026 is a real example of rising revenue and falling profit percentage, but accounting movements alone cannot prove an operational mechanism.

| Possible cause and effect | Data needed | Verification method | Current support |
| --- | --- | --- | --- |
| Delivery costs outpace sales; extra staffing or purchased services absorb sales growth | Employee/run costs, contractor hours/rates, project revenue, billable hours/utilization | Separate headcount, pay rate and utilization changes; compare cost growth with revenue | Partial: ledger/payroll totals exist; project utilization and contractor hours do not |
| Sales shift toward lower-margin work; cheaper or costly-to-deliver services dilute the ratio | Service-line quantities, price/discount history and matched project/client delivery costs | Bridge sales mix, price and unit cost within consistent service/project groups | Partial: four M16 service lines exist; quantities, discount history and matched project costs do not |
| Overheads rise or credits reverse; cloud/rent/professional fees and timing offset sales growth | Vendor bills, account changes, accrual/reversal links, usage, contract rates, allocation schedules | Bridge account-level movements; inspect reversals and normalize recurring costs with evidence | Partial: bills/manual reversals exist; usage, contract and allocation evidence do not |

## L. Automated testing and reproduction

Completed full regression: **1,214 passed, 0 failed/errors/skipped; exit 0; JUnit duration 1,949.552 seconds**. This includes all 1,172 unchanged pre-existing tests and 42 PQ-11 tests. Final focused run: **42 passed, 0 failed/errors/skipped; exit 0; JUnit duration 15.169 seconds**. Completed XML is copied into the evidence directory. The final focused run additionally verifies explicit C02/C08 dependency guards added while the full regression was already running; prior-task code is unchanged. Partial dot progress and interrupted processes are not passes. The power cut terminated the earlier release regression without XML completion; those logs are retained.

```powershell
# Rebuild only when signed evidence is stale or financial SQL/source changes.
.venv\Scripts\python.exe -m src.reporting_remediation --pq06-corrections
# Preserve prior budget artifacts before rebuilding this additive extension.
.venv\Scripts\python.exe -m src.budget_warehouse
.venv\Scripts\python.exe -m pytest tests/test_profit_loss.py -q --junitxml=data/logs/pq11/focused_acceptance.xml
.venv\Scripts\python.exe -m pytest -q --junitxml=data/logs/pq11/regression_resumed.xml
.venv\Scripts\python.exe scripts/verify_pq11.py
.venv\Scripts\python.exe scripts/verify_pq11.py --privacy
.venv\Scripts\python.exe scripts/verify_pq11.py --preservation
.venv\Scripts\python.exe -m pip check
git diff --check
```

The preservation `--baseline` command is for starting a new authorized change audit, before the runtime refresh; do not overwrite this acceptance run's existing `before.json` or backup artifacts. Monetary fixtures are test-only, not generated business data. New tests cover signs, group inflation, parent aggregation, duplicate/unknown joins, missing inputs, zero revenue, classification, ranking/shares, month/P&L consistency, references, authentication, quality boundaries, actual AppTest navigation and signed-out behavior. Existing tests are unchanged.

Independent numerical verification completed **19,858 comparisons with zero mismatches**, exit 0. The read-only privacy audit checked **7,340 records across 180 existing payroll atoms and 558 approved role/month blocks**, minimum five employees per block; source/history changes were both zero. Dependency compatibility (`pip check`) and Git whitespace checks also exited 0.

## M. Browser and visual verification

Launch through the documented localhost owner workflow:

```powershell
.venv\Scripts\python.exe -m src.local_dashboard --port 8531 --reuse-credential
.venv\Scripts\python.exe -u scripts/capture_pq11.py
```

Actual authenticated Chrome tests passed at **1440px desktop** and **390px mobile** in explicit light and dark server themes. Desktop checks September 2026, April 2025, March 2026, April 2026 and all months; mobile checks September and April 2026. The harness checks exact rendered KPIs, every chart amount/name/share/rank, date-label non-overlap, CSV-exported P&L values, blocked tie-out downloads, three opened hypotheses, no individual identifiers, no horizontal page overflow, no metric clipping and zero browser errors. Startup and sidebar navigation succeeded.

Dark verification uses a second localhost launcher at 8532 with `STREAMLIT_THEME_BASE=dark`, background `#0e1117`, secondary background `#262730`, text `#fafafa`; no repository theme configuration was changed. The harness verifies computed light/dark page backgrounds. Use `--url http://127.0.0.1:8532 --theme dark --output data/logs/pq11/browser_dark --screenshots docs/evidence/pq11/dark`.

Screenshots: [desktop](../../../docs/evidence/pq11/profit_loss_desktop.png), [mobile](../../../docs/evidence/pq11/profit_loss_mobile.png), [all months](../../../docs/evidence/pq11/profit_loss_all_months.png), [dark desktop](../../../docs/evidence/pq11/dark/profit_loss_desktop.png), [dark mobile](../../../docs/evidence/pq11/dark/profit_loss_mobile.png), [dark all months](../../../docs/evidence/pq11/dark/profit_loss_all_months.png). Final screenshot visual review is recorded with acceptance evidence.

## N. Previous-task preservation

The prior source workbook/CSVs, original database, old reporting-generation databases/reports/manifests, protected tests and owner credential are hash-preserved. The baseline covers 269 tracked files and 81 prior private artifacts. The additive PQ-10 database/receipt are rebound to the refreshed source generation, with their previous bytes retained in `data/logs/pq11/before/`; source budgets and targets remain unchanged. All 4,528 pre-existing disclosure-history rows remain exact, including row multiplicity; normal new authorized-generation history entries are appended, never removed or rewritten.

Only `app.py` navigation and `README.md` are shared-file changes. Prior page implementations, metric formulas, privacy modules, source corrections and tests are unchanged. No employee or department filter was introduced into PQ-11. Functional preservation is established by the completed regression artifact, separately from source/hash preservation.

## O. Changed files and manual review list

| File | Purpose |
| --- | --- |
| app.py | Add one PQ-11 navigation entry |
| README.md | Document PQ-11 scope, launch, definitions, evidence and reference blocker |
| sql/dashboard/profit_loss.sql | Governed connection-local financial/category/vendor views |
| src/profit_loss_metrics.py | Source/hierarchy validation, selected-scope totals, rankings, category changes, P&L and findings/hypotheses |
| src/profit_loss_reporting.py | Authentication, signed-source/quality/history controls, official-metric and bill-ledger reconciliation |
| src/profit_loss_charts.py | Responsive interactive financial charts |
| pages/8_Profit_and_loss.py | Financial page, selector, tables, controls, insights and reference disclosure |
| tests/test_profit_loss.py | Focused fixtures and real-source/AppTest acceptance |
| scripts/verify_pq11.py | Independent original-CSV/Decimal calculations, source audit, tie-out and preservation checks |
| scripts/capture_pq11.py | Actual authenticated numerical/browser/screenshot acceptance |
| docs/pq11_profit_loss.md | Task-specific methodology, findings, acceptance and learning report |
| docs/evidence/pq11/ | Six screenshots, source/numerical/browser/preservation/test artifacts and tie-out |

Generated runtime data and interrupted logs stay under ignored `data/logs/pq11/` and existing private reporting locations. The user can manually review/stage the listed tracked/new files. No automated staging was performed.

The exact evidence files under `docs/evidence/pq11/` are:

```text
profit_loss_desktop.png
profit_loss_mobile.png
profit_loss_all_months.png
dark/profit_loss_desktop.png
dark/profit_loss_mobile.png
dark/profit_loss_all_months.png
verification.json
source_audit.json
reference_source_check.json
privacy_extension.json
browser_checks.json
browser_dark_checks.json
preservation.json
test_results.json
focused_acceptance.xml
regression_resumed.xml
financial_tie_out.csv
```

## P. Issues encountered and solutions

| Problem | Root cause / correction | Verification |
| --- | --- | --- |
| README profit tie-out unavailable | README contains record counts, no financial amounts/scope; retain missing references and BLOCKED | README audit, 76-row CSV and browser download |
| Service revenue minus expense differed from official profit | M17 also includes interest; expose 4900 as a separate P&L line | Exact source/official bridge for 18 months |
| Bills could duplicate ledger expenses | Bills and payable/GST/payment legs overlap existing postings; use ledger P&L and separate bill vendor population | 501 individual one-to-one posting/date/amount controls |
| Negative credit could be lost | A genuine prior-period accrual reverses in April; retain its signed amount | March/April independent and browser comparisons |
| Crowded phone trend dates / faint captions | Four well-separated date labels; scoped inherited theme colours and stronger captions | Actual 390px light/dark screenshots and DOM checks |
| Source-module updates remained in a running server | Restart the task-owned localhost instances before final evidence | Fresh browser runs against final source |
| Preservation path separators differed on Windows | Normalize stored paths before recognizing retained budget backups | Successful hash/history preservation audit |
| Power cut interrupted verification | Preserve incomplete logs; validate signed artifacts and resume only unfinished processes | Completed focused/numerical evidence retained; resumed full regression recorded separately |

Unresolved: Finance must provide authoritative headline reference amounts and definitions. Current AI-feed freshness/evaluation restrictions remain outside PQ-11. No unrelated later-phase functionality was implemented.

## Q. Beginner-friendly explanation

1. A **P&L** summarizes income, expenses and profit over a period. September service revenue plus interest minus expenses gives INR 14,985,979.13 net profit.
2. A **ledger** contains journal lines with debit, credit, date, account and source-document identifiers. Several lines can belong to one journal entry; they are not separate bills to add together.
3. **Account groups** are headings such as 5000 Expenses. Detail accounts such as 5101 Office Rent contain postings. `parent_account_code` connects the hierarchy.
4. **Double-counting** occurs when a derived parent balance is added to its children, or when bills are added to the ledger that already contains them. This implementation aggregates detail postings once and keeps bill analytics separate.
5. **Revenue, expenses and profit** use the source sign convention. Credit-positive service income plus interest minus debit-positive expenses gives profit; divide by service revenue for the official percentage. A zero denominator is undefined.
6. **Category aggregation** sums ledger postings for each expense account and month. A bill-only category view provides a separate control; it is not labelled as the full P&L population.
7. **Vendor rankings** first sum selected bills per vendor, then order the totals and take 10. Their shares use all selected bills, including vendors outside that list.
8. **Reconciliation** compares independently calculated amounts with another authoritative representation. Source and ledger agree here; a missing README reference cannot produce a successful external tie-out.
9. **SQL and DuckDB** perform exact governed grouping. **Python** validates access, compares controls and composes results. **Streamlit** renders the interface and **Plotly** renders interactive charts. The page receives authorized aggregates rather than raw employee data.
10. In an interview, explain the two financial grains, the group-account exclusion, GST/payment treatment, signed reversals, reused M16–M18 metrics, one-to-one bill links, independent Decimal checks and honest blocked-reference status. Demonstrate a month change and its exported P&L values.

## R. Acceptance verdict

Implementation, independent financial calculations, the completed 1,214-test regression, the final 42-test focused run, browser interaction, theme/responsive behavior, privacy/source preservation and documentation are **ready for human Git review**. All runnable checks passed. **Official headline reconciliation remains BLOCKED**, so PQ-11 must not be called fully reconciled, production-certified or unconditionally accepted. The unrelated current AI-feed quality BLOCK remains unchanged. The 39-item checklist records 34 PASS, zero FAIL and five reference-related BLOCKED items.

Suggested conventional commit: `feat(pq11): add governed profit and loss and expense analytics`.

Suggested PR title: `PQ-11: Profit & Loss and Expense Analytics with independent verification`.

These are suggestions for the user's manual Git workflow; no commit, push or PR was executed. PQ-12–PQ-15 and the complete Phase 3 report remain outside scope.
