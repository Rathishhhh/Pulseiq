# PQ-01–PQ-05 company-data remediation

Remediation was implemented on **23 October 2026** and subsequently audited on
**24 October 2026**, on the `task-5-workforce-dashboard` development branch.
Original source files, the main historical database, earlier audit evidence,
all 28 official metric definitions and the five completed synthetic owner checks
were preserved. Corrections were applied only to a separate `reporting` layer
in private generated databases. Git publication was not performed as part of
the recorded development and verification runs.

## Results and remaining issues

| Planted issue | Original affected | Corrected | Quarantined/excluded | Source cases still needing owner evidence | Treatment | Effect on downstream metrics |
| --- | ---: | ---: | ---: | ---: | --- | --- |
| Attendance after exit | 4 | 0 | 4 | 4 | Remove only months after the recorded exit month; keep legitimate exit-month records. | Post-exit attendance cannot enter M13/M14. |
| Duplicate payroll copies | 2 | 0 | 2 | 0 | Keep the first physical source row only when every business payload field agrees. Conflicting copies cannot use this selection rule. | Validated payroll M07-M10/M15 has no duplicate copies. |
| Missing payroll employees | 2 | 0 | 2 | 2 | Keep full unmatched financial records separately; never create employee identities or assign guessed departments. | Employee-attributed payroll excludes the two unknown identities; full financial exceptions remain separate. |
| Payroll/ledger mismatch | 2 referenced lines in one posting | 0 | 0 | 2 | June salary ledger remains INR 18,450 above validated payroll. Do not invent postings or line amounts; affected M17–M19 monthly values are unavailable. | June M17/M18/M19 remain unavailable; workforce unaffected. |
| Invoice overpayment/balance | 1 | 1 | 0 | 0 | Positive payment transactions total the invoice amount and match its last payment date; repair paid amount and balance only. | M20 is available on the repaired snapshot; original-snapshot M20 remains unavailable. |
| Completion before task start | 12 | 0 | 12 | 12 | Preserve original dates and upstream quarantine; no authoritative replacement completion dates exist. | Invalid tasks cannot enter M22-M25. |
| Done task without completion date | 8 | 0 | 8 | 8 | Preserve upstream quarantine; do not infer dates from due/created dates. | Undated completed tasks cannot enter M22-M25. |
| Reversed leave endpoints | 2 | 2 | 0 | 0 | Both source endpoint pairs agree with calendar keys and the two-day duration; correct the unique chronological orientation. | Leave chronology is valid for leave/LOP checks; source values retained. |
| Stale planted predictions | 5 | 0 | 5 | 5 | All 430 risk records remain quarantined under the official uniform-batch-date contract. Also exclude 405 expired anomaly scores from current reporting. No timestamps are refreshed. | M26/M27 have no current accepted observations; no invented AI results. |
| Expense arithmetic | 1 | 1 | 0 | 0 | Recompute the derived total from unchanged amount-before-GST and GST components. No tax-rate approval is inferred. | Expense totals reconcile; no financial amount is silently balanced elsewhere. |
| Overlapping employee version | 1 version, with 2 versions in the pair | 1 | 0 | 0 | Apply catalog C12 guidance: close the earlier interval the day before the next supplied effective start. Nested/ambiguous histories fail closed. | M01-M06 and mix use nonoverlapping effective employee history. |

“Still needing owner evidence” describes unresolved source corrections and can
overlap quarantine. Those records are not silently accepted into affected
reporting calculations. Every original identifier/value remains in raw/dw;
`remediation.events` records old/new fields, rule and proof. Exceptions retain
complete payloads and source record numbers. No validation-reference ID drives
any production transformation.

## Pipeline and metrics

- PQ-01 ingests **62,770 rows from 29 feeds**: **62,320 accepted + 450 quarantined**.
  All per-table reconciliation differences are zero. The four official contracts
  retain their rules. Opt-in dictionary scalar validation covers additional
  supplied fields, including the three task columns outside its contract.
  `NO_CONTRACT` and `UNEXPECTED_COLUMNS` remain legitimate: dictionary typing is
  not an invented nullable/business contract, and all original values survive.
- PQ-02 remains the accepted star-schema parent. The separate reporting layer
  reconciles retained rows plus exclusions to every warehouse table and validates
  all primary-key and relationship rules. Source assignment-date uncertainty and
  employee-history attribution are not repaired using task lifecycle guesses.
  The warehouse contains **61,577 rows**, including **90 derived calendar dates**
  for the supplied forecast horizon. These are calendar arithmetic, not invented
  employee or financial facts. Reporting retains **61,164 + 413 exclusions =
  61,577**. Together with 450 upstream quarantines, 833 accepted reference/catalog
  rows and removal of the 90 derived dates from the source reconciliation,
  **61,164 − 90 + 413 + 450 + 833 = 62,770** incoming rows are accounted for.
- PQ-03 runs the **unchanged 14 source checks** on each new generation. Freshly
  reloading the original data yields **2 PASS / 12 FAIL**: C13 legitimately passes
  because ETL really ran. The original persisted **1 PASS / 13 FAIL** history and
  main database are unchanged. No result was rewritten to manufacture freshness.
- The separate remediated evaluation is **12 PASS / 1 FAIL / 1 NOT_EVALUATED**.
  C01 still fails; C14 now evaluates suppression enforcement and retains small
  candidates separately from disclosure violations (24 October correction). C11
  is NOT_EVALUATED with no current accepted AI inputs. C04 now correctly
  evaluates all accepted employee facts: a present but empty AI table does not
  make its unchanged NOT EXISTS orphan SQL unevaluable. Independent
  reporting FK checks nevertheless find zero unexplained orphans. C06 now passes
  after duplicate/post-exit exclusions, without changing any deduction values.
- PQ-04 has **28 remediated governed views**, a complete catalog and unchanged
  official formulas. Source names bind to the remediated namespace; explicit
  availability wrappers withhold unresolved financial inputs. Existing B5 full
  gate and fixed-product authorization are unchanged. All 28 remediated results
  match independent Python/Decimal calculations across **38,342 comparisons**.
  M20 can calculate from the payment-supported repair; original-snapshot M20
  remains unavailable. Empty current AI results and missing forecast actuals
  remain unavailable rather than zero.

The verification-only known-issues comparison detects **11/11 issues**. Ten have
exact identity matches; C01 is verified at its required month/posting grain with
the referenced lines present. It does not establish authoritative replacement
line amounts. The previous official reconciliation is unchanged. Five separate
worked company-data calculations (M01–M04 and M20) match; they are engineering
checks, not fabricated human approvals. The completed synthetic workbook is
untouched.

## Gate decision, authorization and privacy

The supplied GrowMar Task Playbook (`02_Task_Playbook.html`)
lists **“Fail the pipeline when a critical check fails” under “Level-up (optional)”**
for PQ-03. PQ-04 requires official metric views, grain and minimum groups. Thus
the earlier universal 14-PASS release requirement is an implementation policy,
not a mandatory core instruction. The current corrective task explicitly permits
verified, authorized workforce aggregates under their actual reporting status.

A separate versioned policy permits **local owner review, NOT production
certification**. It does not weaken or replace the original B5 boundary. Signed
receipts bind immutable database contents, reports, code, SQL, definitions and
contracts. The host issues a private local-owner token; the browser must
authenticate and receives only opaque caller handles. No organizational role,
Finance approval, production SSO or certification is fabricated.

Every positive released workforce count requires at least **five distinct
people**, the M01-M03 dictionary threshold. The persistent ledger retains every
previous release across sessions and builds. Small contributor intersections
are now tested for actual count inference rather than automatically forbidden:
exact nonnegative integer witnesses must show that each small observed profile
could be empty or contain at least five people while preserving every released
total. Complements or filter differences revealing a small count fail this test.
Solver errors, timeouts or inexact solutions withhold the candidate. This
conservative policy protects count disclosure; it does not claim identity
anonymity or protection from arbitrary external knowledge.

Unsafe categories are combined without their component labels. Arbitrary SQL,
identities and database paths remain unavailable to browser inputs. Host-signed
history receipts detect deletion/tampering, and concurrent release decisions are
serialized. No disclosure history was reset to improve chart availability.

## Actual dashboard

The default dataset is **Cleaned Company Data**, labelled **Internal Review**.
The loopback-only launcher provides local access without a manual token;
externally bound/proxy-marked requests still require authentication. For **Jan–Sep 2026**, as of **30 Sep 2026**, it releases:

| CEO question | Permitted result |
| --- | --- |
| Current headcount | **441** employees. |
| Growth, hires and exits | Opening **398**, closing **441**: **+43 (+10.8%)**; **80 hires, 37 exits**. |
| Largest department | Engineering **167**. Other counts: Customer Support 59, Data & AI 52, Sales 46, Operations & IT 29, Product & Design 26, HR 20, Finance & Accounts 17, Marketing 13, Other departments 12. Together they total 441. |
| Location tier | Tier 1 **404**, Tier 2 **26**, Tier 3 **11**; total 441. |
| Work mode | Company-wide Hybrid **199**, Onsite **145**, Remote **97**; total 441. |

Monthly company headcount is **405, 409, 408, 407, 409, 417, 421, 427, 441**
for Jan-Sep 2026, plus opening December 2025 **398**. The full nine-month trend
is displayed without filling gaps or publishing unsafe monthly event counts.
The hires/exits comparison uses independently authorized period totals. Optional
level detail is available with safe Other aggregation. Each of the five CEO
questions is a visible heading, with a calculated finding and numerical insight
below each chart. Technical quality banners have moved off the executive page.
Department/date filters still enforce privacy after every change.

The Arial/navy, blue/orange, white-card and grey-background design is preserved,
with two meaningful chart colours and responsive mobile stacking. Synthetic mode
is explicitly separate. Business values originate only in the authorized governed
metric interface; the frontend never reads CSV/Excel or warehouse facts/dimensions.

## Run and reproduce

```powershell
.\.venv\Scripts\python.exe -m src.reporting_remediation
.\.venv\Scripts\python.exe -m src.local_dashboard
```

Open <http://127.0.0.1:8501>. Automatic owner access requires the dedicated
launcher, an actual 127.0.0.1 bind, loopback Host/Origin and no forwarding headers.
The launcher rotates the private credential; previous cached sessions are revoked.
Never expose or reverse-proxy this launcher. External deployments require
separate authentication. Generated databases, keys, tokens and disclosure
history are stored under the Git-ignored `data/remediation/` directory. Rebuilding creates a new generation and retains history.
Receipts expire after 24 hours and fail closed on changed code/data/evidence.

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe scripts/capture_company_dashboard.py
```

The original 23 October remediation captures (desktop, filtered, mobile,
date-privacy, and browser checks) document the earlier implementation. They
have been **archived locally in Fobes 2**, outside the GitHub submission, and
must not be presented as screenshots of the final dashboard. At that stage,
browser checks covered authentication, invalid tokens, filters, protected
values and mobile layout.

For the current submission, use the [24 October final dashboard screenshot](../phase-1/docs/evidence/screenshots/pq05_phase1_acceptance_20261024/workforce_desktop.png)
and [current browser checks](../phase-1/docs/evidence/screenshots/pq05_phase1_acceptance_20261024/browser_checks.json).
These are later evidence, not replacements for the earlier run's audit records.

## Previous remediation verification and files (historical)

The previous remediation repository regression completed with **817 passed / 0 failed / 0 skipped /
0 errors**, exit **0**, in **1,521.09 seconds**. This includes all 27 new remediation
regressions and the existing 790 tests. The historical `regression.log`,
`regression.xml` and `regression.exit` are retained locally under
`data/logs/remediation/20261023T113949Z/` and are **not published as repository
links** because local execution logs are ignored by Git.
These completed results describe the previous remediation run, not the final
PQ-05 completion changes. Earlier 790/39 PQ-05 results are also historical.
The two development runs completed with 59 passed / 1 failed and 63 passed /
3 failed respectively. A test SQL quoting error and an integrity-denial exception
classification defect were corrected before the final full run; expected results
and protections were retained. No interrupted run is counted as a success.

Coverage includes each remediation, independent calculations, reconciliation,
primary keys/relationships, unavailable dependencies, owner authentication,
small groups, complements, intersections, repeated queries, concurrent sessions,
transaction rollback, rebuild-resistant disclosure history, tampered/stale
artifacts, read-only repeatability and the actual-company Streamlit workflow.

Two fresh builds with the identical final code bundle produce matching business
fields in all **23** reporting tables and identical outputs from all **28** metric
views. Run identifiers/timestamps differ as genuine provenance. All 11 planted
issues remain detected against original data; five worked calculations match.
Browser checks cover actual-company authentication, denied tokens, a 167-person
Engineering selection, protected date-filter results, no browser errors and no
horizontal overflow on desktop or a 390px phone.

Final preservation compares **528** baseline files: **518 unchanged** and exactly
the **10 intended edits** listed below. Original CSV/Excel, the main database,
prior logs, all 28 metric SQL definitions, all 14 DQ SQL checks, the completed
synthetic workbook, four excluded historical reports/JSON and previous screenshots
are unchanged. All **105 final executable/design/dependency file hashes** still
match the verification snapshot. Signed generation receipt, Python syntax,
tracked/untracked text whitespace and `pip check` pass. The historical
verification records `preservation_final.json`, `repeatability.json`,
`planted_verification.json` and `manual_company_checks.json` are retained
locally under `data/logs/remediation/20261023T113949Z/`. The corresponding
`company_browser_checks.json` and older screenshots are preserved in the
separate Fobes 2 archive. These private and historical artifacts are not
published as clickable repository links.

Files modified during the original 23 October remediation run (historical inventory):

| File | Purpose |
| --- | --- |
| `.gitignore` | Ignore generated databases, keys, tokens and disclosure history. |
| `README.md` | Document current real-company mode, restrictions and launch steps. |
| `src/etl.py` | Opt-in official dictionary scalar-validation coverage. |
| `src/workforce_runtime.py` | Trusted host configuration and company service resource. |
| `src/workforce_charts.py` | Preserve suppressed values as gaps when setting axes. |
| `pages/1_Workforce.py` | Default to authenticated official-company mode. |
| `pages/2_Data_and_definitions.py` | Accurate remediation, privacy and certification descriptions. |
| `assets/workforce.css` | Apply existing card design to protected chart panels. |
| `tests/test_workforce_app.py` | Explicit synthetic selection in existing synthetic tests. |
| `scripts/capture_pq05.py` | Explicit synthetic selection for the original capture workflow. |

Files originally created during the 23 October remediation run
(the historical screenshot set was subsequently archived outside the repository):

- `src/dictionary_validation.py`, `src/reporting_remediation.py`,
  `src/reporting_quality.py`, `src/reporting_integrity.py`,
  `src/company_reporting.py`, `src/verify_reporting.py`, `src/company_dashboard.py`.
- `tests/test_reporting_remediation.py`.
- `scripts/verify_company_remediation.py`, `scripts/capture_company_dashboard.py`.
- `docs/company_data_remediation.md` (this single implementation report).
- Historical screenshot set: `docs/screenshots/remediation_20261023/`
  (`company_desktop.png`, `company_filtered.png`, `company_mobile.png`,
  `company_date_privacy.png` and `company_browser_checks.json`). **Archived**
  outside GitHub; this path is recorded for provenance only.

Ignored runtime files were also created under `data/remediation/` and the current
verification folder `data/logs/remediation/20261023T113949Z/`. Each generation
retains its database, source/ETL/warehouse/quality evidence, correction report and
signed manifest; the shared private credential and disclosure history persist
across builds. No previous evidence was overwritten.

**Historical Git checkpoint (23 October 2026):** The branch was
`task-5-workforce-dashboard`, at HEAD
`3113004d14b2854cc5867e538909d2c026ffefa6`, with no staged changes.
At that point `.gitignore`, `README.md`, `requirements.txt` and `src/etl.py`
were modified, and earlier PQ-05 development files remained untracked.
`requirements.txt` had already been modified before that remediation run.
The exact contemporaneous status was captured in local evidence at
`data/logs/remediation/20261023T113949Z/git_status_final.txt`.
No Git commit, push, PR, merge or branch switch was performed **during that run**;
this paragraph is a historical record, not a claim about repository status
after subsequent submission steps.

Remaining source actions: Finance must resolve the June posting, HR/Engineering
must supply unresolved identities/task dates, and ML must provide contract-valid
fresh feeds. Production identity/authorization and certification are still
outstanding. No scheduled source refresh is claimed. The original dataset is
deliberately unchanged and continues to exhibit the planted issues.

## Final PQ-05 completion verification

The completion review reevaluated all four formerly non-passing checks: C01 is
an unresolved source financial discrepancy; C04 was an empty-table dependency
classification defect and now runs/passes; C11 lacks accepted current AI inputs;
C14 is correctly enforced candidate suppression, not an exposed small group.
No official SQL rule, dictionary minimum or historical quality result changed.
See [PQ-05 verification](../phase-1/docs/task-documentation/pq05_workforce_dashboard.md#verification) for the final
executed test counts, screenshots, file inventory and remaining acceptance limits.
Current evidence is separate at `data/logs/pq05/final_20261023/`.

The completed final PQ-05 regression is **831 passed / 0 failed / 0 skipped /
0 errors**, exit **0**. The targeted suite passed **80** and the final presentation
recheck passed **2**; these overlap the full suite and are not additional unique
cases. Company and synthetic browser workflows pass, including all five question
headings, six charts, department/date filters, local/proxy access controls and
390px mobile layout. All 28 metrics match 38,342 independent comparisons; the
retained disclosure history passes an independent signature/count-inference audit.

Current preservation confirms **642 of 663 baseline files unchanged**, with
exactly 17 intended project edits and four private runtime-state updates.
Original datasets, the main database, old generations, prior logs, historical
reports/JSON, synthetic workbook, all 28 metric SQL and all 14 DQ SQL are unchanged.
No new source corrections were needed beyond the five previously repaired
records (eight fields). All **450 upstream quarantines + 413 downstream
exclusions** remain accounted for and excluded from affected calculations.
See the linked PQ-05 report for the exact current file inventory and Git status.

## Final quality correction, 24 October 2026

The preceding 23 October results remain historical evidence. Current remediated
quality is **12 PASS / 1 FAIL / 1 NOT_EVALUATED**, with the overall gate **BLOCK**.
C14's evaluator previously counted successfully suppressed input candidates as
disclosure violations. The official catalog applies to aggregates shown to
managers. The corrected reporting evaluator exercises the existing disclosure
guard using dictionary thresholds: all **806** positive small cohorts across
M01–M03 and workforce mix are withheld. The original **81** M01 candidates remain
in `remediation.privacy_candidates` and the check's candidate evidence; individual
guard decisions remain in `remediation.privacy_suppression_audit`. Actual unsafe
returns remain FAIL. Original PQ-03 SQL, source results, privacy thresholds,
complementary suppression, persistent history and authorization are unchanged.
This PASS covers the authenticated PQ-05 workforce interface, not arbitrary
queries against privileged metric views or production certification.

C01 remains FAIL: June payroll employer cost is **INR 54,664,233.35**, against
salary-related ledger expense **INR 54,682,683.35**. The payroll arithmetic is
internally consistent; the balanced payroll journal contains the discrepancy,
including the corresponding salaries-payable amount. Neither that balance nor
agreement among payroll components independently establishes source precedence
or an authorized financial correction. No disbursement/correcting-posting record
resolves the conflict. All ledger fields and unavailable June M17–M19 values
are preserved. No balancing entries or inferred financial adjustments were made.

C11 remains NOT_EVALUATED. Supplied CSV/Excel and raw, clean, quarantined,
warehouse and reporting data contain no eligible fresh records: all **430** risk
rows have dates no later than 30 September and violate the single-batch-date
contract; all **405** anomaly rows were scored at 1 October 02:00 UTC and have
expired. No predictions or timestamps were manufactured.
The separate forecast feed contains future forecast periods, not fresh attrition
or anomaly records; its horizon dates cannot satisfy either C11 freshness rule.

Current execution evidence is in `data/logs/final_quality_20261024/`.
The independent audit matches all **28** metric definitions across **38,342**
comparisons, preserves the business contents of all **23** reporting tables and
all metric outputs, verifies the signed disclosure history and its count-inference
constraints, and confirms all five CEO answers. All **11** planted issues remain
detectable in original data; five worked calculations match. Earlier generations,
original files and audit reports remain separate. Further financial/AI correction
requires authoritative source information; forcing PASS would invent data or
violate the contracts.

The focused regression run passed **240 tests**, with **0 failures / 0 errors /
0 skipped**, exit **0**, in **827.25 seconds**. It covers remediation, dashboard
calculations/AppTest, original DQ rules/execution, unsafe-disclosure detection,
threshold tampering, missing inputs, complementary suppression and authorization.
JUnit and execution logs are in the current evidence folder. This was a targeted
regression run; the historical 831-test repository result was not rerun.


## Phase 1 acceptance audit — 24 October 2026 (latest verification)

The subsequent Phase 1 audit implemented or verified the optional incremental
month-loading workflow, an April-start fiscal-quarter date view, and a dedicated
independent calculation test for **each of the 28 official metrics**. It also
corrected an implementation issue in M26: accepted historical scored events had
been unnecessarily removed from the historical anomaly metric when their
current-feed freshness expired. M26 now yields **36 historical/provisional
source-month results** without changing any original timestamps, official
metric SQL or the current-feed freshness rules.

All **28 official SQL views execute**. **26** currently produce at least one
numeric company-data result. **M27** remains unavailable because there is no
contract-valid, fresh accepted attrition-risk prediction batch; **M28** remains
unavailable because its 60 eligible future department-headcount forecasts have
no matching observed actuals in the supplied snapshot. These conditions are
not masked with fabricated zero values or synthetic company results.
Other partial-period, provisional and financial limitations are detailed in
[PQ-04 Metric Data Availability Issues](../phase-1/docs/task-documentation/PQ04_Metric_Data_Availability_Issues.md).
The unresolved **INR 18,450** June payroll/ledger difference still prevents
certification of affected Finance outputs.

The completed Phase 1 regression reported **892 passed, zero failures, zero
errors, zero skips**, exit **0**, on 24 October 2026. All **38,378** independent
metric-result comparisons matched; the original **11 planted issue categories**
remain detectable. The remediated quality gate is still **BLOCK:
12 PASS / 1 FAIL / 1 NOT_EVALUATED**. These results concern executable code,
checked business calculations and controlled access; they do **not** constitute
production certification or evidence that missing source values exist.
The executed audit and logs remain locally under
`data/logs/phase1_acceptance_20261024/` (Git-ignored).

See the [Phase 1 requirement-by-requirement acceptance matrix](../phase-1/docs/task-documentation/pq05_workforce_dashboard.md#phase-1-acceptance-audit--24-october-2026)
for Core and Level-up status. The final dashboard and its five CEO questions,
date/department filters, mobile layout and supplementary
**Hiring-to-Exit Ratio = 80 / 37 = 2.16 hires per exit** remain verified.
[Final desktop screenshot](../phase-1/docs/evidence/screenshots/pq05_phase1_acceptance_20261024/workforce_desktop.png)
and [mini-challenge KPI screenshot](../phase-1/docs/evidence/screenshots/pq05_phase1_acceptance_20261024/hiring_to_exit_ratio.png)
are the submission-facing evidence. The older screenshots remain archived for
historical reference only.
