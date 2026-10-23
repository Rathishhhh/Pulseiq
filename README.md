# PulseIQ Analytics

## Project Overview

PulseIQ Analytics is a data analytics solution developed for Zenith Nova Technologies as part of the Fobes Skill Aura Workforce program.

The project aims to build a reliable analytics system that integrates workforce, payroll, finance, attendance, productivity, and AI-generated business data.

The complete solution will include data ingestion, validation, a star-schema warehouse, automated data-quality checks, governed business metrics, interactive dashboards, and reporting capabilities.

This repository follows the revised PulseIQ Analytics project requirements.

### Current Implementation

**Phase 1 - Data Foundations and Governance**

**PQ-01 - ETL Pipeline and Data Contracts**

PQ-01 establishes the data processing foundation by implementing a repeatable Python ETL pipeline using DuckDB.

The pipeline loads the official project datasets, validates contracted fields, separates invalid records, maintains execution logs, and verifies data integrity through automated testing.

The implementation supports the subsequent warehouse, data-quality, metric, and dashboard development tasks.

**PQ-02 - Star-Schema Warehouse**

The warehouse build uses PQ-01 output to create 11 dimensions and 12 facts in DuckDB's `dw` schema, with four identity/reporting projection views. Supplied employee-history keys are preserved. All eligible rows reconcile, task assignee identity is separated from historical-attribution uncertainty, and payroll reporting separates recorded, employee-attributed and unattributed amounts. The clarified PQ-02 warehouse acceptance checks pass; explained source abnormalities remain visible for later investigation and are not presented as resolved business facts.

**PQ-03 - Data Quality Gatekeeper**

PQ-03 implements all 14 official SQL checks, persistent DuckDB quality history, severity-based gates, coordinated loading and guarded aggregate queries. Source-quality failures remain visible alongside successful warehouse engineering. Catalog interpretations, privacy coverage and outstanding certification limits are documented in [PQ-03 data quality](docs/pq03_data_quality.md) and [rule decisions](docs/pq03_rule_decisions.md).

---

## Technology Stack

| Technology | Purpose |
|---|---|
| Python | ETL development and automation |
| pandas | Data processing and validation |
| DuckDB | Local analytical database |
| SQL | Data loading, querying, and validation |
| pytest | Automated testing |
| openpyxl | Excel workbook processing |
| Git | Version control |
| GitHub | Repository management and collaboration |
| VS Code | Development environment |

The project uses Python 3.11 or newer.

The implementation environment uses Python 3.13.5.

Additional technologies, including Streamlit and Plotly, will be introduced in later tasks according to the revised project requirements.

---

## Project Structure

```text
Data Analyst/
|
|-- 03_Data/
|   |-- PulseIQ_Dataset.xlsx
|   |-- csv/
|       |-- Official source CSV files
|
|-- data/
|   |-- pulseiq.duckdb
|   |-- logs/
|
|-- docs/
|   |-- data_contract_notes.md
|   |-- pq02_star_schema.md
|
|-- src/
|   |-- __init__.py
|   |-- contracts.py
|   |-- database.py
|   |-- etl.py
|   |-- validation.py
|   |-- verify.py
|   |-- warehouse_schema.py
|   |-- warehouse.py
|   |-- verify_warehouse.py
|
|-- tests/
|   |-- Automated test files
|
|-- .gitignore
|-- pytest.ini
|-- README.md
|-- requirements.txt
```

### Directory Descriptions

**03_Data/**

Contains the official PulseIQ Analytics project dataset.

The Excel workbook provides the source data and supporting documentation.

The `csv` directory contains the individual CSV exports used by the ETL pipeline.

Original source files remain unchanged during processing.

**src/**

Contains the Python modules responsible for loading, validating, processing, and verifying data.

**tests/**

Contains automated tests for the ETL pipeline, data validation, quarantine handling, reconciliation, and repeatability.

**data/**

Contains the generated DuckDB database and execution outputs.

**data/logs/**

Contains pipeline execution logs, row-count summaries, verification results, and automated test evidence.

**docs/**

Contains required technical documentation, including data contract notes.

---

## PQ-01 - ETL Pipeline and Data Contracts

### Objective

Build a repeatable ETL pipeline that loads the supplied data into DuckDB and validates the applicable columns against their official data contracts.

The pipeline must ensure that:

- Required source files are loaded.
- Contracted fields are validated.
- Invalid records are identified.
- Rejected records are quarantined.
- Rejection reasons are preserved.
- Input and output row counts reconcile.
- Repeated executions do not duplicate current records.
- Automated tests verify expected behavior.
- Processing results remain traceable.

### Source Dataset

The implementation uses:

`03_Data/PulseIQ_Dataset.xlsx`

and the corresponding CSV exports located in:

`03_Data/csv/`

The project dataset contains information related to:

- Employees and departments
- Roles and organizational structure
- Attendance and leave
- Payroll and compensation
- Finance and accounting
- Invoices and payments
- Team productivity
- AI-generated anomalies
- Attrition risk
- Forecasts
- Business targets and reference information

### Source Data Processing

The ETL pipeline processes 29 CSV files.

These consist of:

| Source category | Number of feeds |
|---|---:|
| Fact feeds | 12 |
| Dimension feeds | 11 |
| Target feeds | 2 |
| Governance and reference feeds | 4 |
| **Total** | **29** |

All source files are loaded into the DuckDB raw schema.

Only four feeds have official column-level contracts available in the supplied data:

- `fact_anomaly`
- `fact_attrition_risk`
- `fact_forecast`
- `fact_task`

These four feeds undergo contract-based validation.

The remaining 25 feeds are loaded into the raw schema without additional unsupported column-level validation rules.

Their successful ingestion does not imply that all business-level validation checks have been completed.

Further warehouse and data-quality validation will be implemented in the subsequent tasks.

---

## ETL Architecture

The implementation follows a structured data processing workflow.

```text
Official CSV Sources
        |
        v
Python ETL Pipeline
        |
        v
DuckDB Raw Schema
        |
        v
Data Contract Validation
        |
        +----------------------+
        |                      |
        v                      v
Valid Records           Invalid Records
        |                      |
        v                      v
Clean Schema            Quarantine Schema
        |                      |
        +-----------+----------+
                    |
                    v
              Audit Schema
                    |
                    v
          Reconciliation and Logs
```

### Database Schemas

PQ-01 uses four logical schemas; PQ-02 adds `dw` and PQ-03 adds `dq`.

#### 1. Raw Schema

The raw schema stores the imported source data.

Source values are preserved as text to maintain their original representation.

This includes:

- Leading zeros
- Blank values
- Original identifiers
- Source column values
- Original formatting where preserved in CSV text

The raw layer provides traceability back to the supplied datasets.

#### 2. Clean Schema

The clean schema contains records that successfully pass their applicable data contract checks.

Accepted contracted fields are converted into their required data types.

Only validated contracted feeds are published into this schema during PQ-01.

#### 3. Quarantine Schema

The quarantine schema stores records that fail validation.

It preserves the original record and records the reasons for rejection.

Quarantine information includes:

- Source table
- Source row reference
- Original source values
- Validation failure reasons
- Pipeline run identifier
- Processing timestamp

Records containing multiple validation failures retain the applicable rejection reasons.

#### 4. Audit Schema

The audit schema stores pipeline execution and reconciliation information.

It maintains:

- Pipeline run identifiers
- Execution timestamps
- Processing status
- Source row counts
- Accepted row counts
- Quarantined row counts
- Historical execution records

This provides an audit trail for ETL operations.

---

## Data Contract Validation

The official `data_contracts` worksheet defines the validation requirements.

The pipeline applies documented checks, including:

- Required column validation
- Data type validation
- Nullability checks
- Allowed-value checks
- Numeric range validation
- Date validation
- Format validation
- Uniqueness requirements
- Documented conditional rules
- Available reference integrity checks

Validation rules are based on the supplied official contracts.

The verified anomaly reference mappings and project-specific approved reason-code assumption are documented below. Other unsupported business rules are not introduced.

### Unexpected Columns

When a source feed contains an unexpected column:

1. The original column remains preserved in the raw data.
2. The pipeline records a warning.
3. The unexpected column is excluded from the validated output unless the contract specifies otherwise.

This approach preserves source information while protecting the clean schema from undocumented changes.

### Missing Required Columns

When a contracted source is missing a required column:

1. A schema validation failure is recorded.
2. The original source records are preserved.
3. The affected records are quarantined with appropriate reasons.
4. The feed is not reported as successfully validated.
5. A missing field is not silently manufactured.

---

## Quarantine and Reconciliation

Records that violate applicable data contracts are stored in quarantine.

No input record should disappear silently during processing.

For each processed source:

```text
Rows In = Rows Passed + Rows Quarantined
```

This equation is checked automatically.

If the counts do not reconcile, the pipeline reports a failure.

### Final PQ-01 Processing Results

The verified processing summary is:

| Metric | Record count |
|---|---:|
| Total input records | 62,770 |
| Accepted records | 62,320 |
| Quarantined records | 450 |
| Unaccounted records | 0 |

The accepted total includes 32,995 records from uncontracted feeds that passed raw ingestion only.

The remaining 29,325 accepted records belong to contracted feeds that passed the implemented validation checks.

### Contracted Feed Results

| Feed | Input | Accepted | Quarantined |
|---|---:|---:|---:|
| fact_anomaly | 405 | 405 | 0 |
| fact_attrition_risk | 430 | 0 | 430 |
| fact_forecast | 72 | 72 | 0 |
| fact_task | 28,868 | 28,848 | 20 |

The remaining 25 feeds contain 32,995 records, all accepted for raw ingestion.

### Identified Validation Failures

**Attrition Risk**

The `fact_attrition_risk` dataset contains two prediction dates:

- 425 records dated 2026-09-30
- 5 records dated 2026-03-31

The official contract requires a single prediction date for the batch.

Because the supplied data does not identify an authoritative date, all 430 records are quarantined with an explicit batch-validation reason.

**Task Completion Validation**

The `fact_task` dataset contains 20 rejected records:

- 12 records have completion dates earlier than their start dates.
- 8 records marked Done have missing completion dates.

These records remain available in quarantine with their rejection reasons.

---

## Pipeline Repeatability

The ETL pipeline is designed to support repeated execution against the same source dataset.

Current raw, clean, and quarantine tables are refreshed consistently.

Historical audit records are retained separately.

The pipeline uses transactional publication to prevent incomplete operational updates from replacing valid current-state tables.

### Repeatability Verification

Two consecutive ETL executions were completed.

Verification compared:

- Raw table counts
- Clean table counts
- Quarantine table counts
- Current-state table contents
- Source file fingerprints
- Relevant validation results

The verification reported matching current-state contents across 62 tables.

Repeated execution did not introduce duplicate current-state records.

---

## Environment Setup

### Prerequisites

Install:

- Python 3.11 or newer
- Git
- VS Code or another suitable code editor

### Step 1 - Open the Project Directory

Open PowerShell in the project root.

```powershell
cd "E:\Fobes skill\Data Analyst"
```

### Step 2 - Create a Virtual Environment

```powershell
python -m venv .venv
```

### Step 3 - Install Dependencies

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

The required Python packages are installed into the project-local virtual environment.

### Step 4 - Run the ETL Pipeline

```powershell
.\.venv\Scripts\python.exe -m src.etl
```

This command performs the required loading and validation workflow.

The generated DuckDB database is stored at:

`data/pulseiq.duckdb`

### Step 5 - Run Automated Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Each test run uses a fresh system temporary directory, which is cleaned up after the run. Pytest's optional disk cache is disabled to avoid shared-folder permission conflicts. Existing protected `data/test_tmp` and `.pytest_cache` folders can remain untouched; administrator privileges are not required.

### Step 6 - Run Full Verification

```powershell
.\.venv\Scripts\python.exe -m src.verify
```

The verification process checks the supplied data, pipeline consistency, and repeatability.

---

## Automated Testing

Automated testing is implemented using pytest.

The test suite covers:

- Source loading
- Required columns
- Data types
- Nullable constraints
- Allowed values
- Quarantine behavior
- Rejection reasons
- Row-count reconciliation
- Unexpected columns
- Missing columns
- Empty source handling
- Repeatability
- Multiple validation failures
- Invalid record handling
- Anomaly attendance and payroll references, including missing and duplicate IDs
- Referenced employee and calendar-month consistency
- Explicit anomaly reason-code membership

### Test Results

| Test metric | Result |
|---|---|
| PQ-01 regression tests | 126 |
| PQ-02 warehouse tests | 43 |
| Automated tests | 169 |
| Passed | 169 |
| Failed | 0 |
| Repeatability | Passed |
| Row-count reconciliation | Passed |

The complete suite passed twice on 20 October 2026: 169 passed, zero failed, skipped, errors, or warnings in each run. This includes all 126 existing PQ-01 tests and 43 warehouse tests.

---

## Verification Evidence

The project maintains execution evidence under:

`data/logs/`

Important generated evidence includes:

| File | Purpose |
|---|---|
| row_count_summary.csv | Source, accepted, and quarantined record counts |
| pq01_verification.json | Full verification results |
| pytest.log | Automated test execution output |
| pytest_results.xml | Machine-readable test results |
| verification.log | Repeatability verification output |
| etl run logs | Individual pipeline execution details |

The official PQ-01 evidence requirements also include:

- Screenshot of the ETL count summary
- Data contract notes for three tables

The three-table documentation is available in:

`docs/data_contract_notes.md`

The required screenshot should be captured from an actual execution summary and retained with the Phase 1 evidence.

---

## Documented Limitations

### 1. Anomaly Reference Validation

The `fact_anomaly` contract references:

- `attendance_monthly_features`
- `payroll_monthly_features`

These feature datasets are not supplied. Their record references can be checked against the supplied attendance and payroll facts using independently verified relationships.

Workbook and CSV inspection on 20 October 2026 confirmed:

| Anomaly source | Reference rule | Matches |
|---|---|---:|
| attendance_monthly_features | Map `AF-xxxxx` to `FA-xxxxx` in `fact_attendance_monthly.attendance_fact_id` | 221/221 |
| payroll_monthly_features | Match `PI-` identifiers directly to `fact_payroll.payroll_item_id` | 184/184 |

All 405 referenced employee IDs and calendar months match. The 7,343 attendance IDs and 7,344 payroll IDs are unique and nonblank. The four inspected workbook sheets agree with their CSV exports.

The mapping changes only the lookup key. Original `record_id` values remain unchanged in raw, clean, and quarantine outputs.

Missing references, invalid prefixes, duplicate reference IDs, employee mismatches, and month mismatches are rejected with explicit reasons. Even identical duplicate reference rows are ambiguous. Missing reference tables or required reference columns fail the run and retain the previous snapshot.

The anomaly `period` must be a valid month-start or month-end date and share the year and month of the referenced `period_end_date`. Referenced employee IDs and period dates must be present and valid. This allows month-start anomaly periods to match month-end facts without changing source dates.

These checks validate supplied fact references; they do not reconstruct or certify the unavailable model feature datasets.

### 2. Project-Approved Reason-Code List

The assessment accepted the exact 11 reason codes in the supplied anomaly dataset as the working allowed-value list. Workbook and CSV inspection independently confirmed those values.

The pipeline enforces a fixed, explicit membership list. Unknown values fail validation; blanks fail nullability. Values are not trimmed or case-normalized, and new incoming values cannot expand the list automatically.

This is a project-specific approved validation assumption dated 20 October 2026, rather than an officially published company-wide code list. The exact values are listed in [Data Contract Notes](docs/data_contract_notes.md#42-project-approved-reason-code-list).

The anomaly feed now reports `VALIDATED` for the implemented checks under these documented assumptions. All 405 supplied rows pass; none are quarantined.

### 3. Model Version Format

The anomaly dataset contains model labels such as:

- `iforest-attendance-0.1`
- `iforest-payroll-0.1`

These labels differ from the standard three-part semantic-version format.

The two supplied labels are accepted as documented exceptions.

Other model labels continue to be evaluated against the implemented version requirements.

### 4. Excel and CSV Differences

The source comparison identified 52 existing value differences between the Excel workbook and corresponding CSV exports.

These include:

- 42 account-parent identifiers represented differently as text.
- 10 values represented as `n/a` in Excel and blank in CSV.

Original source files remain unchanged.

The discrepancies are recorded in the verification evidence.

### 5. Validation Scope

PQ-01 performs contract-based validation for the four officially contracted feeds.

The remaining feeds are loaded into the raw schema.

Additional data-quality checks, warehouse relationships, and governed metrics are addressed in subsequent project tasks.

---

## PQ-01 Completion Summary

| Requirement | Status |
|---|---|
| Source data ingestion | Completed |
| DuckDB raw data loading | Completed |
| Contract-based validation | Implemented with documented limitations |
| Quarantine handling | Completed |
| Rejection reasons | Completed |
| Row-count reconciliation | Passed |
| Single-command execution | Completed |
| Repeatability | Passed |
| Automated testing | All 126 PQ-01 regression tests passed within the 169-test suite |
| Three-table contract documentation | Completed |
| Execution logs | Generated |
| Anomaly reference validation | Passed against verified supplied attendance/payroll facts |
| Reason-code membership validation | Passed using the project-approved 11-code list |

### Pipeline Status

`SUCCESS_WITH_WARNINGS`

The ETL implementation and automated verification are operational.

Warnings retain the project-approved reason-code assumption, existing model-label exceptions, unexpected source columns, and raw-only ingestion for uncontracted feeds. The 52 existing workbook/CSV value differences and 450 quarantined rows remain documented.

The feature datasets remain unavailable, but reference and reason-code checks are implemented against the verified supplied facts and the approved working list.

The pipeline can support continued development with these assumptions and scope limits recorded.

---

## PQ-02 - Star-Schema Warehouse

### Architecture and Build Command

PQ-02 adds an isolated `dw` schema to `data/pulseiq.duckdb`. It reads the existing PQ-01 `raw`, `clean`, `quarantine`, and audit tables. It does not reload production PQ-01 data, change its quarantine decisions, or overwrite its evidence.

Build the warehouse from PowerShell:

```powershell
.\.venv\Scripts\python.exe -m src.warehouse
```

The build requires a successful, reconciled PQ-01 snapshot. Contracted feeds use accepted `clean` identities, with extra source fields recovered from raw by a checked one-to-one identity join. Previously uncontracted feeds use successfully ingested rows, excluding any PQ-01 quarantine records. These inputs remain ingestion-only rather than contract-validated.

Every table has a physical primary key. Foreign-key references and join cardinalities are checked in SQL during the build. Foreign keys are logical build checks rather than physical DuckDB constraints, so all 23 tables can be atomically replaced together. Only the warehouse builder should write these tables. Rebuild PQ-02 after refreshing PQ-01.

Duplicates, fan-out joins, unsafe attribution, invalid types, inconsistent source snapshots, or row-count discrepancies fail the build and roll back all warehouse changes. Historical warehouse audit runs are appended separately in `audit.warehouse_runs`.

The default build retains independently explained reference gaps that can be represented safely and reports `BUILT_WITH_SOURCE_ISSUES`. PQ-02 acceptance checks require reconciliation, explained orphans, safe attribution and joins; disclosed source abnormalities do not alone make these checks fail. `completion_criteria_met` reports those warehouse criteria separately from source business quality. Any unexplained or unsafe relationship/date diagnostic blocks the transaction and preserves the previous warehouse. To block publication even for explained source reference or history issues:

```powershell
.\.venv\Scripts\python.exe -m src.warehouse --strict
```

Strict mode returns a failure and retains the prior warehouse. Both modes preserve original source records and keys; neither manufactures dimension members or silently drops facts.

### Dimensions and Employee History

| Dimension | Rows | Primary key |
|---|---:|---|
| dim_account | 47 | account_code |
| dim_client | 28 | client_id |
| dim_date | 2,647 | date_key |
| dim_department | 11 | department_id |
| dim_employee | 1,606 | employee_key |
| dim_leave_type | 6 | leave_type_code |
| dim_location | 9 | work_location |
| dim_role | 58 | role_id |
| dim_sprint | 38 | sprint_id |
| dim_team | 16 | team_id |
| dim_vendor | 30 | vendor_id |

`dim_employee` retains all 1,606 supplied SCD Type 2 versions for 745 people, including inclusive `valid_from` and `valid_to` dates. Existing employee keys are reused rather than regenerated or collapsed to current records. Payroll, attendance, leave, and accepted risk rows retain their supplied version keys. Anomalies inherit their employee key through the verified attendance/payroll record reference.

The official task join map uses `team_id`, `sprint_id`, and `assignee_employee_id`; creation date is not an assignment-effective date. The warehouse verifies task assignee identity through `dw.employee_identity`, a distinct projection of the 745 real supplied employee identities with no historical department attributes. All 28,848 eligible tasks retain their original identities and source values. No assignment-effective date or employee version is supplied, so every task has `employee_key=NULL` and `_wh_history_attribution_status=UNRESOLVED_ASSIGNMENT_DATE`. `_wh_assignee_identity_status=VERIFIED` is independent of this historical uncertainty. No creation/start/due/completion date or current employee version is substituted. Direct joins to the nonunique SCD `employee_id` are not supported.

Actual payroll history for EMP-0194 retains key 100651 / department D03 in January 2026 and key 100652 / department D02 in March 2026. Automated tests also demonstrate a synthetic June Sales / July Support transfer using unchanged surrogate keys in an isolated test database.

### Fact Reconciliation

| Fact | Source rows | PQ-01 eligible rows | Warehouse rows | Difference |
|---|---:|---:|---:|---:|
| fact_anomaly | 405 | 405 | 405 | 0 |
| fact_attendance_monthly | 7,343 | 7,343 | 7,343 | 0 |
| fact_attrition_risk | 430 | 0 | 0 | 0 |
| fact_expense | 501 | 501 | 501 | 0 |
| fact_forecast | 72 | 72 | 72 | 0 |
| fact_headcount_monthly | 891 | 891 | 891 | 0 |
| fact_invoice | 743 | 743 | 743 | 0 |
| fact_invoice_payment | 709 | 709 | 709 | 0 |
| fact_leave | 3,441 | 3,441 | 3,441 | 0 |
| fact_ledger | 6,784 | 6,784 | 6,784 | 0 |
| fact_payroll | 7,344 | 7,344 | 7,344 | 0 |
| fact_task | 28,868 | 28,848 | 28,848 | 0 |

The accepted risk table is intentionally empty. None of the 430 rejected risk rows or 20 rejected tasks are reintroduced. Source identifiers define the primary keys, with `(date_key, department_id)` defining the headcount grain. Differently identified source records are retained even when their business attributes resemble another record; broader business-quality checks remain outside PQ-02.

### Relationships and Remaining Source Issues

The implemented grains and key definitions are in `src/warehouse_schema.py`. The [Mermaid ER diagram](docs/pq02_star_schema.md) shows all 23 tables and the implemented relationships.

Checks cover employee, department, role, location, calendar, leave type, account, client, vendor, team, and sprint references. Payment client/account keys come from the unique referenced invoice. Account hierarchy lookups normalize integral `.0` representations in a separate lookup column while retaining the original `parent_code`.

Forecast department `ALL` is an approved aggregate scope, not a dummy dimension. Blank ledger cost centres are optional. These cases are counted separately from prohibited nulls and orphans.

| Unresolved relationship | Expected reference | Rows | Origin and reporting impact |
|---|---|---:|---|
| fact_payroll.employee_key | dim_employee.employee_key | 2 | Genuine source missing references: PI-X0003 / EMP-9001 and PI-X0004 / EMP-9002 use key -1; neither employee identity nor key exists. Payroll totals retain the rows, but employee/history joins cannot attribute them. |

The two genuine payroll reference gaps have individual evidence, origin, expected reference, reason and reporting treatment. Exact searches across all 29 permitted source exports find EMP-9001 and EMP-9002 only in their payroll rows. The official task assignee identity check has zero orphans across all 28,848 accepted tasks. The 313 creation-before-hire comparisons are informational; they do not make tasks invalid or orphaned. The former creation-date attribution rule is removed, including its unsupported assignments on the other 28,535 tasks. Historical department attribution remains explicitly unknown for all tasks until assignment-effective evidence is supplied.

Payroll reporting has three explicit treatments:

| Reporting view | Rows | Use |
|---|---:|---|
| `dw.payroll_all_recorded` | 7,344 | All original payroll records and amounts, including unresolved references. Source department labels are not proof of employee attribution. |
| `dw.payroll_employee_attributed` | 7,342 | Verified employee-version references and matching identities, departments and roles. Use `_wh_attributed_employee_id` and `_wh_attributed_department_id` for attributed totals. |
| `dw.payroll_unattributed` | 2 | EMP-9001/EMP-9002 requiring investigation. Original values remain; all `_wh_attributed_*` fields are NULL. |

The two subsets form an exact, disjoint partition of all recorded payroll. Gross pay, deductions, net pay and employer cost reconcile exactly across the split. Verified employee references do not certify employment at month end: the 82 existing termination-month payroll warnings remain visible. These are targeted PQ-02 reporting treatments, not the PQ-04 metric layer.

The 36 forecast calendar gaps were legitimate January-March 2027 month ends beyond the source calendar. The warehouse now appends 90 contiguous dates through 2027-03-31, using the documented calendar and Indian fiscal-year rules. All 2,557 original calendar rows remain unchanged; the warehouse has 2,647 dates and all 72 forecasts join the calendar. `_wh_date_origin` and `_wh_date_derivation` identify source versus derived dates. Future company holidays are unknown: `is_holiday` is NULL for all 90 derived dates, weekday `is_working_day` is NULL for 64 dates, and weekend working-day flags are N. Reconciliation explicitly counts derived rows separately from PQ-01 eligible rows.

The independent investigation compares the official README join map, dictionary date-role descriptions, and all workbook/CSV values in `dim_employee`, `dim_date`, `fact_payroll`, `fact_forecast`, `fact_task`, and `fact_leave`. Its results must match the exact reported unresolved record identities and leave-date conflict roles. Original source calendar gaps remain recorded separately from warehouse orphans. Every original field of every retained source row is compared with its warehouse value. Zero unexplained orphans and zero unsafe diagnostics are required for publication. Explained gaps remain unresolved; missing matches are not removed by inner joins.

Every warehouse fact exposes `_wh_reference_status` and `_wh_reference_issues`. Status is `RESOLVED`, `UNRESOLVED_EXPLAINED`, or `RESOLVED_WITH_SOURCE_WARNING`; the JSON payload records the affected keys, source evidence, origin, impact, and handling. Reporting must retain or explicitly disclose unresolved/warning groups instead of silently dropping them in dimension joins.

Additional history diagnostics retain one overlapping interval pair for EMP-0001, 82 payroll and 81 attendance records whose month end follows a termination earlier in the same month, and four attendance records beyond their employee's termination month. Supplied keys and history are preserved. These diagnostics do not implement the PQ-03 quality-check catalog or alter source facts.

Twelve date-role checks also identify two source leave records, `LR-000025` and `LR-002286`, whose date fields are reversed relative to their supplied start/end date keys. The official join map and dictionary confirm the implementation uses the correct start/end roles and YYYYMMDD encoding. They do not establish precedence between contradictory source dates and keys. Encoding the reversed date fields into new keys would still leave start after end, so no derived replacement keys are asserted as authoritative. Workbook and CSV contain the same contradiction. These are four date-role conflicts affecting two rows, not extra missing-reference orphans. The official key-based calendar links, both original date fields, and both original keys remain intact with explicit row warnings; date-field and dimension-key reporting must expose the conflict. No dates or keys are repaired by inference.

PQ-02 acceptance distinguishes a working warehouse from clean source business data. It requires dimensional structure, preserved history, relationship checks, exact reconciliation, explained orphans and an accurate ER diagram. The implemented checks reject unsafe attribution and retain explained source exceptions. Missing payroll employees, contradictory leave dates, supplied history warnings and unknown task assignment dates remain disclosed source facts or attribution uncertainty. They are not hidden warehouse implementation defects. PQ-03 owns the 14 formal quality checks and planted-data investigation; no validation vault or answer key is accessed. Future holiday-based analysis also remains limited by the missing company schedule.

### Verification and Evidence

Run independent warehouse verification:

```powershell
.\.venv\Scripts\python.exe -m src.verify_warehouse
.\.venv\Scripts\python.exe -m pytest -q
git diff --check
```

Warehouse verification builds twice, compares deterministic fingerprints across all 23 tables and four views, checks reconciliation, reporting partitions and join cardinality, confirms PQ-01 current tables and existing evidence are unchanged, verifies official source-file fingerprints, checks the ER diagram, and executes PQ-01 in a disposable database. It reports warehouse acceptance separately from source business quality.

Evidence is written only under `data/logs/pq02/`: timestamped `build_*.json` reports, `verification.json`, `orphan_check_summary.csv`, `reconciliation_summary.csv`, `payroll_attribution_summary.csv`, and `task_attribution_summary.csv`. Each build report records grains, primary keys, validation scope, counts, relationship checks, every orphan and its explanation, date-role conflicts, employee-history uncertainty/warnings, reporting partitions, acceptance checks and fingerprints. Verification includes the independent workbook/CSV investigation. Existing PQ-01 evidence is preserved.

Verification on 20 October 2026 passed the clarified PQ-02 warehouse acceptance checks and matched both builds across all 23 tables and four views: 4,496 physical dimension rows (including 90 explicitly derived calendar dates) and 57,081 fact rows, with zero reconciliation differences, unsafe dimension attribution, or fan-out joins across 45 relationship checks. All eligible source identities matched, and 297 original columns across the 23 tables had zero changed source rows. Timestamp preservation comparisons explicitly use UTC, consistent with PQ-01, including on hosts whose local timezone differs. Official source files, all 62 PQ-01 current tables, and existing PQ-01 evidence remained unchanged. A separate temporary PQ-01 execution reproduced 62,770 input, 62,320 accepted, and 450 quarantined rows.

The independent workbook/CSV investigation reproduced both remaining payroll orphans exactly and recorded the 36 original forecast calendar gaps separately as resolved warehouse relationships. The 313 task creation-date comparisons are informational rather than invalid records or orphans. Publication recorded zero unexplained orphans and zero unsafe diagnostics. All 57,081 eligible fact rows remain: 56,910 have resolved required references, two have explained unresolved references, and 169 have explicit source warnings, including the two leave-date conflicts. All 28,848 task rows separately expose unresolved assignment-effective history; resolved identity does not imply a known historical department. Payroll partitions reconcile 7,344 recorded rows into 7,342 employee-attributed and two unattributed rows, with exact equality of the reported monetary totals.

Both complete pytest runs passed all 169 tests (126 PQ-01 and 43 PQ-02): 232.13 seconds and 231.87 seconds, with no failures, skips, errors, or warnings. The tests cover preserved employee history, safe task identity joins without inferred assignment dates, creation-before-hire treatment, missing-assignee rejection, payroll employee/department exclusion and exact financial partitioning, unsafe-view rollback, keys, types, source warnings, independent investigation, incorrect date-key rejection, forecast calendar extension, ISO weeks, leap years, fiscal boundaries, unknown holiday flags, empty tables, source preservation under a non-UTC session timezone, deterministic rebuilds, and transactional rollback. Machine-readable results are in `data/logs/pq02/pytest_run_1.xml` and `pytest_run_2.xml`.

---

## PQ-03 - Data Quality Gatekeeper

The SQL suite lives under `sql/dq/`; `src.dq` records PASS, FAIL, ERROR and
NOT_EVALUATED separately. `dq.dq_runs`, `dq.dq_results`, `dq.dq_violations` and
`dq.dq_check_versions` retain execution history. General summaries contain counts
and remediation guidance; detailed source identifiers and monetary evidence
remain in the privileged database tables.

```powershell
# Evaluate the current snapshot without reloading PQ-01/PQ-02.
.\.venv\Scripts\python.exe -m src.dq --batch-date 2026-09-30
# Coordinated execution for subsequent loads.
.\.venv\Scripts\python.exe -m src.pipeline --batch-date 2026-09-30
# Verify execution, retries, audit integrity and upstream preservation.
.\.venv\Scripts\python.exe -m src.verify_dq --batch-date 2026-09-30
```

Use the actual declared batch date. A blocked quality command exits 1 after
saving evidence; it does not alter facts to force PASS. Verification reports
engineering success separately from business-quality results. Daily, hourly,
query-time and explicit historical replay modes are documented in
[the operating guide](docs/pq03_data_quality.md). No unattended schedule is active.

Minimum-group enforcement currently protects only the registered M09/M22
application adapters. PQ-04 must integrate other metrics and reporting surfaces;
future dashboards and direct database access are not claimed protected.
The subsequent official-validation request authorized only
`unlock_PQ-03_dq_known_issues.csv`. After the user supplied its location, all 11
official issues were reconciled to exact records in both original and current
persisted results. The CSV was used only as validation data. See
[rule decisions](docs/pq03_rule_decisions.md) for the investigation and outstanding
owner confirmations. No unrelated answer key was opened.

Verification on 21 October 2026 passed all 325 regression tests (169 existing
and 156 PQ-03), with zero failures, errors or skips. Independent execution,
persistence, retry and preservation checks passed. The reference data-quality
result was 2 PASS and 12 FAIL, with no ERROR or NOT_EVALUATED results; the quality
gate correctly remains BLOCK. Original source hashes, PQ-01 current tables,
warehouse contents and earlier evidence were preserved. Detailed results and
local evidence paths are in the [PQ-03 operating guide](docs/pq03_data_quality.md).

Subsequent investigation verified the duplicate financial impact, isolated the
June INR 18,450 ledger excess and explained all four additional mismatched
months. C11's 410 findings comprise five stale predictions and 405 operationally
stale anomaly scores. No implementation correction was established. Current
operational outcomes are 1 PASS and 13 FAIL because C13 has since crossed the
24-hour freshness boundary; earlier results and clocks remain preserved.
Official reconciliation is complete: **11 EXACT_MATCH**, with no established
false negative or implementation defect. Additional valid findings remain
visible. The recommendation is **READY FOR COMMIT** for manual review; the
business-quality gate remains **BLOCK**. No Git publication action was performed.
Restricted exact-record evidence is preserved in
`data/logs/pq03/official_reconciliation_20261021T081023.json` and `.md`;
the earlier provisional investigation was retained unchanged.
Targeted revalidation passed 156 tests and the complete regression passed all 325
tests again, with zero failures, errors or skips. Independent execution and
pre-existing audit-history preservation checks also passed.

---

## PQ-04 B1-B6 - Governed Metric Layer and Acceptance Preparation

Stages B1/B2 add validated official metadata for all 28 metrics and fifteen
internal DuckDB views for M01-M15. Headcount, hires and exits use effective employee
history and reconcile to the supplied department-month counters. Attrition
calculations preserve exact components, use the official denominators and
explicitly identify incomplete rolling windows, missing inputs and zero
denominators. B2 adds exact payroll/LOP sums, recorded versus attributed payroll
reconciliation, distinct-employee cost and aggregate-component payroll and
attendance rates. B3 adds finance/receivables views M16-M21: ledger revenue,
net profit, margin, ledger payroll share, DSO and snapshot overdue balances.
The targeted M20 correction uses documented invoice/AR journals to establish
GST-inclusive credit sales. M20 is IMPLEMENTED; its official result remains
unavailable because the preserved negative balance is invalid. M21 supports only
the documented 30 September 2026 snapshot and blocks unsafe client cells,
including the preserved negative INR 100 balance. B4 adds M22-M28 task
completion, on-time delivery, velocity, cycle time, supplied anomaly flag share,
accepted high-risk share and headcount forecast MAPE. Task metrics remain
provisional sample-feed results; anomaly shares have unverified scored-population
coverage. Risk predictions remain unavailable because all 430 source predictions
are quarantined. Forecast MAPE remains unavailable because future forecast months
have no actual headcount. No missing results or approvals are invented.
The ambiguous paid-employee
cohort remains explicitly unapproved; no positive-pay filter is invented.

Deployment is transactional and restricted to explicitly selected disposable
database copies. The main persisted database is protected. Existing ETL,
warehouse and quality checks remain intact. B5 adds trusted caller authorization,
signed full-quality provenance, freshness/integrity validation and fixed reporting
products with contributor protection. The legacy M09/M22 query adapter refuses
access on metric-enabled databases. The official full business-quality gate
remains BLOCK and certified official reporting remains unavailable.

The deployment/verifier CLI defaults to B4; Python callers explicitly select
`stage='B4'` (or B2/B3) to extend the retained B1 API default. All deployment uses copies.
See [the metric operating guide](docs/pq04_governed_metrics.md) for catalog fields,
source mappings, commands, verification and remaining stages.

### Historical stage verification (B3-B6)

The following counts describe the recorded stage runs, not new results from this documentation update.

B3 verification passed all 530 regression tests, including 59 B3 tests, and
matched 35,858 independent calculation results. Official sources, the main
database, prior evidence and quality history were preserved in that run.
Finance calculations retain exact monetary components and the documented
receivables snapshot; source defects keep official reporting blocked.

B4's dedicated suite passed 72 tests, the combined B1-B4 suite passed 277,
and all 602 repository tests passed with zero failures, errors or skips.
Independent verification matched 38,386 results across M01-M28; all 15 final
preservation checks passed. Separately labeled controlled fixtures verify
all seven B4 formulas, including unavailable real-data risk and forecast cases.
Reporting remains BLOCKED_B4. The [operating guide](docs/pq04_governed_metrics.md)
records source limits, percentage conventions, evaluation scopes and evidence.

B5 final verification passed 133 dedicated tests, 410 combined B1-B5 tests and
all 735 repository tests, with zero failures, errors or skips. The completed
dedicated run was recovered and hash-validated; interrupted broader runs were
completed separately. Refreshed independent verification matched 38,386 official
copy and 92 synthetic results; both governance oracles and all 26 preservation
checks passed. Official quality remains BLOCK and no official release approval
exists. B5 uses trusted caller authorization, signed full-quality provenance
and fixed reporting products with minimum-group and inference protection.
B6 final audit verified 277 metric tests, 133 governance tests and all 735
repository tests, with zero failures, errors or skips. Power-interruption
recovery found complete XML, exit code 0 and matching implementation hashes;
no duplicate regression run was needed at B6 recovery. At that audit, M20 was
partial and the five owner checks were pending. The later M20 audit completed
its implementation; its official data result remains unavailable. All five owner
checks were subsequently completed on 2026-10-23 using synthetic verification
data. The all-28 official numeric-data outcome remains incomplete.
B6 reviewed all 28 metrics, privacy controls and preservation. The
[28-metric audit](docs/pq04_metric_audit.csv),
[manual worksheets](docs/pq04_manual_verification.md) and
[Excel workbook](docs/evidence/pq04_b6_manual_checks.xlsx) retain the SQL review
and synthetic calculation evidence.
The verdict is READY WITH DOCUMENTED LIMITATIONS; official reporting remains
blocked. The five manual checks are complete; broader acceptance and Git review
remain. PQ-05 has not been implemented.

---

## Targeted M20 correction

The [M20 audit and correction](docs/pq04_m20_targeted_audit.md) supersedes the
historical B3-B6 partial label. The official invoice journal links establish
credit sales for the supported 30 September 2026 snapshot. All 28 metric
definitions remain intact. The negative balance and full PQ-03 BLOCK continue
to prevent official DSO and certified reporting. M20 implementation is completed;
its official data result is unavailable. The official gate remains **BLOCK
(1 PASS / 13 FAIL)**, with all documented limitations intact.

The final M20 audit recorded 20 targeted, 70 finance, 23 authorization and 751
repository tests passing. These are recorded engineering results from that audit;
no test suite was rerun for this documentation update. Historical B6 reports and
JSON remain unchanged. The synthetic workbook now records all five owner checks
as completed on **2026-10-23**; see the [manual verification record](docs/pq04_manual_verification.md).

## Upcoming Development

The next tasks in the revised PulseIQ Analytics project are:

**PQ-04 - Governed Metric Layer**

The B6 engineering audit is complete with documented limitations. All five owner
calculator checks were completed on 2026-10-23 using synthetic verification data.
Remaining acceptance work is to review unresolved business/source limitations,
the proposed cleanup and the full uncommitted scope before any human-controlled
Git submission.
M20 is implemented with official data unavailable; official M27/M28 numeric results remain unavailable. The full
official quality gate remains BLOCK and no official publication is authorized.
Broader dashboard scopes and production hosting controls need separate review.
PQ-05 has not been implemented.

**PQ-05 - Workforce and Headcount Dashboard**

Develop the first workforce analytics dashboard using the governed metric layer.

These tasks will extend the validated data foundation established during PQ-01.

---

## Conclusion

PQ-01 establishes the initial data engineering foundation for PulseIQ Analytics.

The implementation provides repeatable source ingestion, contract validation, quarantine management, row-count reconciliation, execution auditing, and automated verification.

The pipeline processes the official revised project dataset while preserving source data and documenting validation limitations.

This foundation supports further development of the analytical warehouse, governed metrics, data-quality controls, and interactive business dashboards.
