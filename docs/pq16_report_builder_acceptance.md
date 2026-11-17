# PQ-16 final completion and acceptance record

Date: 16 November 2026

## Final verdict

**PQ-16 Core COMPLETE.** Both original Core conditions were demonstrated: a documented one-command report build works for supported months, and the README setup script was exercised in a clean temporary project copy through dependency installation, warehouse setup, dashboard HTTP health, and report generation.

The release remains an owner preview. The selected report generation and current latest generation are shown separately, and neither the current governance BLOCK nor missing financial references are hidden or treated as certification.

## Original PQ-16 requirements

- [x] **Monthly report pack with five key sections, tables and charts:** August and September packs each contain Workforce, Payroll, Budget, Profit and Loss, Receivables, Data Quality, Executive Summary and Metadata. Service tables and charts are present (Workforce 5 tables/4 charts; Payroll 3/1; Budget 4/1; Profit and Loss 6/3; Receivables 5/2).
- [x] **One-command generation for a selected supported month:** documented python -m src.monthly_report --month YYYY-MM; August and September generated successfully.
- [x] **Monthly scheduling:** actual Windows task registered and inspected. Its XML is a CalendarTrigger on day 1 for January through December at 08:00 local time.
- [x] **Warehouse/dashboard packaging:** README documents the repository setup helper, pinned dependencies, private reporting data and existing integrated dashboard; no second dashboard or undocumented hosted service is claimed.
- [x] **Clean-machine test:** a clean temporary project copy without the original virtual environment, databases or warehouse artifacts installed dependencies, ran setup, prepared its warehouse, answered dashboard /healthz with HTTP 200 and generated August and September reports.
- [x] **Data Quality worksheet:** includes selected and current-latest generations, gate/counts, check results, exceptions, limitations and the exact Owner preview; not production certified disclaimer.
- [x] **Executive Summary quality:** August and September Excel rendering checked; each summary fits one landscape page without clipped or overlapping content. KPI cards, section table and takeaways are readable.
- [x] **Safe temporary-file and overwrite handling:** unique same-directory temporary output, validation before atomic publication, no-clobber default and cleanup on generation failure are covered by focused tests.
- [x] **Input validation:** month, service output structures, required fields, check schemas/counts and report structure have focused coverage and actionable failures.
- [x] **Unavailable-data handling:** October is blocked with service-by-service coverage and no workbook is created.
- [x] **Test evidence:** 45 focused PQ-16 tests pass. The known full-suite failures were not rerun or modified in this pass; prior evidence and grouping are below.
- [x] **Generated report evidence:** final August and September workbooks and rendered visual evidence are preserved under data/logs/pq16_candidate/.

The authoritative HTML files 00_START_HERE.html, 01_Project_Overview.html and 02_Task_Playbook.html were not present in this checkout (including ignored-file search). The original task pasted by the owner and the available README and acceptance document were used as the requirements source.

## Five PQ-16 corrections and verification

1. **Data Quality worksheet — complete.** The sheet reports the quality result for its selected generation and separately identifies the integrity-verified current latest generation. The workbook selected generation 508b105518df49aa837a0bf9d593ee1c has BLOCK, 13 PASS / 0 FAIL / 0 ERROR / 1 NOT_EVALUATED. Current latest 0aee55ac9cac47c1b3ad0e06fd34f970 has BLOCK, 12 PASS / 1 FAIL / 0 ERROR / 1 NOT_EVALUATED. The latest DQ-C01 result is shown as a June 2026 difference of -18,450.00 across 452 rows. The selected-generation result is not mislabeled as latest.
2. **Executive Summary formatting — complete.** The layout contains reporting dates and cutoff, status, four KPI cards, source-derived notes and a readable service status table. Excel rendering verified one-page landscape output for both months.
3. **Temporary-file safety — complete.** Generation stages in a unique file beside the destination, validates before atomic publication, refuses an existing output unless --overwrite is explicitly supplied, and removes the temporary file on failure.
4. **Input validation — complete.** Invalid month values, unavailable periods, incomplete service bundles, invalid schemas/required columns and malformed quality outputs fail before publication with contextual messages.
5. **Unavailable-data handling — complete.** No missing metric is substituted with zero or fabricated. DQ-C11 remains NOT_EVALUATED where accepted inputs are absent; the governance BLOCK, generation-specific counts and owner-preview disclaimer remain visible. Financial headline tie-out remains blocked because its reference is unavailable.

## Report-generation evidence

Final verification commands from the repository root:

    .venv\Scripts\python.exe -m src.monthly_report --month 2026-08 --generation 508b105518df49aa837a0bf9d593ee1c --no-fixture --output data\logs\pq16_candidate\PulseIQ_Monthly_Report_2026-08-final-accepted-20261116.xlsx
    .venv\Scripts\python.exe -m src.monthly_report --month 2026-09 --generation 508b105518df49aa837a0bf9d593ee1c --output data\logs\pq16_candidate\PulseIQ_Monthly_Report_2026-09-final-accepted-20261116.xlsx
    .venv\Scripts\python.exe -m src.monthly_report --month 2026-10 --generation 508b105518df49aa837a0bf9d593ee1c --no-fixture --output data\logs\pq16_candidate\PulseIQ_Monthly_Report_2026-10-final-acceptance-20261116.xlsx

- August and September both exited successfully. Each workbook was reopened with openpyxl; both contain the expected eight sheets, all five reporting sections, 23 section tables and 11 charts. Selected-generation DQ counts and disclaimer were asserted.
- Data Quality values preserve the reporting cutoff distinctions. Payroll period cutoff and receivables snapshot cutoff are not combined. Receivables remain a September 30 snapshot, not a monthly trend; privacy-suppressed values remain suppressed.
- October exited 1 with 2026-10 is unavailable in Workforce, Payroll, Budget, Profit and Loss, Receivables; coverage ended September 2026 for each service. The requested October output path did not exist after the failure.
- The final repository workbooks are:
  - data/logs/pq16_candidate/PulseIQ_Monthly_Report_2026-08-final-accepted-20261116.xlsx
  - data/logs/pq16_candidate/PulseIQ_Monthly_Report_2026-09-final-accepted-20261116.xlsx
- Final Excel print-render evidence for every worksheet is preserved under data/logs/pq16_candidate/visual_review_final_accepted_20261116/. Each Executive Summary fits one landscape page; Data Quality uses two readable pages with repeated title/header and intact Limitations label/value. Report-section sheets fit one page wide, and charts no longer overlap following report blocks; longer tables continue vertically where needed.

## Scheduler evidence

- PowerShell AST parsing passed for scripts/manage_monthly_report_task.ps1 and scripts/setup_pulseiq.ps1.
- A temporary task was registered, its exported XML and principal inspected, and that temporary task was removed.
- The intended PulseIQ-Monthly-Management-Report task was registered only after confirming the name was free. Read-only inspection confirmed Ready, current user's SID, Limited run level, InteractiveToken, day 1, all twelve monthly selectors, 08:00:00 start boundary, project working directory and the expected run_previous_month_report.ps1 action with the project root. Task Scheduler reports the next run as 1 December 2026 08:00:30 local time.
- The production report action was not manually run. The registering account must be logged on; the task uses the local interactive account and least privilege. Existing unrelated tasks were not changed.
- The implementation uses a Task Scheduler XML CalendarTrigger with ScheduleByMonth; it does not depend on unsupported New-ScheduledTaskTrigger -Monthly. All five modes remain: Register, Inspect, Run, Disable and Unregister. run_previous_month_report.ps1 was not modified.

## Clean-copy package verification

A clean temporary project copy was created at:

    C:\Users\admin\AppData\Local\Temp\pulseiq-pq16-clean-18f0a8095afd40a6a7b742745a5133e6

The copy started without the repository .venv, cached databases or generated warehouse. The pinned requirements installed, the README setup helper completed using the installed Python 3.13 executable via -PythonPath, and setup initialized reporting data and the additive PQ-10 warehouse. The dashboard returned HTTP 200 from /healthz. With the final report builder copied into the clean copy, both August and September generated successfully. Clean-copy workbooks are preserved in that copy's data/logs/pq16_candidate/ as PulseIQ_Monthly_Report_2026-08-clean-accepted-final-20261116.xlsx and PulseIQ_Monthly_Report_2026-09-clean-accepted-final-20261116.xlsx. Temporary-copy outputs are local verification artifacts, not additions to the repository package.

README entry points verified:

    powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup_pulseiq.ps1
    .venv\Scripts\python.exe -m src.local_dashboard
    .venv\Scripts\python.exe -m src.monthly_report --month 2026-09

When the Python launcher is unavailable, setup accepts -PythonPath <python.exe>. The clean test used that documented option because the local py.exe and python.exe app aliases did not launch an interpreter.

## Tests and known full-suite result

Focused command:

    .venv\Scripts\python.exe -m pytest tests/test_report_builder.py tests/test_report_adapter.py tests/test_monthly_report.py -q

Result: **45 passed**. PowerShell AST checks and live Task Scheduler XML/principal inspection also passed. Excel workbook structure, tables, charts, quality values and every worksheet's rendered layout were independently inspected. A focused chart-layout test verifies charts in adjacent report blocks do not overlap. No dedicated setup or scheduler pytest modules exist; clean setup/report/dashboard execution and actual scheduler registration served as their integration checks.

The earlier full repository run remains **1,374 passed, 93 errors, 1 failed** (2,107.26 seconds); it was not rerun in this final pass per the instruction not to revisit unrelated suite failures. The earlier investigation grouped the 93 errors as follows:

- 51 errors from governed service blocks in PQ-09, PQ-11, PQ-12 and PQ-14 while the latest reporting generation was BLOCK.
- 10 PQ-07 errors because reporting_history.fact_attrition_risk was unavailable; no accepted historical input populated that table.
- 32 PQ-10 errors because the signed warehouse artifact's source generation was stale relative to latest; the service surfaced the failed validation as PQ10_WAREHOUSE_NOT_VALIDATED.
- The single failed PQ-13 case was blocked by PQ13_DEPENDENCY_QUALITY_BLOCKED.

These are distinct from the 45 focused passing PQ-16 tests. The recorded baseline from 7 November 2026 was 1,428 passed and did not show these same failure IDs; no baseline business logic or tests were altered here. The full suite was not weakened, skipped or rerun to mask the known blocks. This pass changed only PQ-16/report-builder, scheduler/setup documentation and focused tests; it did not change DQ-C01 or the PQ-07/PQ-09/PQ-10/PQ-11/PQ-12/PQ-14 implementations.

## Exact source changes

- README.md
- docs/pq16_report_builder_acceptance.md
- scripts/manage_monthly_report_task.ps1
- scripts/setup_pulseiq.ps1
- src/monthly_report.py
- src/report_builder.py
- tests/test_monthly_report.py
- tests/test_report_builder.py

run_previous_month_report.ps1, financial source data, DQ-C01 SQL/thresholds and unrelated PQ service logic were not changed. Repository report workbooks, the September service-output fixture and rendered review artifacts are preserved as candidate verification deliverables under data/logs/pq16_candidate/.
