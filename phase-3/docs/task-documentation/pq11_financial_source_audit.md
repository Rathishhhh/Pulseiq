# PQ-11 — Final independent financial source audit

## Verdict

**The INR 18,450 difference is explained and verified. No application or financial-calculation correction is necessary.** The review correctly reproduced the original workbook. PQ-11 correctly uses the existing source-corroborated reporting correction, rather than the uncorrected workbook ledger.

This audit reads the original Excel account, ledger, payroll, expense and vendor sheets directly with Decimal arithmetic. It does not use an answer key, call the correction implementation, modify original sources or rewrite historical generations. A new read-only audit script and this explanation provide additional evidence; runtime financial logic is unchanged.

## Exact source of the difference

Both affected journal lines belong to **JE-002094**, dated **30 June 2026**, source type **PAYROLL_RUN**, source ID **PR-2026-06**.

| Line ID | Account | Field | Original workbook / dw | Validated reporting | Change |
| --- | --- | --- | ---: | ---: | ---: |
| JL-005614 | 5001 — Salaries & Wages; D01 | Debit | INR 19,891,524.18 | INR 19,873,074.18 | INR -18,450.00 |
| JL-005643 | 2100 — Salaries Payable | Credit | INR 47,061,928.45 | INR 47,043,478.45 | INR -18,450.00 |

Their derived debit-positive signed amounts change from **19,891,524.18 → 19,873,074.18** and **-47,061,928.45 → -47,043,478.45**, respectively. Thus exactly **two records and four financial fields** differ between the preserved original warehouse and reporting: debit/credit and the corresponding derived signed amount. All 6,784 ledger line IDs remain present; no ledger row was rejected, inserted or deduplicated.

Only 5001 belongs to the P&L. Reducing its debit lowers expenses by INR 18,450 and raises profit by the same amount. Account 2100 is a balance-sheet liability; its matching credit correction preserves the journal balance and is not another profit adjustment.

## Independent payroll corroboration

The original workbook has **421 unique employee/run records** for PR-2026-06, including **159 D01 records**. None of June's payroll records was excluded. Direct workbook summation produces:

| Independent workbook calculation | Amount |
| --- | ---: |
| D01 earned_fixed_pay, 159 records | INR 19,873,074.18 |
| Run-wide net_pay, 421 records | INR 47,043,478.45 |
| Run-wide employer_cost, 421 records | INR 54,664,233.35 |
| Original ledger payroll expense, accounts 5001–5005 | INR 54,682,683.35 |
| Validated ledger payroll expense, accounts 5001–5005 | INR 54,664,233.35 |

All **37 posted account/cost-centre component groups** were checked against the workbook payroll. Only the 5001/D01 fixed-pay debit and 2100/run-wide net-pay credit differ in the original ledger, each by positive INR 18,450. All 37 match after the existing correction. Gross, net and employer-cost payroll identities were also independently checked for all 421 records using the established INR 0.01 tolerance.

## Rule and transformation provenance

**DQ-C01** requires monthly payroll employer cost to equal ledger payroll expenses (5001–5005), tolerance **INR 0.01**. **DQ-C02** requires each journal's debit-credit difference to be within **INR 0.005**.

The quality checks detect discrepancies; PQ-03 SQL does not itself rewrite ledger values. The existing opt-in reporting workflow applies `correct_postings()` in `src/reporting_corrections.py`, version **pq06-corrections-v2**, and records rule **PAYROLL_RUN_COMPONENT_CORROBORATION** in `remediation.events`.

Its conditions require one linked payroll journal/run, unique employee/run records, matching period, valid payroll arithmetic, an initially balanced journal, all mapped component totals explained, and exactly two equal-delta mismatches: one single-line 5001 debit and one single-line 2100 credit. Expected amounts come independently from payroll fields; no residual balancing entry or reference-profit target determines them. Uncorroborated variances remain unrepaired. A post-correction balance check is mandatory.

For JE-002094, original debits and credits are each **INR 54,682,683.35**. Validated debits and credits are each **INR 54,664,233.35**. The difference is **INR 0.00** both before and after. Balance alone therefore would not detect the paired source error; payroll corroboration does.

The preserved **30 October 2026** generation `bfb1a13c4d31441d8947fe238f3eab54`, identified through the saved pre-PQ-11 budget receipt, contains the identical two correction events. Every audited financial field of its 6,784 reporting ledger records equals the current generation, and all 18 monthly financial results agree. This establishes that the correction predates PQ-11.

Original quality history remains intact: **C01 FAIL / C02 PASS** on original inputs; reporting quality is **C01 PASS / C02 PASS**. No source value or historical failure was overwritten, and no Finance-owner certification is implied.

## Financial comparison

Amounts are INR. The reporting basis is service revenue plus interest less all detail-account expenses.

| Scope / metric | Original workbook and dw | Validated reporting and PQ-11 | Validated − original |
| --- | ---: | ---: | ---: |
| June service revenue | 81,787,200.00 | 81,787,200.00 | 0.00 |
| June other income | 400,322.00 | 400,322.00 | 0.00 |
| June expenses | 65,247,451.35 | **65,229,001.35** | -18,450.00 |
| June net profit | 16,940,070.65 | **16,958,520.65** | +18,450.00 |
| All-period service revenue | 1,259,204,600.00 | 1,259,204,600.00 | 0.00 |
| All-period other income | 1,725,452.00 | 1,725,452.00 | 0.00 |
| All-period expenses | 1,036,264,914.42 | **1,036,246,464.42** | -18,450.00 |
| All-period net profit | 224,665,137.58 | **224,683,587.58** | +18,450.00 |

The all-period scope is **April 2025–September 2026**, 18 months. June M18 changes from **20.7123738800%** on original inputs to **20.7349324222%** on validated reporting. All-period profit/service revenue is **17.8432946941%** on the validated basis.

The audit independently verifies both original `metrics.M16–M18` and current `reporting_metrics.M16–M18` against their corresponding source populations. M16 is unchanged. The M17/M18 differences arise from the same corrected salary expense, with no alternate PQ-11 formula.

## Alternative causes ruled out

| Candidate cause | Audit conclusion |
| --- | --- |
| Account classification / group double-counting | Not the cause: all 47 account classifications and heading flags agree across workbook, dw and reporting. |
| Rejected or duplicate ledger records | Not the cause: all 6,784 unique line IDs remain, with zero ledger exclusions. |
| Payroll duplicate handling | Not the June cause: all 421 workbook June employee/run records are unique and retained. |
| Source-corroborated reporting transformation | **Confirmed:** two recorded payroll posting corrections under the existing rule. |
| PQ-11 calculation defect | Not found: both governed metric namespaces reconcile to their intended source basis. |

## Period, journal and vendor controls

- **17 other months:** revenue, interest, expenses, profit and percentage unchanged between original and validated bases.
- **18 months:** validated payroll employer cost equals ledger accounts 5001–5005 exactly.
- **2,524 journals:** balanced on both original and validated ledgers.
- **501 vendor bills:** each matches one ledger EXPENSE category line, on the same date and for the same pre-GST amount; **zero exceptions**.
- Vendor-bill total remains **INR 168,245,930.00**; all 30 vendor mappings remain valid. The June correction has no vendor-bill source ID or category and does not alter vendor spending.
- **195 protected input/runtime files:** hashes unchanged during the independent audit. This includes original sources, current/prior generation artifacts, original database, application/SQL/test files and private access/history artifacts. Current signed-generation integrity also verifies.

## Tests and reproducibility

The targeted run includes all **42 PQ-11 tests** and three existing correction controls: full-run component reconciliation, refusing an uncorroborated variance, and retaining original quality history while reporting C01 passes.

**Result: 45 passed, 0 failed, 0 errors, 0 skipped; exit 0.** Completed JUnit evidence is linked below. The prior 1,214-test regression remains historical evidence from PQ-11 acceptance; it was not rerun for this read-only audit. Browser checks were not rerun because runtime code, reporting data and presentation are unchanged.

```powershell
.venv\Scripts\python.exe -X utf8 scripts/audit_pq11_financial_source.py
.venv\Scripts\python.exe -m pytest tests/test_profit_loss.py tests/test_pq06_corrections.py::test_paired_posting_matches_independent_payroll_accounts_all_months tests/test_pq06_corrections.py::test_noncorroborated_variance_is_not_repaired tests/test_pq06_corrections.py::test_reporting_c01_passes_without_changing_original_quality -q --junitxml=data/logs/pq11_financial_audit/targeted.xml
```

Evidence: [machine-readable audit](../../../docs/evidence/pq11/financial_source_audit.json), [95-row monthly/source comparison](../../../docs/evidence/pq11/financial_source_comparison.csv), [45-test JUnit](../../../docs/evidence/pq11/financial_source_audit_tests.xml).

## Human Git review readiness

**Ready. Preserve the validated implementation and its totals.** This audit adds only verification code, explanation and evidence. No original data, runtime financial logic, validation rule, previous-task implementation or existing acceptance evidence was changed. No Git mutations or locked-material access occurred.

The separate missing-README-headline acceptance limitation and unrelated current-AI-feed quality BLOCK remain unchanged; explaining this source-versus-cleaned difference does not manufacture either approval.
