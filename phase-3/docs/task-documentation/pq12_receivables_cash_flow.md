# PQ-12 — Receivables & Cash Flow

Implementation and acceptance report, 3 November 2026. Scope: PQ-12 Core and collections-priority Level-up only. Working branch verified as `main`, with a clean starting tree; the task's anticipated named branch was absent. All work stayed on `main`. No Git write or publication operation was executed.

## A. Executive Summary

The authenticated **Receivables & Cash Flow** page integrates fixed-cutoff receivables, five-category ageing, observed settlement speed versus agreed invoice terms, overdue client exposure, a transparent collections queue, and monthly customer receipts versus identifiable company bank outflows. The fixed financial cutoff is **30 September 2026**, not the execution date. Payment speed is measured from verified final payment events and is distinct from M20 DSO.

The available bank evidence supports real cash-out measurement. Cash In covers customer collections; interest is a separate bridge to bank movement. This is an authorized internal financial review, not a complete cash-flow statement or production certification. The unrelated current AI-feed quality BLOCK remains.

## B. Requirement-by-Requirement Checklist

All 51 numbered instructions were evaluated. PASS here means the stated PQ-12 requirement was fulfilled within its explicit financial scope, not global production certification. Evidence keys: **V** = [9,509 financial comparisons](../../../docs/evidence/pq12/verification.json), **T** = [completed test counts](../../../docs/evidence/pq12/test_results.json), **L/D** = [light](../../../docs/evidence/pq12/light/browser_checks.json)/[dark](../../../docs/evidence/pq12/dark/browser_checks.json) browser checks, **P** = [preservation](../../../docs/evidence/pq12/preservation.json). Sections below supply the source and methodology detail.

| # | Requirement | Verdict | Concrete evidence |
| --- | --- | --- | --- |
| 01 | Role | PASS | Financial engineering, DQ, UI and independent QA delivered; A–Q |
| 02 | Mission / Core / Level-up | PASS | Ageing, client behaviour, overdue exposure, cash and collections queue; V, L/D |
| 03 | Current branch | PASS | Clean initial tree; actual branch `main`, retained throughout; P |
| 04 | Git ownership | PASS | Read-only inspection only; no publication or Git mutations |
| 05 | Preservation | PASS | 306 tracked / 84 historical private files checked; all 4,576 prior disclosure rows retained; P |
| 06 | Full execution cycle | PASS | Implementation, debugging, T, V, L/D and this report |
| 07 | Architecture audit | PASS | Existing service, runtime, SQL, metrics, contracts and PQ-11 inspected; D |
| 08 | Dataset audit | PASS | Actual schemas/counts/dates/relationships and cash evidence; C, V |
| 09 | Source grain | PASS | 743 invoice rows after aggregating 709 events; 32 multi-event invoices; T, V |
| 10 | Governed definitions | PASS | M20/M21 unchanged; M21 exact tie; D, V |
| 11 | Reporting cutoff | PASS | Dictionary-supported 30 Sep 2026, visible historical/freshness context; L/D |
| 12 | Exact open statuses | PASS | SENT / OVERDUE / PARTIALLY_PAID only; T, E |
| 13 | Outstanding value | PASS | Unpaid balance INR 139,394,278; T, V |
| 14 | Payment reconciliation | PASS | Every invoice/payment checked; duplicates/orphans/negatives/overpayments fail closed; T, V |
| 15 | Due-date ageing | PASS | Calculated age; zero source-age/bucket disagreements; T, V |
| 16 | Five exhaustive buckets | PASS | Current plus requested ranges; boundaries through day 91; T, G |
| 17 | Bucket reconciliation | PASS | Exact INR 0.00 difference; V, G, L/D |
| 18 | Historical accuracy | PASS | Fixed snapshot; cash filters cannot restate balances; T, V |
| 19 | Days-to-pay definition | PASS | Verified final events; partial payments excluded; T, H |
| 20 | Client aggregation | PASS | 676-invoice denominator, client means/medians/terms/sample sizes; T, V |
| 21 | Client enrichment | PASS | Unique client key; contextual source labels; no contact values; T, V |
| 22 | Slow payers | PASS | Triveni 121.25 days vs 60 terms, 12 settlements; V, L/D |
| 23 | Overdue exposure | PASS | Money-ranked clients, shares, counts and oldest ages; V, L/D |
| 24 | Cash In | PASS | Actual dated receipts; all event fields and bank links checked; V |
| 25 | Cash-out source audit | PASS | Mapped 1001/1002; paid bills and journal conventions audited; C/I, V |
| 26 | Cash-out calculation | PASS | 582 identified payments; opening/transfers excluded; reversal/duplicate controls; T, V |
| 27 | Cash-flow scope | PASS | Customer collections vs company outflows; interest bridge and explicit limits; I, L/D |
| 28 | Missing cash-out evidence handling | PASS | No current blocker: defensible bank series exists; unknown classes withhold rather than fabricate; T, I |
| 29 | Reusable model | PASS | Five temporary SQL views and authenticated service; D |
| 30 | Financial precision | PASS | Decimal money, exact zero differences before display rounding; V |
| 31 | Independent audit | PASS | 9,509 expected/actual/difference/status checks; V |
| 32 | Dashboard integration | PASS | Actual Streamlit navigation and authentication; T, L/D |
| 33 | KPI section | PASS | Seven populated default cards; client net correctly withheld; T, L/D |
| 34 | Ageing visualization | PASS | Interactive five-bucket chart, exact values/shares and proof; L/D |
| 35 | Client visuals / Level-up | PASS | Payment speed, exposure and transparent collections queue; L/D |
| 36 | Cash visualization | PASS | 18-month bars/net, period filtering, exact numerical comparison; V, L/D |
| 37 | Filters / empty states | PASS | Client, start/end controls; honest no-overdue/no-settlement states; T, L/D |
| 38 | Visual system | PASS | Arial; navy/blue/orange and grey; white/light and dark backgrounds; L/D |
| 39 | Executive readability | PASS | 1440px/390px; no page/card overflow; readable labels; contrast 7.41/10.66; L/D |
| 40 | Exactly three findings / questions | PASS | Dynamic numerical observations and three distinguished questions; T, K/L, L/D |
| 41 | 75-day client scenario | PASS | Terms, reliability, exposure, concentration, liquidity and disputes; H/L, L/D |
| 42 | Focused tests | PASS | Final 50 passed, zero failures/errors/skips; T |
| 43 | Existing regression | PASS | 1,262 passed including all 1,214 prior tests; final guard coverage in 50-test run; T |
| 44 | Real browser QA | PASS | Chrome; two widths and themes, hovers, filters, exports, zero browser errors; L/D |
| 45 | Business completeness | PASS | All seven default KPIs and four populated charts; named slow payers, exact proof and working cash view; V, L/D |
| 46 | Documentation / evidence | PASS | This report, README, SQL, tests, CSV/JSON/XML and genuine screenshots |
| 47 | Problem log / learning | PASS | Root causes, fixes, limits and beginner explanations; Q |
| 48 | Acceptance verdict | PASS | Per-instruction matrix; Core and collections Level-up accepted within scope; R |
| 49 | Required report structure | PASS | Exact A–R sections in this report and handoff |
| 50 | Evidence quality | PASS | Actual paths, counts, values, commands and completed outputs; V/T/L/D/P |
| 51 | Stop / owner publication | PASS | Changes left unstaged and unpublished on `main`; no later task begun |

## C. Source Data and DQ Audit

All tables use the signed `reporting` namespace in the current private `data/remediation/<generation>/company.duckdb`; original `dw`, source CSVs/workbook and historical generations remain preserved.

| Table | Grain / key | Validated rows | Relevant fields / coverage |
| --- | --- | ---: | --- |
| `fact_invoice` | Invoice / `invoice_id` | 743 | `client_id`, issue/due/final-payment dates, status, GST-inclusive total, recorded paid, unpaid balance, cutoff age and bucket |
| `fact_invoice_payment` | Received event / `payment_id` | 709 | Unique payment IDs and references, invoice, actual date, amount, linked journal |
| `dim_client` | Client / `client_id` | 28 | Unique client key, name, terms and descriptive behaviour; contact information is withheld |
| `fact_ledger` | Journal line / `line_id` | 6,784 | Entry/date, account, debit, credit, debit-positive signed amount, source type/ID |
| `dim_account` | Account / `account_code` | 47 | Classification, heading flag, normal balance, mapped cash/bank accounts |
| `fact_expense` | Vendor bill / `expense_id` | 501 | 478 paid bills with payment dates/journals; 23 unpaid bills |

Invoice dates span **3 February 2025–30 September 2026**; received-payment dates **1 April 2025–29 September 2026**; journal dates **1 April 2025–30 September 2026**. There are **51 carried-in invoices**, and **32 invoices have multiple payments**. Invoice/payment/client warehouse and reporting row counts agree. Dates and required invoice money fields contain no nulls. Every invoice's date-derived contractual terms matches the client's source terms in this dataset.

The existing source-corroborated correction to **INV-00385** is retained: original `amount_paid=1,049,828`, `balance_due=-100`; independently summed payment events and invoice total both equal **1,049,728**, with matching last payment date. Validated reporting therefore records paid **1,049,728**, balance **0**. PQ-12 makes no source repair. The source record and historical evidence remain unchanged.

Current refreshed original-source quality is **2 PASS / 12 FAIL**, with historical failures retained. Validated reporting quality is **13 PASS / 1 NOT_EVALUATED**, global **BLOCK** because no accepted current AI inputs qualify for DQ-C11. PQ-12 requires the existing financial dependency checks plus its own contracts; it does not override the global gate.

## D. Existing Architecture and Integration

`app.py` adds a single navigation entry. `pages/9_Receivables_and_cash_flow.py` uses the existing local-owner session, `CompanyService`, signed generation, credential rotation/freshness validation, shared lock and read-only disclosure-ledger integrity check. No alternate authentication, reporting framework or payroll release route is introduced.

`src/receivables_reporting.py::CompanyReceivablesService.query` publishes financial aggregates only. `src/receivables_metrics.py::deploy/validate` deploys temporary SQL and validates source contracts. `sql/dashboard/receivables.sql` defines `pq12_payment_invoice`, `pq12_invoice`, `pq12_cash_journal`, `pq12_cash_month` and `pq12_receipt_month`. These temporary views do not modify the immutable reporting database. `src/receivables_charts.py::charts` receives authorized payloads and performs presentation only.

M21 is reconciled against the unchanged `reporting_metrics.m21`; its strict `due_date < report_date` rule remains. M20 is also unchanged: the current verified cutoff DSO is approximately **47.9977278306 days**, whereas observed average settlement time is **52.0769230769 days**. DSO estimates collection duration from closing receivables and recent credit sales; observed payment time measures actual settled invoices. Neither substitutes for the other.

## E. Open-Invoice Status Rules

Exactly **SENT, OVERDUE, PARTIALLY_PAID** qualify. The visible page methodology states all three. Source populations: 49 SENT, 12 OVERDUE, 1 PARTIALLY_PAID, 676 PAID, 4 CANCELLED and 1 DRAFT. PAID/CANCELLED/DRAFT are excluded from open totals. The DRAFT's **INR 1,028,724** is excluded. The partial invoice contributes its unpaid **INR 969,912**, not its full total. Invalid negative or inconsistent financial inputs fail closed; they are never silently clamped or discarded.

## F. Receivables and Ageing Formulas

For qualifying invoices at the validated snapshot:

- Open receivables = sum of nonnegative `balance_due`; `total_amount` includes GST and `amount_paid` is total received.
- For non-cancelled invoices, `total_amount − amount_paid = balance_due`; recorded paid must equal the sum of applicable events.
- Signed age = cutoff − due date, in calendar days. Current: age < 0; 0–30: 0 through 30; 31–60: 31 through 60; 61–90: 61 through 90; >90: 91 upward.
- Overdue uses **age > 0**, so due-today day 0 belongs to 0–30 but is not yet past due. Zero-balance invoices contribute no money.
- Open total minus the five bucket totals must equal exactly zero before rounding. Decimal money remains exact; only display rounds to two decimals. Journal balance validation retains the existing INR 0.005 tolerance. No monetary reconciliation needs a balancing adjustment.

The dictionary explicitly documents **30 Sep 2026** for cutoff fields; deployment validates it. Source `1-30 days`, `Not yet due` and `90+ days` labels normalize to the requested presentation. **Day 90 stays in 61–90**, regardless of the source's ambiguous final label. There are **zero source-age or bucket disagreements** on qualifying open invoices. No historical balance selector is offered because status/cancellation history is not reconstructed.

## G. Bucket Reconciliation with Actual Numbers

| Bucket | Outstanding INR | Invoices |
| --- | ---: | ---: |
| Not yet due / Current | 112,283,412.00 | 49 |
| 0–30 days | 22,133,626.00 | 10 |
| 31–60 days | 0.00 | 0 |
| 61–90 days | 1,940,982.00 | 1 |
| >90 days | 3,036,258.00 | 2 |
| **Five-bucket sum / Open receivables** | **139,394,278.00** | **62** |
| **Open minus bucket sum** | **0.00** | |

Past-due exposure is **INR 27,110,866.00**, or **19.4490522775%** of open receivables, across 13 invoices. It matches the unchanged M21 aggregate exactly. Current exposure is **80.5509477225%**. Zero in 31–60 is a verified absence of qualifying balances, not a missing-data placeholder.

## H. Days-to-Pay and Client Behaviour

Eligibility requires PAID status, positive invoice total, zero balance, event sum equal to total, all events dated no earlier than issue and no later than cutoff, and final event date equal to recorded last payment date. Actual days = final verified settlement date − invoice date. Partially paid invoices are excluded even though the source records a last-payment duration for one.

**676 eligible invoices**, **35,204 total calendar days**, mean **52.076923076923 days**. There are zero disagreements with source days-to-pay for eligible settlements. Client means use invoice counts, not payment-event counts or the mean of client means. The payload includes median, sample size, average invoice terms, average days beyond terms, client terms and explicitly descriptive source labels. All 28 clients have qualifying settlements in this dataset; the UI and tests also cover no-settlement states.

**Triveni Steel Industries** averages **121.25 days** against **60.00 contractual days**, across **12 settlements**, a **61.25-day** average delay. A 75-day cycle alone does not establish payment risk: it is 45 days late on 30-day terms, 15 late on 60-day terms, or within 90-day terms. Reliability, disputes, exposure, concentration and upcoming cash requirements determine Finance's response.

## I. Cash-In/Cash-Out Definitions and Coverage

Cash In sums unique customer payment events by **actual payment date**, including GST received, through cutoff. Each event's date, amount, bank debit and receivables credit must match one linked two-line receipt journal. Invoices and bills are never joined at payment-event grain when measuring balances.

Cash accounts are validated as **1001 Bank - Operating Account** and **1002 Petty Cash**, detail ASSET accounts with normal DEBIT balance. Actual movements in this dataset occur on 1001; there are no petty-cash postings. Debit minus credit increases cash when positive. All cash legs aggregate at balanced journal grain before movement classification. OPENING **INR 20,400,000** is excluded; an equal internal bank/cash transfer has zero external movement. The actual source contains no such transfer. Reversals/unknown cash classes require review and fail closed rather than being silently treated as payments. Exact duplicate journal signatures with different IDs are rejected. Repeated payroll-run references for different statutory liabilities are legitimate distinct payments.

| Identified bank payment class | Journals | Outflow INR |
| --- | ---: | ---: |
| Vendor / EXPENSE_PAYMENT | 478 | 185,830,816.70 |
| SALARY_PAYMENT | 17 | 702,928,628.39 |
| GST_SETTLEMENT | 18 | 159,383,919.30 |
| STATUTORY_REMITTANCE | 51 | 102,255,142.16 |
| BANK_CHARGES | 18 | 114,142.00 |
| **Total Cash Out** | **582** | **1,150,512,648.55** |

All 478 paid expense bills match their bank payment amount and paid date; 23 unpaid bills are not cash out. Salary payments are actual bank movements, distinct from payroll accruals. No payroll, invoice or bill expense is added again to cash out. Only 17 salary-payment periods exist; unposted future payments are not invented.

Across **April 2025–September 2026**: customer Cash In **1,419,349,558.00** minus Cash Out **1,150,512,648.55** = scoped Net **268,836,909.45**. Add separately recorded interest **1,725,452.00** = non-opening bank movement **270,562,361.45**; difference **0.00**. This scope is visibly labelled, including the exclusion of interest from customer receipts; it is not represented as a complete company cash-flow statement.

September alone: In **84,334,373.40**, Out **68,684,341.24**, scoped Net **15,650,032.16**; add interest **333,495.00** = bank movement **15,983,527.16**, difference **0.00**.

## J. Dashboard Components and Interactions

Seven populated default KPIs; interactive five-bucket ageing; ranked observed days versus contractual terms; ranked overdue money; collections queue; all-client behaviour detail; monthly grouped cash bars and net line; exact bucket/month tables and cash CSV export. Exactly three findings and three Finance questions are calculated/presented separately.

Client filtering updates snapshot cards, ageing, behaviour, exposure, collections, findings and customer receipts. Cash start/end filter only monthly cash metrics, chart, table and download. Company outflows remain explicitly company-wide on a client view, and client net is withheld because no client cost allocation exists. There are six meaningful cards on that view. A client with no overdue exposure gets an honest empty queue instead of an empty exposure chart. Reversed date selection gives a clear selection message.

The page reuses the existing Arial, navy/blue/orange visual system with grey net movement, transparent chart backgrounds, exact INR hovers and responsive cards. No more than three meaningful primary chart colours are used.

## K. Three Verified Business Findings

1. At cutoff, **INR 27,110,866.00** is past due out of **INR 139,394,278.00** open: **19.45%**. Prioritize outstanding exposure and lateness.
2. **Marina Media Works** leads the money-ranked queue at **INR 7,110,208.00**, **26.23%** of overdue exposure, across **2 invoices**; oldest **11 days**. Confirm disputes and the next payment commitment.
3. **Triveni Steel Industries** has the greatest average delay beyond terms: **61.25 days**; **121.25-day** observed cycle versus **60.00-day** terms across **12 settled invoices**. Review contractual compliance before escalation.

The dashboard computes these observations from each client scope. They are not hardcoded rankings or causal claims. The queue also exposes **Siruvani Agro Tech's INR 6,097,296**, with an oldest unpaid age of **548 days**, so amount rank does not hide extreme lateness.

## L. Three Finance Questions or Hypotheses

1. A major client consistently pays in 75 days: are agreed terms 30, 60 or 90 days? Check observed reliability, overdue balance, concentration, near-term cash requirements and unresolved disputes before choosing collection action.
2. Do concentrated overdue balances reflect disputes, missing purchase orders or slow approval? Inspect invoice acceptance, promised payment dates and credit-limit history before changing terms.
3. Will customer collections cover upcoming bank payments? Confirm salary, tax and vendor schedules and opening liquidity; displayed net excludes interest and is not a complete cash-flow statement.

## M. Focused Automated Test Results

Final completed run: **50 passed, 0 failed / errors / skipped, exit 0; JUnit duration 17.267 seconds**. [Completed XML](../../../docs/evidence/pq12/focused_tests.xml). This final run followed the visual fixes. Tests cover all allowed/excluded statuses, partial and multi-event payments, fan-out, bucket boundaries -1/0/1/30/31/60/61/90/91, zero balances, invalid dates, absent/duplicate clients, orphan/duplicate/negative/overpaid payments, final settlement eligibility, source-field discrepancies, cash signs, mapping, opening/transfers/reversals, duplicate journals, financial totals, authentication, source-quality guards, filters, signed-out withholding, charts, actual Streamlit navigation and honest within-terms wording.

## N. Full Regression Test Results

Completed full regression: **1,262 passed, 0 failed / errors / skipped, exit 0; JUnit duration 2,052.304 seconds**. [Completed XML](../../../docs/evidence/pq12/regression_tests.xml). This includes **all 1,214 unchanged pre-existing tests plus the first 48 PQ-12 tests**. Two additional controls (duplicate full-journal signatures and within-terms wording), final guard refinements and the subsequent theme/caption fixes are covered by the final **50-test focused run** and final browser runs. This is not a claim that a 1,264-test full suite was rerun. No partial dot output or interrupted run is counted as a pass.

## O. Independent SQL/Financial Reconciliation

`scripts/verify_pq12.py` reads preserved CSVs with independent Python/Decimal calculations. It compares every validated invoice paid/balance field, every payment ID's invoice/date/amount, bank-line dates/debits/credits, all five bucket amounts, open/overdue totals, client sample sizes/means/terms, ranked-exposure totals and monthly in/out/net/interest/bank movement. It tests all 28 client scopes and 18 individual monthly cash selections, confirming that period filtering cannot restate the snapshot. The original invoice correction is independently corroborated from source payments rather than copied from dashboard answers.

Final result: **9,509 comparisons, zero mismatches, exit 0**. Evidence: [machine-readable audit](../../../docs/evidence/pq12/verification.json), [expected/actual/difference/status comparisons](../../../docs/evidence/pq12/financial_checks.csv). Source schemas, row counts, correction details, dates and all selected payloads are retained. Exact zero monetary differences are required; no unexplained residual is accepted.

## P. Browser, Mobile, Theme and Screenshot Verification

**PASS: real Chrome, 1440px desktop / 390px mobile, light and dark themes, zero page/console errors; both capture commands exit 0.** The browser script compares all seven default KPI values and all four charts against the independent oracle, tests a real pointer Plotly hover, client selection (including an empty overdue queue), September period selection on both widths, table values and the explicit cash-download pointer action. All 18 exported cash months reconcile. No chart-axis clipping, KPI clipping or document-level horizontal overflow was detected. Wider tables scroll inside their frames, with a visible phone-swipe note.

Captions/headings/KPIs meet a measured minimum **7.4057:1 light / 10.6567:1 dark** contrast ratio. Genuine full-page screenshots were opened and visually inspected; the dark-theme background defect was fixed before the final captures. Native table CSV controls were invoked through their actual component export handlers because the canvas overlays their pointer targets; this validates rendered table content and is not a claim of a successful pointer click on those native toolbar buttons. The page's explicit monthly-cash download was clicked normally. No screenshot or theme PASS is inferred from unit tests.

Evidence: [light checks](../../../docs/evidence/pq12/light/browser_checks.json), [dark checks](../../../docs/evidence/pq12/dark/browser_checks.json), [desktop light](../../../docs/evidence/pq12/light/receivables_desktop.png), [mobile light](../../../docs/evidence/pq12/light/receivables_mobile.png), [client light](../../../docs/evidence/pq12/light/receivables_client.png), [desktop dark](../../../docs/evidence/pq12/dark/receivables_desktop.png), [mobile dark](../../../docs/evidence/pq12/dark/receivables_mobile.png), [client dark](../../../docs/evidence/pq12/dark/receivables_client.png).

## Q. Files Changed, Issues, Fixes, Limitations and Learning Notes

Existing files changed: `app.py` (one navigation entry), `README.md` (PQ-12 scope and evidence links). Added runtime files: `pages/9_Receivables_and_cash_flow.py`, `src/receivables_metrics.py`, `src/receivables_reporting.py`, `src/receivables_charts.py`, `sql/dashboard/receivables.sql`. Added QA: `tests/test_receivables.py`, `scripts/verify_pq12.py`, `scripts/capture_pq12.py`; this report and task-specific evidence under `docs/evidence/pq12/`.

Meaningful issues and fixes:

- Reporting freshness expired. The existing `--pq06-corrections` build created a new signed generation; prior data, quality history, credentials and disclosures were retained. PQ-10's dependent warehouse was rebuilt for the fresh generation after preserving its previous database and receipt under `data/logs/pq12/before/`.
- The first refresh finished before the new SQL file was added, so its signed SQL-bundle check correctly rejected it. A complete rebuild with the SQL present restored integrity; no signature bypass was added.
- A test fixture initially parameterized DuckDB `ATTACH`, which does not accept a placeholder. A correctly quoted host-controlled path fixed setup. The failed log is not counted as a pass.
- Statutory remittances reuse a payroll-run source ID across different liabilities. Duplicate detection compares full journal signatures rather than incorrectly rejecting legitimate references.
- A filtered client's receipts cannot support a company-net calculation without attributable costs. Explicit company-outflow context and withheld client net prevent a misleading comparison.
- Screenshot inspection found faint captions and inherited white backgrounds behind dark-theme text despite passing numerical browser checks. Page-scoped inherited text and `light-dark()` backgrounds fixed both; the capture script now asserts actual text/background contrast before acceptance.
- Plotly's transparent drag rectangle intercepts direct SVG-path targeting. Real pointer hover is issued through its overlay hit area. Streamlit's canvas overlays its native table export toolbar; QA invokes that component's genuine CSV handler for numerical table verification and uses a normal pointer click for the explicit cash download.

Preservation: [machine-readable proof](../../../docs/evidence/pq12/preservation.json) checked **306 tracked files** and **84 historical private artifacts**. The only changed pre-existing tracked files are `README.md` and `app.py`; prior application/SQL/test/metric/evidence files, original source and database bytes, older reporting databases/reports/manifests and credentials match their baselines. The previous PQ-10 database/receipt bytes match retained backups. All **4,576** original disclosure/history rows remain; authorized browser visits appended **48**, for **4,624** current rows, with signed ledger integrity valid. History was not reset or rewritten.

Beginner explanation: a **receivable** is money a customer still owes; **ageing** groups that unpaid money by how long the due date has passed. **Days to pay** measures how long a fully settled invoice actually took, compared with its agreed terms. A **cash movement** occurs when bank/cash actually changes; booking an expense is different from paying it. **Grain** means one row's meaning: one invoice versus one payment event. Aggregating events first prevents counting one invoice repeatedly. **Reconciliation** proves independent totals agree at exact financial precision before rounding.

Limitations: historical snapshot only; no cancellation-history reconstruction; no client cost allocation; cash scope excludes interest from customer Cash In and does not claim a complete cash-flow statement; unknown classes and reversals need review; no current-AI-feed certification, production SSO or production approval. The unrelated PQ-11 missing Finance-headline-reference limitation is unchanged.

## R. Final Acceptance Verdict, Remaining Actions, Suggested Commit Title and Suggested PR Description

**Final verdict: PASS for PQ-12 Core and collections-priority Level-up within the documented authenticated internal financial scope.** All 51 numbered instructions have concrete evidence; there are no outstanding PQ-12 financial differences or mandatory browser/test blockers. No perfect numerical score or production certification is claimed. Global current-AI quality remains BLOCK and the unrelated PQ-11 missing Finance-reference limitation remains unchanged. The branch remains `main`, with changes unstaged and unpublished. No PQ-13 or later task was begun.

Remaining owner action: review the stated cash scope, source caveats, screenshots and changed files, then perform any staging/commit/publication manually. No further implementation approval is required to review this result. Suggested commit title: `feat(pq12): add governed receivables and scoped cash flow analytics`.

Suggested PR description:

> Adds the authenticated Receivables & Cash Flow page with fixed-cutoff ageing, M21 overdue reconciliation, verified client settlement speeds, collections priorities and monthly customer collections versus identifiable bank outflows. Client and cash-period controls expose their scope; client net is withheld without cost allocation. Includes source-based Decimal reconciliation, adversarial financial tests and real desktop/mobile theme evidence. Preserves prior dashboards, original data, historical failures, authentication and disclosure controls. Global current-AI quality and existing PQ-11 reference limitations remain unchanged.

Reproduction from repository root (PowerShell):

```powershell
.venv\Scripts\python.exe -m src.reporting_remediation --pq06-corrections
.venv\Scripts\python.exe -m src.budget_warehouse
.venv\Scripts\python.exe -X utf8 scripts/verify_pq12.py
.venv\Scripts\python.exe -m pytest tests/test_receivables.py -q --junitxml=data/logs/pq12/focused.xml
.venv\Scripts\python.exe -m pytest -q --junitxml=data/logs/pq12/regression.xml
.venv\Scripts\python.exe -m src.local_dashboard --port 8532 --reuse-credential
# In a second terminal after tests finish:
.venv\Scripts\python.exe -X utf8 scripts/capture_pq12.py
git diff --check
```

For dark-theme capture, run a second local launcher on port 8533 with process-local `STREAMLIT_THEME_BASE=dark`, `STREAMLIT_THEME_BACKGROUND_COLOR=#0E1117`, `STREAMLIT_THEME_SECONDARY_BACKGROUND_COLOR=#262730` and `STREAMLIT_THEME_TEXT_COLOR=#FAFAFA`, then run `scripts/capture_pq12.py --url http://127.0.0.1:8533 --theme dark`. Do not modify the shared config or rotate credentials during verification. Refreshing the reporting generation after changing governed SQL is required by existing integrity controls.
