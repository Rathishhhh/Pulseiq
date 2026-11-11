# PQ-04 targeted M20 audit and correction - 23 October 2026

**Final recommendation: M20 IMPLEMENTED BUT OFFICIAL DATA UNAVAILABLE.**

The official invoice and journal data establish the credit-sales population for
the supported snapshot. The earlier claim that a separate Finance eligibility
approval was indispensable was incorrect. This correction closes that implementation
gap without changing any official metric definition or repairing source data.
The negative invoice balance remains invalid; official reporting remains blocked.

This report supersedes the M20 partial label in the preserved B3, B5 and B6
reports. Those reports, their test evidence and the original manual workbook
describe their captured implementation and remain unchanged. This is the focused
M20 task; PQ-04 was not restarted and PQ-05 was not implemented.

## A. Exact official requirements

Authoritative materials read:

| Source | Exact reference and requirement |
|---|---|
| Official `02_Task_Playbook.html` | PQ-04, Governed Metric Layer: 28 SQL metric views, exact official grains/minimum groups, catalog, five owner calculator checks; all 28 views must exist and return data. No partial-M20 exception is stated. |
| Official `01_Project_Overview.html` | Phase 1, Build the Base, includes tasks 1-5 and the metric layer. Its fourth task is PQ-04. This is the available Phase 1 Task 4 instruction; no different Task 4 document was supplied or found in the working kit. |
| Official workbook | `03_Data/PulseIQ_Dataset.xlsx`, `metric_dictionary!A21:L21`, M20. |
| Official CSV | `03_Data/csv/metric_dictionary.csv:21`, M20; agrees with the workbook except the documented workbook `n/a` / CSV blank minimum-group encoding. |
| Official data dictionary | `data_dictionary.csv:111` payment terms; `211-223` ledger fields; `224-243` invoice fields; `244-252` payments. |
| Official workbook README | Cutoff 30 September 2026; one invoice per row, one payment per receipt, one ledger row per journal line; workbook is self-contained; show aggregates and protect small groups. |
| Other source documentation | `dim_account.csv` chart of accounts; workbook `data_contracts` contains AI/task contracts and no additional finance-population rule. Starter metric SQL has three examples and no M20 rule. |

Official-kit root: `E:\Fobes skill\official working kit`. Extracted references,
source hashes and the allowlisted workbook worksheets actually read are in
`data/logs/pq04/m20_targeted_20261023/official_sources.json`. No answer-key or
Validation Vault contents were read. Workbook sheet names were enumerated only.

| M20 field | Unchanged official requirement |
|---|---|
| Name | Days sales outstanding (DSO) |
| Business definition | Average days to collect: receivables divided by credit sales x days. |
| Formula | Closing receivables / revenue incl GST (last 90 days) x 90 |
| Sources | fact_invoice, fact_ledger |
| Grain / period | Month / 90 days |
| Owner / unit / direction | Finance / days / Lower is better |
| Caveat | Carried-in invoices included |
| Minimum group | n/a; confidentiality and authorization still apply |

For the supported 2026-09-30 month end, the exact interval is
`(2026-07-02, 2026-09-30]`: 3 July through 30 September, 90 calendar days.
Closing balances include older carried-in receivables; the sales denominator
contains only sales issued within that interval. Paid credit sales remain sales.
Month grain does not authorize manufacturing unavailable monthly balance history.

## B. Existing implementation assessment

The entry implementation explicitly returned NULL for official M20 under every
data scenario. It calculated only an invoice-total candidate, never consulted the
invoice journal link to establish credit sales, marked M20 PARTIAL_IMPLEMENTATION,
excluded it from the implemented count, and denied reporting under
`CREDIT_SALES_POLICY_PENDING` even on fully valid synthetic data.

Its existing safeguards were useful and retained: exact Decimal components,
90-day boundary, carried-in numerator, exclusion of DRAFT/CANCELLED/future invoices,
explicit cutoff, missing/negative/inconsistent input handling, no payment join,
zero-denominator handling, protected main database and transactional deployment.

Relevant entry locations were `sql/metrics/M20.sql:1`,
`src/metric_catalog.py:59`, `src/metrics.py:166`,
`src/metric_governance.py:57` and `src/verify_metrics.py:258`.
Entry hashes are preserved in the new audit baseline rather than attributed to
the corrected implementation.

## C. Source-field and business-definition investigation

Read-only examination covered **8,311 records**: 743 invoices, 709 receipts,
6,784 ledger lines, 47 accounts and 28 clients. No client names, employee details,
bank references or actual financial totals are reproduced here.

| Question | Evidence and conclusion |
|---|---|
| Are relevant invoices credit sales? | All 111 eligible window invoices have a matching journal debiting Accounts Receivable for their gross total, crediting their revenue account for subtotal and crediting GST payable for GST. All invoice due dates follow issue dates by their client's documented 30/45/60-day terms; no receipt is on/before issue. The journal, rather than lack of a credit flag, establishes the accounting population. |
| Do statuses establish sales eligibility? | Status alone does not establish a credit sale. PAID invoices remain eligible credit sales. DRAFT/CANCELLED are excluded. The playbook's PQ-12 warning identifies SENT/OVERDUE/PARTIALLY_PAID as open, which concerns outstanding balances rather than restricting sales to unpaid invoices. |
| Does the ledger identify the population? | Account 1100 is Accounts Receivable; 4001-4004 are invoice revenue; 2200 is GST Output Payable. All 111 window service-revenue document IDs exactly match the 111 window invoices, and all have source_type INVOICE. Their gross AR sum equals the GST-inclusive invoice sum. Non-sale interest account 4900 is not credit-sales revenue. |
| Is GST-inclusive value available? | `subtotal`, `gst_amount` and `total_amount` are documented and present. All 743 totals equal subtotal plus GST. Export invoices are zero-rated, not missing GST. No across-the-board 18% gross-up is invented. |
| Are closing balances safe? | 738 issued non-DRAFT/non-CANCELLED invoices are in the snapshot population. One PAID invoice retains balance -100. Recorded invoice balances and ledger AR closing differ by exactly that magnitude. The official value is withheld; ledger values are not substituted to silently repair the invoice. |
| Are carried-in balances supported? | All 51 carried-in invoices are preserved. The ledger opening AR amount exactly equals their gross invoice totals. Their cutoff balances enter closing receivables even though their original journals predate the ledger extract. They are outside the 90-day sales window. |
| Can payments duplicate amounts? | There are 32 invoices with multiple receipt rows. Neither numerator nor denominator joins receipts. The journal is aggregated per invoice before joining, so split journal lines also cannot multiply invoice amounts. |
| Does payment history resolve the negative row? | 742/743 invoice amount_paid fields match receipt sums; the remaining inconsistency is preserved. Neither receipt totals nor inference overwrite invoice facts. |
| Is history available? | Data dictionary rows 240-241 explicitly date invoice ageing to 30 September 2026. The extract has no complete dated balance/status/credit-adjustment history for other month ends. Other dates remain unsupported, with no invented series. |
| Does the dictionary settle the definition? | Taken together, its gross-total field, invoice journal link, journal source-document fields, agreed terms and the chart of accounts resolve the current credit-sales population. No additional credit flag or arbitrary Finance population approval is needed. It does not supply absent historical snapshots or repair source contradictions. |

Full structural findings and reconciliation booleans:
`source_field_findings.json` in the audit evidence directory. The CSV audit uses
Python Decimal independently of the SQL view. Due-date/payment observations are
corroboration; they are not substituted for the AR journal proof.

## D. Classification and whether a complete calculation is possible

**E - MIXED CASE**, comprising:

1. **B - confirmed source-mapping/completeness defect:** the old implementation
   omitted available invoice-to-ledger credit-sale evidence and imposed an
   unnecessary eligibility-approval blocker. A full calculation is possible for
   the documented snapshot with valid inputs (**A** for that supported case).
2. **D - official result unavailable:** current receivables contain a preserved
   invalid negative balance and fail real quality checks. Other historical month
   ends lack authoritative balance snapshots/history.

This is **not C** for current-snapshot credit-sales eligibility. Absence of a
dedicated boolean credit-sale column does not erase explicit AR journal evidence.
Implementation completeness and official-data availability are separate states.

## E. Confirmed defects

The entry defect was the unconditional official NULL / partial catalog status
despite sufficient documented source evidence. Its candidate did not use both
officially named sources to validate credit-sales eligibility.

During the conditional correction, independent governance verification caught a
new DuckDB saved-view parsing incompatibility: serializing a CROSS JOIN before a
LEFT JOIN created an unsupported correlated join on reparse. Moving each
invoice/ledger LEFT JOIN before the context CROSS JOIN fixed the representation.
Canonical integrity checks remain enabled and subsequently passed.

An audit-helper assertion also initially expected a query-refusal code during
release preparation. Preparation correctly returned FULL_QUALITY_BLOCKED. The
helper now separately verifies that preparation code and the query's
FULL_QUALITY_APPROVAL_REQUIRED response. No production protection was changed
for that assertion correction. All intermediate logs are retained.

The first complete regression exposed two authorization-test setup errors:
those tests still constructed M20 at 1 September. The new snapshot guard rejected
that product before the intended authorization assertion. Their fixtures now use
30 September. The UNAUTHORIZED_SCOPE expectations, company-scope check and
unsupported-date rejection remain unchanged. The original test file and exact
two-location correction diff are retained in the audit evidence.

## F. Corrections made

| File | Correction |
|---|---|
| `sql/metrics/M20.sql` | Validate window invoices using per-invoice journal aggregates, document/date identities and exact AR/revenue/GST components; return evaluated official DSO and explicit availability status. Preserve existing private output columns as compatibility aliases. |
| `src/metric_finance.py` | Require documented invoice journal and ledger source-document fields; validate AR/GST account classifications. |
| `src/metric_catalog.py` | Use DOCUMENTED_AR_INVOICE_JOURNAL_GST_INCLUSIVE as derived M20 mapping policy; all 12 official fields remain untouched. |
| `src/metrics.py` | Register/count M20 as IMPLEMENTED, independently of source availability; no partial implementation remains in B3/B4. |
| `src/metric_governance.py` | Remove only the obsolete M20 population-pending rule; require the supported snapshot at product creation; expect correct catalog status. Full quality, trusted identity, financial permission, unrestricted company scope, signed binding and request restrictions remain. |
| `src/verify_metrics.py` | Independent Python/Decimal credit-journal reconciliation, evaluated M20 values/statuses and 21/28 implemented counts. |
| `tests/test_metrics_b3.py` | Explicit synthetic invoice journals and independent expected values; new missing/wrong journal, export/split-line, subcent and genuine-zero cases; preserve unsafe-source, rollback and repeatability expectations. |
| `tests/test_metrics_b4.py` | Expect all 28 implementations; official M20 availability remains UNAVAILABLE. |
| `tests/test_metrics_b5.py` | Keep catalog-tampering rejection meaningful, add authorized synthetic M20 to supported cases, retain financial-scope rejection and test unsupported dates for both receivables metrics. |
| `tests/governance_fixtures.py` | Add a real synthetic AR/revenue/GST invoice journal while preserving established aggregate finance expectations and the previously corrected invoice status. |
| `README.md`, `phase-1/docs/task-documentation/pq04_governed_metrics.md` | Describe corrected current behavior and distinguish historical partial labels/results. |
| `phase-1/docs/task-documentation/pq04_m20_targeted_audit.md` | This new report. |

New ignored evidence is under `data/logs/pq04/m20_targeted_20261023/`:
authority/source inspection scripts and JSON, entry hashes, sequential test
harness/manifest/logs/XML, independent-verification reports, manual recheck and
separate supplement, retained interim logs, and final preservation evidence.
New disposable copies are confined to `data/test_tmp/pq04_m20_targeted_*`.

Closing receivables and gross sales remain DECIMAL until the final unrounded
ratio. A valid zero numerator yields zero days; absent sales, zero denominator,
missing input, invalid source and unsupported date remain distinct. Missing or
contradictory credit-journal proof withholds the whole value instead of silently
selecting an undocumented population. No receipt fan-out, raw-data repair,
answer-key access or change to the other 27 metric definitions occurred.

Successful examples are explicitly synthetic: `700 / 708 * 90` days and
authorized `100 / 118 * 90` days after a genuine full-quality synthetic pass.
Rejected examples include missing/wrong invoice journals, wrong GST/AR amounts,
negative balances, unsupported dates, missing financial permission, restricted
department scope requesting company DSO, raw-identity filters and unapproved
official release. Responses never expose private financial components.

## G. Automated verification evidence

| Completed final run | Result | JUnit seconds | Exit |
|---|---|---|---|
| Final targeted M20/edge cases | 20 passed | 30.763 | 0 |
| Final dedicated finance suite | 70 passed | 107.767 | 0 |
| Final snapshot/authorization selection | 23 passed | 6.563 | 0 |
| Final complete repository regression | 751 passed | 1339.022 | 0 |

All four final runs have zero failures, errors and skips. No application or SQL
changed between them. The 20/70 runs preceded corrections to two product dates
in the unused B5 test file; their exercised code/tests match current files. The
final 23-case and complete runs match all 80 current Python/SQL/test files.
Commands, times, before/after hashes and XML are in `final_test_manifest.json`
and `pytest_*_final.{log,xml}`. The complete final run contains **426 metric and
governance cases**, including **70 finance** and **138 governance** cases, plus
**325 other repository cases**. These are full-suite subsets, not separately
executed additional suites.

Historical/intermediate evidence is distinct:

- Original B6: **735 passed, exit 0** on its earlier implementation; preserved
  unchanged, not claimed as the final result for this correction.
- First targeted correction run: **15 passed, 53 deselected**, exit 0; it
  preceded the saved-view correction and additional cases.
- Interim finance/B4/B5 integration: stopped at **79%** after the independently
  detected saved-view incompatibility; progress showed errors/failure, no final
  XML/count exists. Its exit was 1 after interruption. It is not a completed
  pass, and its log is retained.
- First complete regression: **749 passed, 2 failed**, exit 1. Both failures
  were obsolete M20 authorization-fixture dates, described in section E. It is
  retained as `pytest_full_final.{log,xml}` and is not the accepted final result.
  The final 23-case authorization selection and entire 751-case suite were
  rerun after correction. No expectations were relaxed.
- Initial independent attempts retain their logs and successful calculation
  reports: the first failed at saved-view reparse; the second at the helper's
  wrong expected preparation-refusal code. Only `independent_complete.log` and
  `independent_summary.json` are the completed final independent result.



Final independent verification, `independent_summary.json`:

- Official-copy B3: **35,858** comparisons; all 11 checks pass.
- Official-copy B4: **38,386** comparisons; all 11 checks pass, including all 28
  exact catalog definitions, source/quality-history preservation and identical
  repeated deployment. Official M20 is IMPLEMENTED / UNAVAILABLE / INVALID_SOURCE.
- Controlled all-definition source fixture: **92** comparisons; all checks pass.
- M01 and M22 independent governance oracles: **11 checks each**, six unsafe
  requests rejected each; repeatability and unchanged upstream/quality history pass.
- New M20 independent Decimal/governance check: valid synthetic full-quality
  pass, correct days, no private components, identical repeated response and
  three unsafe requests rejected.
- Official release preparation: FULL_QUALITY_BLOCKED. Official query:
  FULL_QUALITY_APPROVAL_REQUIRED. Official approvals: **0**. Real gate:
  **BLOCK, 1 PASS / 13 FAIL / 0 ERROR / 0 NOT_EVALUATED**.

Finance tests include atomic rollback of views/context/build history, idempotent
deployment, preservation of B1/B2 values, input-contract rejection and invalid
SQL rejection. The full regression includes the existing governance/privacy,
complementary suppression, repeated-query and authorization tests. None was
weakened to permit real-data release or conceal a source anomaly.

## H. Remaining business approvals

**No extra approval of current-snapshot credit-sales eligibility is needed.**
The earlier proposed eligibility question is withdrawn because source evidence
answers it. Future cash-sale, credit-note, adjustment or different account
patterns require explicit mappings when those source contracts are introduced;
unknown patterns are currently rejected.

Finance/data owners must resolve the actual negative-balance/receipt discrepancy
and other real quality failures through the governed source-remediation process.
Authoritative historical snapshot or complete dated adjustment/status information
is needed before extending M20 to other month ends. This task neither performs
that remediation nor invents approval. The unchanged payroll/contributor,
prediction-population and forecast-scope decisions remain separate limitations.

## I. PQ-04 acceptance impact

All **28 official metric definitions and SQL files remain intact**. B4 now
registers **28 IMPLEMENTED, 0 PARTIAL_IMPLEMENTATION**. This closes M20's
implementation gap; it does not complete the official all-28 numeric-data outcome.
M20 still has no valid official result, M27 has no accepted official predictions
and M28 lacks matching actuals. M26 remains supplied-scoring-only with unverified
coverage; task results remain provisional sample observations. No AI result is
invented or promoted to complete organizational coverage.

PQ-04 owner acceptance remains pending: all five human calculator checks are
unfinished, real quality remains BLOCK, and outstanding source/scope limitations
still apply. No certified official reporting, publication, Git submission or
transition to PQ-05 is authorized by these engineering results.

## J. Manual evidence assessment

All five original retained source queries and separate SQL results were rerun
read-only. Independent formulas still match:

| Original case | Automated formula/result recheck |
|---|---|
| M01 | Five distinct effective, active synthetic employees at month end: 5 |
| M04 | 1 exit / 20 starting headcount x 100: 5% |
| M13 | (12 present + 0.5 x 1 half-unpaid) / 25 scheduled: 0.5 ratio |
| M16 | Negated synthetic ledger signed amount -1000: 1000 |
| M22 | Five Done / eight non-Cancelled synthetic tasks x 100: 62.5% |

The original workbook and Markdown worksheet are byte-for-byte unchanged.
All owner results, explanations, reviewer fields and dates remain blank; all
five statuses remain **PENDING HUMAN MANUAL VERIFICATION**. Automated formula
checks and prewritten SQL comparison results do not count as human verification.
The two-person synthetic M13 case remains calculation-only and unsuitable for
reporting because of its small group and retained source-history warning.

A separate **privileged calculation-audit supplement** was feasible for M04,
M13 and M22 using accepted official warehouse aggregates. It contains only
nonmonetary counts/day sums for sufficiently large native groups, with no
personal records, employee/task identities, demographics or financial totals.
M04 has starting headcount at least 10; M13 has at least five distinct positive
denominator contributors, no duplicate employee-months and no source warnings;
M22 has at least five distinct non-Cancelled tasks. M04's contributor policy is
still pending and M22 is still a sample feed; these are calculation inputs,
not certified reporting products or new source-quality approvals.

Files: `official_source_manual_supplement.xlsx` and `official_manual_inputs.json`
in the ignored audit evidence directory. Source queries/parameters, inputs,
formula and separate SQL comparisons are provided. Supplemental owner fields
also remain blank. Official M01 personal source rows and M16 financial amounts
were not exported; their original synthetic cases remain the safe worksheets.
Human checks completed: **0/5 original, 0/3 optional supplemental**.

## K. Preservation and Git status

Entry baseline: **468 files**. Exactly the 12 authorized existing
files listed in section F changed. All other **456 entry files**
remain byte-for-byte unchanged, including all **30 repository source files**,
**295 prior runtime-evidence files**, **44 official external files**,
all 27 other metric SQL files, the original manual workbook, B3/B5/B6 reports,
B6 audit CSV/summary and the main database.

Main database SHA-256:
`3cf3b230633354433f62909a03d3b25522dce892d514d51720f09eb4f908514f`.

Original synthetic workbook SHA-256:
`dd504bea167c7b60383851e558a79efaae439e747df542e8243a737bc79d2555`.

Sources, prior evidence, original upstream/quality history and the existing
B1-B6 changes were preserved. Repeated disposable deployments preserve upstream
and quality history; any new quality evidence belongs only to newly created
disposable copies. **No official release approval exists.**

Final preservation details are in `preservation.json`.

Git branch: `task-4-governed-metrics`.
HEAD: `b04d23221a935e04dc6375f88cbb5055f53823ba`. Index: **empty**.

`git diff --check` passed, and all changed/new authored text passed a separate
trailing-whitespace check (including untracked implementation/test files).

Current `git status --short`:

```text
 M README.md
 M src/dq_privacy.py
?? docs/evidence/pq04_b6_manual_checks.xlsx
?? docs/evidence/pq04_b6_summary.json
?? docs/pq04_b3_implementation_report.md
?? docs/pq04_b5_implementation_report.md
?? docs/pq04_b6_engineering_report.md
?? docs/pq04_governed_metrics.md
?? docs/pq04_m20_targeted_audit.md
?? docs/pq04_manual_verification.md
?? docs/pq04_metric_audit.csv
?? sql/metrics/
?? src/metric_catalog.py
?? src/metric_finance.py
?? src/metric_governance.py
?? src/metric_inputs.py
?? src/metric_productivity.py
?? src/metrics.py
?? src/verify_metric_governance.py
?? src/verify_metric_productivity.py
?? src/verify_metrics.py
?? tests/governance_fixtures.py
?? tests/test_metrics.py
?? tests/test_metrics_b2.py
?? tests/test_metrics_b3.py
?? tests/test_metrics_b4.py
?? tests/test_metrics_b5.py
```


No commit, push, pull request, merge, branch switch, stash/reset, evidence deletion
or cleanup was performed. No source dataset or validation answer key was edited.
No official quality approval was fabricated. The inherited source whitespace
exception remains preserved rather than edited.

## L. Final recommendation

**M20 IMPLEMENTED BUT OFFICIAL DATA UNAVAILABLE.**

The documented credit-sales population is calculable and implemented. Release
continues to require valid source data, a genuine full-quality pass and authorized
financial scope. Current official inputs do not meet those conditions.
This closes the targeted M20 task only; all human verification remains pending.
Stop here. No PQ-05 or other new stage was begun.
