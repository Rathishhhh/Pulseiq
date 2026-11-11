# PQ-05 Workforce & Headcount Dashboard

The default **Cleaned Company Data** dashboard answers five CEO questions using
actual remediated company data. It is labelled **Internal Review**, not
production-certified. Technical quality results and exception history belong in
[company-data remediation](../../../docs/company_data_remediation.md) and [PQ-03](pq03_data_quality.md),
not in executive chart titles or warning banners. Synthetic Demonstration remains
a separate, explicitly generated verification option.

## Run

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m src.reporting_remediation
.\.venv\Scripts\python.exe -m src.local_dashboard
```

Open <http://127.0.0.1:8501>. The local launcher binds only 127.0.0.1 and provides
automatic local access; no token needs copying. It rotates the private owner
credential and invalidates cached sessions using previous credentials. Automatic
access also requires loopback Host/Origin and no forwarding headers. Never
reverse-proxy this launcher or use it for an external deployment. An externally
bound ordinary Streamlit deployment does not receive automatic access and still
requires an explicitly authenticated owner session. Production SSO is not claimed.

Generated databases, tokens, receipts and the persistent disclosure ledger are
ignored under `data/remediation/`. Rebuild when the 24-hour verification expires.
Do not remove the disclosure ledger to improve charts. Use `--port 8511` on the
local launcher if port 8501 is occupied.

## Five CEO questions

Default scope: **Jan–Sep 2026**, company-wide; distributions use **30 Sep 2026**.
These are executed examples, not constants embedded in the dashboard.

| Visible question | Governed source | Visualization and verified default answer |
| --- | --- | --- |
| How many employees do we currently have? | `reporting_metrics.m01` | KPI and reporting month: **441** employees. |
| How has our workforce changed over time? | `m01`, `m02`, `m03` | Monthly headcount line, independently authorized hires/exits comparison, net and percentage KPIs. Opening **398**, closing **441**, hires **80**, exits **37**, growth **+43 (+10.8%)**. |
| Which departments have the largest workforce? | `m01` and reconciled `pq05_members` projection | Ranked horizontal bars with labels: Engineering **167**, Customer Support **59**, Data & AI **52**, Sales **46**, Operations & IT **29**, Product & Design **26**, HR **20**, Finance & Accounts **17**, Marketing **13**, Other departments **12**. Sum **441**. |
| How is our workforce distributed across location tiers? | Reconciled `pq05_members` extension of M01 population | Horizontal comparison: Tier 1 **404 (91.6%)**, Tier 2 **26 (5.9%)**, Tier 3 **11 (2.5%)**. Sum **441**. |
| How is our workforce distributed by work mode? | Reconciled `pq05_members` extension of M01 population | Horizontal comparison: Hybrid **199 (45.1%)**, Onsite **145 (32.9%)**, Remote **97 (22.0%)**. Sum **441**. |

The monthly line shows **405, 409, 408, 407, 409, 417, 421, 427, 441** for Jan–Sep,
plus opening December 2025 headcount **398**. These are genuine governed values.
Monthly headcount can be released without publishing every monthly hire/exit
cell. Movement bars use separately checked period totals; they do not sum
suppressed cells or invent zeros. Unavailable observations stay gaps with
`connectgaps=False`.

An optional level chart shows Level 2 **139**, Level 3 **123**, Level 1 **76**,
Level 4 **69**, Level 5 **21**, Other groups **13**. All five official questions
have visible headings. Every chart has a calculated finding title, units,
exact-value hover text and one numerical insight **below** the chart.

## Filtering and metric lineage

Department and date filters update all questions, counts, percentages, titles
and insights. Stock/mix uses the ending month; M02/M03 covers the selected
interval. Growth compares closing M01 with the month end immediately before
the selected start. Transfers can make department growth differ from hires less
exits; no transfer is labelled a hire. A zero opening denominator has no growth
percentage. Empty or reversed selections show a clear selection message.

The presentation modules use only the authorized aggregate API. The trusted
service reads official `reporting_metrics.m01`–`m03` and the SCD-effective
`pq05_members` metric projection, reconciles all contributors and mix totals,
and returns aggregate payloads without employee identifiers. Projection SQL
uses the same active/hire/exit predicates as M01–M03. It adds no official metric
ID and changes none of the 28 definitions. The browser cannot select a database,
raw table, SQL statement, employee ID or arbitrary demographic filter.

## Privacy and integrity

The dictionary minimum for M01–M03 is **five distinct people**, inherited by the
mix extension. Small positive groups are never returned directly. Their labels
are withheld and categories may be combined into Other. Complementary totals,
date/department filtering and all previously released values remain subject to
the same persistent disclosure history across sessions and pipeline rebuilds.

The former rule required every contributor intersection to contain five people.
That is sufficient but unnecessarily restrictive for marginal counts: two
large totals do not necessarily reveal their intersection. The current policy
keeps the history and instead proves count uncertainty with integer populations
consistent with **every** previous total. Each small observed profile must have
an exactly checked feasible population where it is empty and another where it
has at least five people. If either witness is missing, times out or fails exact
integer verification, the candidate count is withheld. Already published totals
remain constraints. This is a conservative count-inference test, not a claim of
identity anonymity or protection from arbitrary external knowledge.

The implementation uses the documented [SciPy integer feasibility API](https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.milp.html).
Repeated equivalent queries reuse decisions; solver uncertainty fails closed.
First requests for an unseen scope can take longer while integer witnesses are
checked; repeated scopes reuse cached decisions. The pinned SciPy dependency
requires Python 3.12+; this checkout is verified on Python 3.13.5.
An external signed ledger receipt detects deleted/modified history. Read-only
artifact receipts bind database/report contents, all official SQL and governing
code/contracts/dictionaries. Tampering, stale verification and revoked sessions
prevent release. The original B5 boundary and source full-quality gate remain
unchanged; no production approval is fabricated.

## Presentation

Arial typography, navy headings/KPIs, blue primary data and orange comparisons,
white cards with 8px corners and #D9DEE5 borders, #F5F6F8 background. The page
uses two meaningful chart colours. Counts have whole-number labels and
zero-based axes; months remain horizontal. Desktop cards use two columns and
stack on a 390px phone. Technical caveats remain on Data & definitions and in
the linked documentation; unavailable selected results are still explained.

## Verification

Completed final verification on 2026-10-23:

| Executed run | Passed | Failed | Skipped | Errors | Duration | Exit |
| --- | ---: | ---: | ---: | ---: | --- | ---: |
| Full repository regression | **831** | **0** | **0** | **0** | 2,634.29 seconds | **0** |
| Targeted remediation/dashboard suite | **80** | **0** | **0** | **0** | 394.48 seconds | **0** |
| Final presentation AppTest recheck | **2** | **0** | **0** | **0** | 60.18 seconds | **0** |

The targeted/recheck cases overlap the full suite; these are separate run counts,
not 913 unique tests. All final company and synthetic browser checks pass.
The initial early targeted invocation was stopped before completion and is not
counted. Development capture failures were corrected and rerun successfully.
Earlier **817-pass remediation** and **790/39-test synthetic** results are historical.

The full run's core source snapshot remained unchanged. Final mobile spacing,
methodology text and the demo capture helper were separately checked by the
final presentation run and browser workflows. All 107 executable/design/dependency
files match either the regression snapshot or the recorded final refinement
hashes. No protection or expected business result was weakened to pass testing.

The 23 October verification logs remain preserved locally under
`data/logs/pq05/final_20261023/` (not published to GitHub). The original
23 October screenshot folder was archived separately in **Fobes 2** rather than
included in the final submission. Historical reports, the manual workbook and
original source datasets remain preserved.

Completed logs/JUnit XML/exit codes: `regression.*`, `targeted_final.*`,
`presentation.*`; final browser logs: `browser_final.*` and
`synthetic_browser_final.*`. Independent evidence: `independent_verification.json`,
`governance_scenarios.json`, `planted_verification.json`,
`manual_company_checks.json` and `company_result.json` in the same current folder.

The original desktop, mobile, date-filter, department-filter and browser-check
artifacts from this historical run are available in the local **Fobes 2** archive.
For the publicly included *latest* dashboard evidence, see the
[Phase 1 acceptance desktop screenshot](../evidence/screenshots/pq05_phase1_acceptance_20261024/workforce_desktop.png)
and [current browser checks](../evidence/screenshots/pq05_phase1_acceptance_20261024/browser_checks.json).
The 24 October acceptance screenshots do not represent captures taken during
this 23 October verification run.

Final browser assertions pass: automatic local access without a token field,
all five question headings, six charts, insights below charts, no technical
banners, August **427**, Engineering **167**, proxy authentication required,
zero page errors and no desktop/mobile horizontal overflow. Mobile title spacing
was corrected after visual inspection, then recaptured and checked again.

The independent current-data audit matches all **28** metrics across **38,342**
comparisons. Business values in all **23** reporting tables and outputs of all
28 metric views match the preceding remediation generation. All 11 planted
categories are still detected against original data; five separate worked
company calculations match. The complete retained disclosure history passes
its signature check and the new integer-witness count-inference audit.

## Files changed in final completion

Modified existing files (17):

- `README.md`, `requirements.txt`, `assets/workforce.css`.
- `docs/company_data_remediation.md`, `phase-1/docs/task-documentation/pq03_data_quality.md`,
  `phase-1/docs/task-documentation/pq05_workforce_dashboard.md`.
- `pages/1_Workforce.py`, `pages/2_Data_and_definitions.py`.
- `src/company_dashboard.py`, `src/company_reporting.py`,
  `src/reporting_integrity.py`, `src/reporting_quality.py`,
  `src/workforce_runtime.py`.
- `tests/test_reporting_remediation.py`, `tests/test_workforce_app.py`.
- `scripts/capture_company_dashboard.py`, `scripts/capture_pq05.py`.

Created: `src/local_dashboard.py`, `src/workforce_privacy.py`, plus the four
screenshots and `browser_checks.json` linked above (seven Git-visible files).
Ignored current logs, disposable verification environments and a new private
reporting generation were also created. Runtime `latest.json`, the rotated
owner credential, disclosure ledger and its signed receipt changed deliberately;
previous generations and evidence were preserved.

The earlier `.gitignore` and `src/etl.py` working-tree modifications are carried
forward unchanged by this completion task. No original metric/DQ SQL, source
dataset, validation reference, historical report/JSON or manual workbook changed.

Final preservation: **642 of 663 baseline files unchanged**, exactly 17 intended
project edits and four intended private runtime-state updates. All original
CSV/Excel, the main database, previous generations/evidence, 28 metric SQL files
and 14 DQ SQL files are preserved. Source history remains **1 PASS / 13 FAIL,
BLOCK**. Whitespace, Python syntax and `pip check` pass. Preservation details
and full Git status are in `preservation_final.json` and `git_status_final.txt`.
The branch remains `task-5-workforce-dashboard`, HEAD
`3113004d14b2854cc5867e538909d2c026ffefa6`, with the index unchanged.
The working tree has five modified tracked files and 46 untracked files,
including carried work and the four preserved historical files. Nothing was
staged, committed, pushed or merged; no PR or branch switch occurred.

Known limits: Finance must resolve the INR 18,450 June ledger discrepancy;
unproven identities/task dates and fresh contract-valid AI inputs still require
source-owner evidence. A small/inferable selection can remain unavailable even
when its source exists. Production identity integration, certification and
scheduled refresh are not implemented. All five CEO questions have supported
company-wide answers; detailed unsafe slices are not an acceptance shortcut.

## Final quality correction, 24 October 2026

The 23 October verification above is preserved history. The current reporting
generation evaluates **12 PASS / 1 FAIL / 1 NOT_EVALUATED**. C14 now distinguishes
audited small-group candidates from actual disclosure violations and verifies
suppression through the existing workforce guard. All 81 original M01 candidates
remain recorded; 806 positive small workforce cohorts are withheld. Minimums,
complementary protection, authorization and disclosure history are unchanged.

June's INR 18,450 financial discrepancy remains unresolved and fresh eligible
AI feeds remain unavailable. Certification remains blocked. The independent
current-data audit again matches 28 metrics / 38,342 comparisons and confirms
the five CEO questions; all 11 original planted issues remain detectable.
See [correction details](../../../docs/company_data_remediation.md#final-quality-correction-24-october-2026)
and `data/logs/final_quality_20261024/` for current execution evidence.
The current focused regression passed **240 tests**, zero failures/errors/skips,
exit **0** (827.25 seconds), including dashboard AppTest and privacy regressions.
The preceding full-repository result remains the historical 23 October run.

## Phase 1 mini challenge: Hiring-to-Exit Ratio

**Business question:** How many employees were hired for every employee who left?
**Formula:** total hires (M02) / total exits (M03). The custom view
`reporting_custom.hiring_to_exit_ratio` is defined in
[`sql/custom/hiring_to_exit_ratio.sql`](../../../sql/custom/hiring_to_exit_ratio.sql)
and installed by `src/custom_metrics.py` during reporting-metric deployment.
It has no official metric ID and adds nothing to the 28-row official catalog.

The view joins governed M02/M03 at department/month grain, using M01's scope
to detect missing movement rows. It retains additive counts and a monthly ratio.
For the selected period and department group, the trusted service sums the input
counts and divides the sums, without averaging component ratios. Monthly cells
with zero exits can contribute to a wider period with positive total exits;
missing or unavailable cells cannot silently contribute partial totals.

The supplementary card sits immediately below the net growth/growth rate/hires/
exits row within the existing workforce-change analysis. It keeps the five CEO
questions, six charts and existing styling. Its title is **Hiring-to-Exit Ratio**,
with units **hires per exit** and a dynamic numerical explanation.
The card uses the actual cleaned company dataset through governed views.

The service compares the custom SQL totals with the already-authorized M02/M03
counts for the same filters. If either count is suppressed, the ratio is withheld
too, including its numerical explanation. No additional disclosure is introduced
and no privacy threshold, complementary rule, session requirement, certification
or authorization boundary changes. SQL and module contents are included in the
existing signed artifact receipt. Privileged SQL candidates are not public API
responses. Synthetic Demonstration continues to be separate and unchanged.

With zero exits, the card displays **Not defined** and explains that no hires-per-
exit ratio can be calculated. Missing inputs display **Unavailable**. Privacy
suppression displays **Unavailable** without revealing either protected input.

### Repeating the company-data calculation

1. Select **Cleaned Company Data**, **January–September 2026**, all departments.
2. Confirm the independently verified governed counts: **80 hires**, **37 exits**.
3. On a calculator, enter **80 ÷ 37 = 2.162162162…**.
4. Round only the final result to two decimals: **2.16 hires per exit**.

The displayed explanation is “For every employee who exited, approximately 2.16
employees were hired.” SQL via the new view and independent Python `Decimal`
division agree. Verification was automated by Codex; project-owner independent
verification remains a manual step.

This privileged engineering query reproduces the selected company calculation:

```sql
SELECT SUM(total_hires) AS hires, SUM(total_exits) AS exits,
       SUM(total_hires)::DOUBLE / NULLIF(SUM(total_exits), 0) AS hiring_to_exit_ratio
FROM reporting_custom.hiring_to_exit_ratio
WHERE month_start_date BETWEEN DATE '2026-01-01' AND DATE '2026-09-01';
```

The trusted service additionally rejects missing/unavailable component cells
and applies authorization and suppression before returning a ratio. Direct SQL
access is restricted to privileged verification, as for the other metric views.

The original mini-challenge screenshots are preserved in the local **Fobes 2**
archive. The newer final-acceptance set provides GitHub-accessible screenshots
of the completed [Hiring-to-Exit Ratio KPI](../evidence/screenshots/pq05_phase1_acceptance_20261024/hiring_to_exit_ratio.png),
[full desktop dashboard](../evidence/screenshots/pq05_phase1_acceptance_20261024/workforce_desktop.png),
[date filter](../evidence/screenshots/pq05_phase1_acceptance_20261024/workforce_date_filtered.png),
[department filter](../evidence/screenshots/pq05_phase1_acceptance_20261024/workforce_department_filtered.png)
and [390px mobile layout](../evidence/screenshots/pq05_phase1_acceptance_20261024/workforce_mobile.png).
These final-acceptance images are not represented as captures from the earlier
mini-challenge test run. The original execution logs remain available locally
under `data/logs/mini_challenge_20261024/`.
Original remediation evidence and quality reports remain unchanged; current
reporting quality stays **12 PASS / 1 FAIL / 1 NOT_EVALUATED**, with gate **BLOCK**.

Executed company-data scenarios:

| Scope | Authorized hires | Authorized exits | Dashboard ratio |
| --- | ---: | ---: | --- |
| Company, Jan–Sep 2026 | 80 | 37 | 2.16 |
| Engineering, Jan–Sep 2026 | 31 | 16 | 1.94 |
| Company, Jan–Aug 2026 | Withheld | Withheld | Unavailable |
| Company, Sep 2026 | Withheld | Withheld | Unavailable |

The filtered privacy results respect retained disclosure history; they are not
estimated from hidden SQL candidates. Zero-exit, missing-row/value, unavailable
input and other boundary cases use controlled automated fixtures rather than
altering company records. Browser checks confirm six charts, five CEO headings,
the ratio/explanation, both filters, authentication, mobile stacking and no
horizontal overflow or page errors.

Final mini-challenge regression: **261 passed / 0 failed / 0 errors / 0 skipped**,
exit **0**, **547.04 seconds**. This covers custom SQL/arithmetic, zero exits,
missing values/rows, department/date filters, privacy suppression and integrity,
dashboard AppTest, remediation and original DQ checks/execution. All **28**
official outputs remain unchanged and match **38,342** independent comparisons;
all **23** reporting business tables remain unchanged. The retained disclosure
history passes its signature, contributor minimum and complementary-inference
checks. The 23 October full-repository run remains historical.

An initial invocation exposed an AppTest service-patch isolation issue after the
new unit tests imported the dashboard earlier. Patching both service references
fixed the test setup; the affected **19-case** recheck and complete **261-test**
rerun passed. The recheck overlaps the final count. Initial logs are retained;
final evidence is `regression_final.xml` / `.log` / `.exit`, `verification.json`
and `preservation.json` in the current evidence folder.

Implementation files: created `sql/custom/hiring_to_exit_ratio.sql`,
`src/custom_metrics.py`, `tests/test_custom_metrics.py` and the five linked PNGs
plus `browser_checks.json`. Modified `src/company_reporting.py`,
`src/company_dashboard.py`, `src/reporting_remediation.py`,
`src/reporting_integrity.py`, `tests/test_reporting_remediation.py`,
`scripts/capture_company_dashboard.py`, `README.md` and this guide. No official
metric SQL, source file, main historical database or prior evidence was edited.

## Phase 1 acceptance audit — 24 October 2026

The authority is the PQ-01–PQ-05 playbook supplied by the owner in this
conversation. Final work and inspection are confined to this project. PASS
describes the engineering requirement, not certification of failed source data.
BLOCKED identifies a requirement that still lacks valid inputs or evidence.

| Task | Core complete | Level-up complete | Qualification |
| --- | ---: | ---: | --- |
| PQ-01 | 2 / 2 | 1 / 1 | End-to-end load, counted rejections; incremental month merge verified. |
| PQ-02 | 2 / 2 | 1 / 1 | Eligible cleaned relationships/counts reconcile; source exceptions explicit; fiscal date view added. |
| PQ-03 | 2 / 2 | 1 / 1 | All 14 checks run, all 11 planted issues detected; critical FAIL exits 1. |
| PQ-04 | 1 / 2 | 1 / 1 | 28 executable views, 26 with numeric company results; five prior synthetic owner checks and 28 dedicated calculation tests. |
| PQ-05 | 2 / 2 | 1 / 1 | Five CEO questions, finding titles, filters and mobile layout. |

### Requirement-by-requirement matrix

| Requirement | Status | Evidence and practical limit |
| --- | --- | --- |
| PQ-01 Goal: repeatable contract-validating load | PASS | `src/etl.py`; transaction, repeatability and contract tests. |
| Use: all fact sheets and contracts | PASS | All 29 feeds; workbook/CSV contracts and column coverage. |
| Step: run one load command | PASS | `python -m src.pipeline`; DuckDB implementation. |
| Step: read feed contracts | PASS | Official rules, explicit coverage and unspecified-rule warnings. |
| Step: validate applicable column type/nullability/allowed values | PASS | All 341 columns inventoried; formal contracts and dictionary types. No invented rules for 25 feeds without formal contracts. |
| Step: quarantine rejects with reasons | PASS | 450 upstream rejects: 430 risk, 20 task; raw records/reasons retained. |
| Step: log rows in/out | PASS | 62,770 = 62,320 accepted + 450 quarantined, per-feed/run logs. |
| Core: one command end to end | PASS | Reporting build completes; critical-policy pipeline intentionally exits 1 for actual C01 failure. |
| Core: rejected rows counted/explained | PASS | Quarantine, row-count and contract-coverage evidence. |
| Level-up: incremental new months | PASS | `src/incremental_etl.py`; atomic month merge, cache integrity, cross-month uniqueness tests. |
| Watch: never silently drop rows | PASS | Stage reconciliation and audited remediation exclusions. |
| Deliver: ETL and log | PASS | Existing entry points/history and current build evidence. |
| PQ-02 Goal: star schema and employee history | PASS | Warehouse modules and SCD/relationship tests. |
| Use: dimensions and facts | PASS | 11 dimensions, 12 fact projections and supporting reporting views. |
| Step: study README join map | PASS | Existing join-map decisions in `docs/pq02_star_schema.md`. |
| Step: build dimension/fact tables | PASS | Accepted inputs; raw/rejected counts reconcile separately. |
| Step: employee_key respects history | PASS | Version-aware facts/event-effective attribution; unknown assignment dates stay unknown. |
| Step: primary keys/no orphan keys | PASS | Key/cardinality checks; no unexplained cleaned reporting orphans. Original source exceptions retained. |
| Step: star schema diagram | PASS | Existing Mermaid diagram in schema guide. |
| Core: every eligible fact joins dimensions | PASS | Relationship verification; unproven identities remain audited exceptions. |
| Core: counts reconcile to raw | PASS | Accepted + quarantine/exclusions account for source populations. |
| Level-up: fiscal-quarter date view | PASS | `dw.dim_date_fiscal` / `reporting.dim_date_fiscal`; April-start FY labels and six boundary assertions. |
| Watch: department moves retain both histories | PASS | SCD/event-date tests. |
| Deliver: warehouse and diagram | PASS | Reporting generation and existing schema guide. |
| PQ-03 Goal: checks on load, then planted comparison | PASS | Integrated pipeline and separate original-data issue comparison. |
| Use: catalog and known issues | PASS | Catalog authority and authorized comparison; no answer-key values enter calculations. |
| Step: read 14-check catalog | PASS | All DQ-C01–DQ-C14 IDs/schema/semantics checked. |
| Step: SQL returns bad rows | PASS | Original 14 SQL files unchanged; controlled failure tests. |
| Step: dq_results and summary | PASS | Persistent run/result/failure history. |
| Step: run on every load | PASS | Integrated pipeline and reporting rebuild. |
| Step: then compare eleven planted issues | PASS | `planted_verification.json`: 11 detected; checked source inputs unchanged. |
| Core: 14 checks run automatically | PASS | 12 PASS / 1 FAIL / 1 NOT_EVALUATED, zero ERROR; C11 executes without eligible fresh input. |
| Core: note missed issues and why | PASS | None missed; earlier/current evidence retained. |
| Level-up: critical failure blocks pipeline | PASS | `critical_gate.exit` = 1; gate BLOCK is expected. |
| Watch: verify with a bad row | PASS | Existing per-check failure fixtures, not empty passing stubs. |
| Deliver: suite and report | PASS | Existing DQ guide/history and current evidence. |
| PQ-04 Goal: reusable views and privacy | PASS | All 28 definitions retained; protected reporting boundary. |
| Use: metric dictionary | PASS | Workbook/CSV alignment; grain/source/minimum recorded for each ID. |
| Step: read all 28 definitions | PASS | All-metric JSON and dedicated availability document. |
| Step: one SQL view per metric | PASS | `sql/metrics/M01.sql`–`M28.sql` unchanged; 28 executable views. |
| Step: respect grain/minimum group | PASS | Contributor, complementary and retained-disclosure tests; privileged candidates are not public releases. |
| Step: catalog name/definition/source | PASS | Existing 28-row catalog; custom ratio separate. |
| Step: five calculator checks | PASS | Preserved M01/M04/M13/M16/M22 owner workbook, synthetic, verified 23 October. Automated company checks do not create new owner sign-off. |
| Core: 28 views exist and return data | BLOCKED | M27 has no eligible batch; M28 has no actuals. M26 historical implementation defect fixed. |
| Core: five hand checks match | PASS | Existing synthetic owner workbook unchanged. |
| Level-up: unit test per metric | PASS | 28 separate numeric source-oracle tests plus existing edge suites. |
| Watch: one governed meaning | PASS | Original SQL untouched; dashboard queries governed views. M26 binding preserves formula/grain. |
| Deliver: metric views | PASS | 28 reusable views/catalog; source limitations explicit. |
| PQ-05 Goal: workforce stock/movement/mix | PASS | Actual cleaned company data, authorized aggregates, six charts. |
| Use: employee/headcount/location | PASS | Governed projections; no synthetic company substitution. |
| Step: plan five CEO questions | PASS | Existing five-question layout map; no separate physical-paper artifact asserted. |
| Step: KPIs/trend/department/location/work mode | PASS | Existing sections and current browser assertions. |
| Step: department/date filters | PASS | Engineering and shortened-date browser scenarios, unit/AppTest coverage. |
| Step: consistent palette | PASS | Navy/blue/orange and Arial retained. |
| Step: insight under every chart | PASS | Dynamic numerical insights, five headings/six charts. |
| Core: five questions answered | PASS | 441 headcount; +43 (+10.8%); Engineering 167; tiers 404/26/11; modes 199/145/97. |
| Core: titles state findings | PASS | Calculated titles update with scope. |
| Level-up: mobile layout | PASS | 390px capture, stacked KPIs, no horizontal overflow. |
| Watch: answer titles rather than topic labels | PASS | Finding-bearing question/chart sections verified. |
| Deliver: dashboard | PASS | Guarded local Streamlit preview and screenshots; production certification separate. |

### Corrections and verification

Three Level-up gaps are now implemented: incremental month publication, fiscal
quarter labels, and individual numeric tests for all 28 metrics. Incremental
replay of **62,770** unchanged supplied records validated **0** rows and retained
clean payloads exactly. One labelled synthetic new month in an ignored
disposable copy validated **1** row, reused **62,770**, and used
`PARTITION_MERGE`; replay validated zero. Synthetic inputs never entered company
reporting. Source/reference changes, global duplicates and cache tampering
invalidate the appropriate decisions; mixed-date risk batches stay whole.

M26 now retains accepted past scored events independently of expired current
feeds. Its 36 results remain historical/provisional; timestamps are unchanged.
All **38,378** official result-cell comparisons match independent source
calculations. Exact all-metric availability, joins, queries, required records
and classifications are in the single new
[data-availability document](PQ04_Metric_Data_Availability_Issues.md).

DQ-C14 remains PASS: small candidates are suppressed with audit evidence.
C01 remains FAIL for the unresolved **INR 18,450** June conflict. C11 remains
NOT_EVALUATED without a genuine fresh eligible AI feed. Historical M26 values
do not satisfy freshness. No balancing entries or predictions are invented.

The full regression exposed a compatibility defect in the new optional fiscal
view: preserved warehouses predating it were incorrectly treated as incomplete.
Snapshot verification now includes the extension when present, retaining
compatibility with old snapshots; removing it from a newly saved snapshot still
fails verification. All three targeted checks pass in
`legacy_fiscal_verified.xml`. Original databases were not upgraded or changed.

The supplementary ratio remains **80 / 37 = 2.162162…**, displayed **2.16 hires
per exit**, and Engineering **31 / 16 = 1.94**. Dynamic explanations and privacy
withholding remain intact. Calculator repeat steps above enable owner review;
no new owner verification is asserted.

Current evidence: `data/logs/phase1_acceptance_20261024/`. Focused verification:
**57 passed**, exit **0**; fiscal compatibility recheck **3 passed**, exit **0**.
Final full regression: **892 passed / 0 failures / 0 errors / 0 skipped**, exit
**0**, **1,663.73 seconds**. These counts overlap and must not be added together.
The completed run is `full_regression_completed.xml` / `.log` / `.exit`.
The earlier full run recorded 890 passes and one fiscal compatibility failure;
it is retained as diagnosis evidence, superseded by the complete passing rerun.
Browser assertions pass all five questions, six charts, both filters, ratio,
authentication and 390px layout, with zero overflow or browser errors.
Dependency verification (`pip check`) passes. `preservation.json` records final
source/history, SQL, business-table, disclosure-ledger and Git preservation.
No interrupted or superseded run is counted as a passing completed check.

The verified local preview for this audit is `http://127.0.0.1:8512`.

[Current KPI](../evidence/screenshots/pq05_phase1_acceptance_20261024/hiring_to_exit_ratio.png),
[desktop](../evidence/screenshots/pq05_phase1_acceptance_20261024/workforce_desktop.png),
[department](../evidence/screenshots/pq05_phase1_acceptance_20261024/workforce_department_filtered.png),
[date](../evidence/screenshots/pq05_phase1_acceptance_20261024/workforce_date_filtered.png),
[390px mobile](../evidence/screenshots/pq05_phase1_acceptance_20261024/workforce_mobile.png).

Historical daily activity, owner approval and narrated demos are not invented.
Git submission and any owner presentation/acceptance remain manual. No commit,
push, merge, PR or branch change was performed. Implementation is ready for
review with explicit limits; full Phase 1 acceptance cannot be claimed while
two official metrics lack valid company results.
