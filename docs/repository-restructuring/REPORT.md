# Phase-wise repository restructuring — implementation and verification

Date: November 11, 2026 (Asia/Calcutta). Scope: documentation and evidence organization for Aura Workforce review of PQ-01–PQ-15. Repository: the existing PulseIQ checkout; no second submission repository or Phase 4 implementation.

## Implementation summary

The root project guide was retained and expanded with prominent phase navigation, business context, architecture, technology/directory maps, explicit ETL and warehouse review commands, environment guidance and current development limitations. Three standalone phase guides document all 15 official tasks, including objectives, implementation, governed inputs, technical decisions, source/SQL/test links, dashboard behavior, evidence and remaining limitations.

Safe migration relocated **19 Markdown narratives, 12 existing evidence files and one existing audit CSV**. Application, dataset, SQL, script, test, dependency and runtime-configuration paths remain operationally unchanged. Seven task narratives have executable dependencies and stay in root `docs/`; shared remediation stays there too. Runtime-dependent evidence and log paths remain intact and are indexed by the phase guides. No source code is duplicated into phase directories.

Historical task evidence remains historical. In particular, the root README now links the later PQ-15 runtime-fix report rather than repeating its superseded unresolved-import warning. It retains the original partial company-goal/policy/usability requirements, missing finance reference amounts, current-AI restrictions and production-access limitations.

## Final directory tree

```text
README.md                         retained and improved project guide
app.py / pages/ / src/ / sql/      original integrated application paths
scripts/ / tests/                 original verification paths
03_Data/ / data/ / assets/        original operational/source paths
.streamlit/                       original configuration
docs/
  company_data_remediation.md     shared cross-phase history
  pq02_star_schema.md             verifier-dependent diagram
  pq13_cross_department.md        page-referenced report
  pq15_*.md                      five tool-dependent narratives
  evidence/pq08 ... pq15/         retained producer/consumer evidence
  repository-restructuring/       this change's report and verification
phase-1/
  README.md
  docs/
    task-documentation/           eight existing narratives
    evidence/                     eight existing artifacts
      screenshots/pq05_phase1_acceptance_20261024/
    reports/pq04_metric_audit.csv
phase-2/
  README.md
  docs/
    task-documentation/           six existing narratives
    evidence/screenshots/
      pq07_attrition_20261027/
      pq07_historical_20261027/
phase-3/
  README.md
  docs/task-documentation/        five existing narratives
```

No existing Phase 2/3 report or Phase 3 evidence bundle was safe to relocate, so empty `reports/` or `evidence/` directories were not created for those cases. Existing root evidence is linked directly. Phase 4 will be added to this repository after its task requirements become available.

## Created files

New authored guides: [Phase 1](../../phase-1/README.md), [Phase 2](../../phase-2/README.md), [Phase 3](../../phase-3/README.md), and this report. Root [README.md](../../README.md) is an update to the existing file.

New verification artifacts for this restructuring:

- [Migration manifest](migration-manifest.json): every old/new path, original SHA-256, immediate post-move SHA-256, final SHA-256 and path-edit status.
- [Link verification](link-verification.json): checked internal destinations and heading fragments.
- [Preservation verification](preservation.json): tracked/operational/source/data/evidence comparisons and document-content checks.
- [Test and initialization summary](test-summary.json): actual current execution results and limitations.
- [Full regression JUnit XML](full-regression.xml): the new full-suite result; prior task receipts are preserved.

The 32 relocated existing files are listed below, separately from newly authored work. No documents were invented to populate phase report folders.

## Migrated task documentation

| Original path | New path | Final content treatment |
| --- | --- | --- |
| `docs/data_contract_notes.md` | [phase-1/docs/task-documentation/data_contract_notes.md](../../phase-1/docs/task-documentation/data_contract_notes.md) | Exact bytes |
| `docs/pq03_data_quality.md` | [phase-1/docs/task-documentation/pq03_data_quality.md](../../phase-1/docs/task-documentation/pq03_data_quality.md) | Path references only; see preservation record |
| `docs/pq03_rule_decisions.md` | [phase-1/docs/task-documentation/pq03_rule_decisions.md](../../phase-1/docs/task-documentation/pq03_rule_decisions.md) | Exact bytes |
| `docs/pq04_governed_metrics.md` | [phase-1/docs/task-documentation/pq04_governed_metrics.md](../../phase-1/docs/task-documentation/pq04_governed_metrics.md) | Path references only; see preservation record |
| `docs/pq04_m20_targeted_audit.md` | [phase-1/docs/task-documentation/pq04_m20_targeted_audit.md](../../phase-1/docs/task-documentation/pq04_m20_targeted_audit.md) | Path references only; see preservation record |
| `docs/pq04_manual_verification.md` | [phase-1/docs/task-documentation/pq04_manual_verification.md](../../phase-1/docs/task-documentation/pq04_manual_verification.md) | Path references only; see preservation record |
| `docs/PQ04_Metric_Data_Availability_Issues.md` | [phase-1/docs/task-documentation/PQ04_Metric_Data_Availability_Issues.md](../../phase-1/docs/task-documentation/PQ04_Metric_Data_Availability_Issues.md) | Path references only; see preservation record |
| `docs/pq05_workforce_dashboard.md` | [phase-1/docs/task-documentation/pq05_workforce_dashboard.md](../../phase-1/docs/task-documentation/pq05_workforce_dashboard.md) | Path references only; see preservation record |
| `docs/pq06_attendance_leave.md` | [phase-2/docs/task-documentation/pq06_attendance_leave.md](../../phase-2/docs/task-documentation/pq06_attendance_leave.md) | Path references only; see preservation record |
| `docs/pq07_attrition.md` | [phase-2/docs/task-documentation/pq07_attrition.md](../../phase-2/docs/task-documentation/pq07_attrition.md) | Path references only; see preservation record |
| `docs/pq08_team_productivity.md` | [phase-2/docs/task-documentation/pq08_team_productivity.md](../../phase-2/docs/task-documentation/pq08_team_productivity.md) | Path references only; see preservation record |
| `docs/pq09_payroll_cost.md` | [phase-2/docs/task-documentation/pq09_payroll_cost.md](../../phase-2/docs/task-documentation/pq09_payroll_cost.md) | Path references only; see preservation record |
| `docs/pq10_budget_vs_actual.md` | [phase-2/docs/task-documentation/pq10_budget_vs_actual.md](../../phase-2/docs/task-documentation/pq10_budget_vs_actual.md) | Path references only; see preservation record |
| `docs/pq10_final_acceptance.md` | [phase-2/docs/task-documentation/pq10_final_acceptance.md](../../phase-2/docs/task-documentation/pq10_final_acceptance.md) | Path references only; see preservation record |
| `docs/pq11_financial_source_audit.md` | [phase-3/docs/task-documentation/pq11_financial_source_audit.md](../../phase-3/docs/task-documentation/pq11_financial_source_audit.md) | Path references only; see preservation record |
| `docs/pq11_profit_loss.md` | [phase-3/docs/task-documentation/pq11_profit_loss.md](../../phase-3/docs/task-documentation/pq11_profit_loss.md) | Path references only; see preservation record |
| `docs/pq12_receivables_cash_flow.md` | [phase-3/docs/task-documentation/pq12_receivables_cash_flow.md](../../phase-3/docs/task-documentation/pq12_receivables_cash_flow.md) | Path references only; see preservation record |
| `docs/pq14_ai_signals.md` | [phase-3/docs/task-documentation/pq14_ai_signals.md](../../phase-3/docs/task-documentation/pq14_ai_signals.md) | Path references only; see preservation record |
| `docs/pq15_acceptance_plan.md` | [phase-3/docs/task-documentation/pq15_acceptance_plan.md](../../phase-3/docs/task-documentation/pq15_acceptance_plan.md) | Exact bytes |

## Migrated evidence and existing reports

| Original path | New path | Final content treatment |
| --- | --- | --- |
| `docs/evidence/pq01_count_summary.png` | [phase-1/docs/evidence/pq01_count_summary.png](../../phase-1/docs/evidence/pq01_count_summary.png) | Exact bytes |
| `docs/evidence/pq04_b6_manual_checks.xlsx` | [phase-1/docs/evidence/pq04_b6_manual_checks.xlsx](../../phase-1/docs/evidence/pq04_b6_manual_checks.xlsx) | Exact bytes |
| `docs/screenshots/pq05_phase1_acceptance_20261024/browser_checks.json` | [phase-1/docs/evidence/screenshots/pq05_phase1_acceptance_20261024/browser_checks.json](../../phase-1/docs/evidence/screenshots/pq05_phase1_acceptance_20261024/browser_checks.json) | Exact bytes |
| `docs/screenshots/pq05_phase1_acceptance_20261024/hiring_to_exit_ratio.png` | [phase-1/docs/evidence/screenshots/pq05_phase1_acceptance_20261024/hiring_to_exit_ratio.png](../../phase-1/docs/evidence/screenshots/pq05_phase1_acceptance_20261024/hiring_to_exit_ratio.png) | Exact bytes |
| `docs/screenshots/pq05_phase1_acceptance_20261024/workforce_date_filtered.png` | [phase-1/docs/evidence/screenshots/pq05_phase1_acceptance_20261024/workforce_date_filtered.png](../../phase-1/docs/evidence/screenshots/pq05_phase1_acceptance_20261024/workforce_date_filtered.png) | Exact bytes |
| `docs/screenshots/pq05_phase1_acceptance_20261024/workforce_department_filtered.png` | [phase-1/docs/evidence/screenshots/pq05_phase1_acceptance_20261024/workforce_department_filtered.png](../../phase-1/docs/evidence/screenshots/pq05_phase1_acceptance_20261024/workforce_department_filtered.png) | Exact bytes |
| `docs/screenshots/pq05_phase1_acceptance_20261024/workforce_desktop.png` | [phase-1/docs/evidence/screenshots/pq05_phase1_acceptance_20261024/workforce_desktop.png](../../phase-1/docs/evidence/screenshots/pq05_phase1_acceptance_20261024/workforce_desktop.png) | Exact bytes |
| `docs/screenshots/pq05_phase1_acceptance_20261024/workforce_mobile.png` | [phase-1/docs/evidence/screenshots/pq05_phase1_acceptance_20261024/workforce_mobile.png](../../phase-1/docs/evidence/screenshots/pq05_phase1_acceptance_20261024/workforce_mobile.png) | Exact bytes |
| `docs/screenshots/pq07_attrition_20261027/attrition_desktop.png` | [phase-2/docs/evidence/screenshots/pq07_attrition_20261027/attrition_desktop.png](../../phase-2/docs/evidence/screenshots/pq07_attrition_20261027/attrition_desktop.png) | Exact bytes |
| `docs/screenshots/pq07_attrition_20261027/attrition_mobile.png` | [phase-2/docs/evidence/screenshots/pq07_attrition_20261027/attrition_mobile.png](../../phase-2/docs/evidence/screenshots/pq07_attrition_20261027/attrition_mobile.png) | Exact bytes |
| `docs/screenshots/pq07_historical_20261027/attrition_desktop.png` | [phase-2/docs/evidence/screenshots/pq07_historical_20261027/attrition_desktop.png](../../phase-2/docs/evidence/screenshots/pq07_historical_20261027/attrition_desktop.png) | Exact bytes |
| `docs/screenshots/pq07_historical_20261027/attrition_mobile.png` | [phase-2/docs/evidence/screenshots/pq07_historical_20261027/attrition_mobile.png](../../phase-2/docs/evidence/screenshots/pq07_historical_20261027/attrition_mobile.png) | Exact bytes |
| `docs/pq04_metric_audit.csv` | [phase-1/docs/reports/pq04_metric_audit.csv](../../phase-1/docs/reports/pq04_metric_audit.csv) | Exact bytes |

The original screenshot subdirectory names, task IDs, intermediate checkpoints and workbook/CSV contents are preserved. The migration manifest maps historical locations in captured evidence to their current locations; historical JSON/CSV payloads are not rewritten to pretend they were generated elsewhere.

## Deliberately preserved files and locations

| Original location | Why retained | Review route |
| --- | --- | --- |
| `docs/pq02_star_schema.md` | `src/verify_warehouse.py` reads its Mermaid entities directly | [Phase 1 PQ-02](../../phase-1/README.md#pq-02-star-schema-warehouse) |
| `docs/pq13_cross_department.md` | `pages/10_Cross_department.py` explicitly directs users to it | [Phase 3 PQ-13](../../phase-3/README.md#pq-13-cross-department-impact-view) |
| `docs/pq15_executive_scorecard.md` | PQ-15 finish/audit/correction utilities read, update or inventory this path | [Phase 3 PQ-15](../../phase-3/README.md#pq-15-executive-company-health-scorecard) |
| `docs/pq15_executive_enhancement.md` | `scripts/finish_pq15_enhancement.py` writes the report | Same PQ-15 guide |
| `docs/pq15_final_acceptance_audit.md` | `scripts/finish_pq15_audit.py` writes it; enhancement utility references it | Same PQ-15 guide |
| `docs/pq15_final_correction.md` | `scripts/finish_pq15_correction.py` writes it | Same PQ-15 guide |
| `docs/pq15_runtime_import_fix.md` | `scripts/finish_pq15_runtime.py` writes it | Same PQ-15 guide |
| `docs/company_data_remediation.md` | Shared correction, privacy and acceptance history across phases | [Shared guide](../company_data_remediation.md) |
| `docs/evidence/pq08/` | `scripts/capture_pq08.py` has this default screenshot destination | [Phase 2](../../phase-2/README.md) |
| `docs/evidence/pq09/`, `pq10/` | Capture/verification producers, reference consumers and signed artifact inventories depend on these bundles | [Phase 2](../../phase-2/README.md) |
| `docs/evidence/pq11/` through `pq15/` | Verifiers/captures/finish utilities and historical manifests use their existing bundle paths | [Phase 3](../../phase-3/README.md) |
| `data/logs/` | Protected data directory; established verifier defaults, tracked foundation summaries and private/local-only audit trails | Per-task reproduction guidance |
| `app.py`, `pages/`, `src/`, `sql/`, `scripts/`, `tests/`, `03_Data/`, `data/`, `assets/`, `.streamlit/`, dependency/config files | User-mandated operational preservation | Root project guide and preservation receipt |

Repository-wide path searches preceded moves, including executable literal paths, split `Path` construction, producer defaults and documentation consumers. Only documentation links/live prose path references were corrected; executable files were not edited to accommodate the migration. Captured historical Git-status/output blocks retain their original text. Historical artifact manifests retain their original path/hash claims and must be read with the relocation manifest; re-running an old acceptance finalizer is not a way to certify this new layout.

## Root README improvements and setup verification

- Preserved existing project context, task explanations, historical reconciliation figures and valid local-access instructions.
- Added the three phase links and planned Phase 4 row near the beginning, architecture/data flow, technology purposes and directory ownership.
- Added explicit disposable ETL/warehouse commands, direct virtual-environment commands and configuration/dependency references.
- Documented the existing `--pq06-corrections` flag for the later reporting pages, corrected malformed path examples and replaced clone placeholders with the repository URL supplied in the brief.
- Replaced obsolete current-branch/next-step notes with dated-history context and current scope; linked the later PQ-15 runtime correction without inventing production approval.
- Corrected affected Markdown/image links, including heading fragments; preserved original operational locations.

The installed environment passed `.venv\Scripts\python.exe -m pip check`. CLI `--help` checks succeeded for `src.etl`, `src.warehouse`, `src.pipeline`, `src.reporting_remediation`, `src.budget_warehouse` and `src.local_dashboard`. Commands were checked against their actual parsers. No clean external-machine installation, network clone or active reporting regeneration is claimed: regenerating the owner's current signed reporting state is outside this documentation-preservation change. Python version and initialization results are in the test summary.

## Current verification results

| Check | Actual result |
| --- | --- |
| Four required READMEs | Present; each phase has exactly five correctly named official task sections |
| Internal links | **801 checked / 801 valid / 0 broken** across 32 Markdown files; images, relative destinations and heading fragments included |
| Original tracked files | **614/614 accounted for**, no missing files |
| Operational/source/configuration preservation | **250 tracked files byte-identical** |
| Relocated evidence/report preservation | **13/13 non-Markdown artifacts byte-identical** |
| Document narratives and logical destinations | Preserved except recorded path references; final Markdown hashes differ where rebasing was required |
| Existing local data preservation | **7603 files checked**; unchanged: `True` |
| Installed dependencies and CLI parsers | `pip check` and six CLI `--help` checks passed; Python 3.13.5 |
| Current full pytest suite | **1428 total; 1323 passed; 1 failed; 0 skipped; 104 errors**; exit 1; 2177.586 seconds |
| Real application initialization | **12 real pages initialized** through Streamlit AppTest; 0 exceptions; unauthenticated restricted states only |
| Read-only authenticated freshness probe | `WITHHELD`: `STALE_REPORTING_VERIFICATION` |
| Git whitespace check | Exit 0 |

Exact regression command:

```powershell
.venv\Scripts\python.exe -m pytest -q --junitxml=docs/repository-restructuring/full-regression.xml
```

**Regression is not clean.** The current unsuccessful cases are grouped below; the [test summary](test-summary.json) identifies every node and message, and the [new JUnit XML](full-regression.xml) retains complete tracebacks. Earlier successful task receipts are historical and are not substituted for this run.

- `STALE_REPORTING_VERIFICATION`: 105 unsuccessful test case(s).

The current signed company reporting generation predates this review and is subject to the existing 24-hour freshness gate. No timestamp, quality rule, assertion, credential or active reporting generation was changed to alter test outcomes. All 104 setup errors and the one failed case show that same refusal. The failed case is `tests.test_cross_department::test_authorized_output_and_chart_have_no_individuals`; its query reaches the unchanged freshness check at `src/company_reporting.py:116`. No separate arithmetic or relocation-path failure was reported by this run. Application initialization is a real import/navigation check of the unchanged app, not an authenticated business-data/browser/visual acceptance pass. No duplicate server was launched.

Initialization command used a temporary external harness with `Streamlit AppTest.from_file(app.py)`, navigated every registered page and collected exceptions. The harness disabled automatic owner login only in its own process. A separate read-only `CompanyService._check` probe checked the existing signed owner state without executing an aggregate query or appending disclosure records.


## Preservation and content verification

All 32 files were SHA-256-identical immediately after relocation. All 13 relocated non-Markdown artifacts remain byte-identical at their final locations. Some migrated Markdown files necessarily have different final hashes because live links and root-qualified documentation paths were rebased; **final byte identity is not claimed for those documents**. The preservation receipt compares narrative content after removing only those recorded destination/path edits and lists the exact affected files. No unrelated narrative changes, historical evidence edits, source-data edits or evidence deletions are permitted.

All original tracked files are accounted for either at their original path or through the migration manifest. The raw status may show deleted old paths and untracked phase files because Git staging/rename recording is left to the owner. Those paired entries represent verified moves, not lost evidence. The same manifest supports manual review before staging.

Mandatory verification generated 36 new ignored files in one `data/pq05_demo/` synthetic-demo directory. They are runtime verification output, excluded by the existing ignore rules and not copied into phase folders or the submission changes. All 7,603 data files that existed before this task retain their original bytes; no signed reporting generation, owner credential or retained disclosure history was modified.

## Git status, hygiene and readiness

File hygiene checked all 42 public changed/created files: no matches to existing private owner-token/key values, no environment/credential/database/cache files copied into the documentation, and no new file over 5 MB. The full JUnit XML is a new 329,222-byte verification artifact. The installed environment and configuration files were retained.

Current branch: **`chore/phase-wise-repository-structure`** (required branch matches: `True`). No staged paths: `True`. Operational diff empty: `True`. `git diff --check` exit: **0**.

```text
 M README.md
 D docs/PQ04_Metric_Data_Availability_Issues.md
 M docs/company_data_remediation.md
 D docs/data_contract_notes.md
 D docs/evidence/pq01_count_summary.png
 D docs/evidence/pq04_b6_manual_checks.xlsx
 D docs/pq03_data_quality.md
 D docs/pq03_rule_decisions.md
 D docs/pq04_governed_metrics.md
 D docs/pq04_m20_targeted_audit.md
 D docs/pq04_manual_verification.md
 D docs/pq04_metric_audit.csv
 D docs/pq05_workforce_dashboard.md
 D docs/pq06_attendance_leave.md
 D docs/pq07_attrition.md
 D docs/pq08_team_productivity.md
 D docs/pq09_payroll_cost.md
 D docs/pq10_budget_vs_actual.md
 D docs/pq10_final_acceptance.md
 D docs/pq11_financial_source_audit.md
 D docs/pq11_profit_loss.md
 D docs/pq12_receivables_cash_flow.md
 D docs/pq14_ai_signals.md
 D docs/pq15_acceptance_plan.md
 M docs/pq15_executive_scorecard.md
 D docs/screenshots/pq05_phase1_acceptance_20261024/browser_checks.json
 D docs/screenshots/pq05_phase1_acceptance_20261024/hiring_to_exit_ratio.png
 D docs/screenshots/pq05_phase1_acceptance_20261024/workforce_date_filtered.png
 D docs/screenshots/pq05_phase1_acceptance_20261024/workforce_department_filtered.png
 D docs/screenshots/pq05_phase1_acceptance_20261024/workforce_desktop.png
 D docs/screenshots/pq05_phase1_acceptance_20261024/workforce_mobile.png
 D docs/screenshots/pq07_attrition_20261027/attrition_desktop.png
 D docs/screenshots/pq07_attrition_20261027/attrition_mobile.png
 D docs/screenshots/pq07_historical_20261027/attrition_desktop.png
 D docs/screenshots/pq07_historical_20261027/attrition_mobile.png
?? docs/repository-restructuring/
?? phase-1/
?? phase-2/
?? phase-3/
```

Changed-file scope: three retained documents updated (root README plus two path-link-only documents), 32 paired relocations, three new phase guides, and this report's six-file verification directory. Phase folders contain 35 files: 32 relocated artifacts plus the three new guides. No Git commit, push, merge, rebase, reset, staging, branch switch/delete or PR operation was performed. The owner handles Git publication manually.

**Readiness: documentation and safe layout are ready for manual review; regression approval remains open because the current suite is not green.** Do not treat this as production readiness or as permission to clear retained quality/privacy restrictions. The link/preservation receipts support the organization change; the actual test result above remains part of the handover.


## Remaining review limitations

Detailed PQ-06 screenshots/XML and most early generated logs exist only in the local ignored `data/logs/` tree; the phase guide explicitly distinguishes these from versioned evidence. No private owner credential, `.env`, host key, virtual environment, Python cache or old private database is copied into phase folders. Existing large inputs/evidence are retained, not newly duplicated. Current application-data freshness, any regression failures and initialization restrictions are reported above without overriding governance or changing code.

Phase 4 is unimplemented. Missing Finance headline reference values, unmatched forecast actuals, official company goals/amber policy, empirical executive usability and production authentication/approval remain the existing documented limitations, not outcomes this restructuring can manufacture.
