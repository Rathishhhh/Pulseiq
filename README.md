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
|
|-- src/
|   |-- __init__.py
|   |-- contracts.py
|   |-- database.py
|   |-- etl.py
|   |-- validation.py
|   |-- verify.py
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

The DuckDB database uses four logical schemas.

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
| Automated tests | 126 |
| Passed | 126 |
| Failed | 0 |
| Repeatability | Passed |
| Row-count reconciliation | Passed |

The complete suite passed on 20 October 2026, including positive and negative anomaly-validation tests and persisted quarantine checks.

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
| Automated testing | 126 tests passed |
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

## Upcoming Development

The next tasks in the revised PulseIQ Analytics project are:

**PQ-02 - Star-Schema Warehouse**

Build the dimensional warehouse, implement the required keys, handle employee history, and verify fact-to-dimension relationships.

**PQ-03 - Data Quality Gatekeeper**

Implement the official automated data-quality checks and produce a validation report.

**PQ-04 - Governed Metric Layer**

Create reusable SQL views for the 28 official business metrics.

**PQ-05 - Workforce and Headcount Dashboard**

Develop the first workforce analytics dashboard using the governed metric layer.

These tasks will extend the validated data foundation established during PQ-01.

---

## Conclusion

PQ-01 establishes the initial data engineering foundation for PulseIQ Analytics.

The implementation provides repeatable source ingestion, contract validation, quarantine management, row-count reconciliation, execution auditing, and automated verification.

The pipeline processes the official revised project dataset while preserving source data and documenting validation limitations.

This foundation supports further development of the analytical warehouse, governed metrics, data-quality controls, and interactive business dashboards.
