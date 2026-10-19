# PulseIQ Analytics - PQ-01

Repeatable Python/DuckDB ingestion and data-contract validation for the fictional
Zenith Nova Technologies dataset in the Fobes Skill Aura Workforce program.
This implementation covers **PQ-01 only**: raw loading, contract checks,
quarantine, reconciliation, execution logs and automated verification.

## Run locally

Use Python 3.11 or newer. From `E:\Fobes skill\Data Analyst` in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m src.etl
```

The environment in this workspace uses Python 3.13.5. If `python` is unavailable
on PATH, use the installed interpreter's full path for the first command.
Environment activation is unnecessary. Dependencies install into `.venv` only.
The requirements use the official starter's DuckDB/pandas/openpyxl baseline,
add pytest and the DuckDB timezone dependency pytz, and defer the starter's
dashboard, reporting and API packages to their applicable later tasks.

The ETL command works from the project root, loads all 29 required CSVs and writes
`data/pulseiq.duckdb`. A run takes approximately a few seconds on this workspace;
the workbook comparison in full verification takes longer. Source files must
remain stable during execution. Avoid concurrent writers to the DuckDB file.

## Data flow and implementation

```text
03_Data/csv/ (29 explicitly listed feeds) ──> raw (all original fields as VARCHAR)
                                                   │
03_Data/PulseIQ_Dataset.xlsx: data_contracts ──> contract validation
                                                   ├──> clean (4 typed feeds)
                                                   ├──> quarantine (original values + all reasons)
                                                   └──> audit + data/logs (counts and run status)
```

- `src/contracts.py`: source manifest, authoritative workbook contract reader,
  exported-contract agreement and `top_reason_1..3` expansion.
- `src/validation.py`: strict CSV loading, types, nullability, enums, uniqueness,
  formats, ranges, documented dates/conditions and contract reference checks.
- `src/database.py`: quoted SQL identifiers, typed output, raw/quarantine storage
  and persisted-count reconciliation.
- `src/etl.py`: command-line entry point, transactional publication and logs.
- `src/verify.py`: workbook/CSV inspection, two real ETL executions, table
  fingerprints, source hashes and evidence generation.
- `tests/`: isolated synthetic fixtures, validation/integration/failure tests and
  repeatability tests. `pytest.ini` places temporary test files inside the project.
- `docs/data_contract_notes.md`: contracts for three tables and documented policies.

All 12 fact feeds, 11 dimension feeds, two target feeds and four governance/reference
CSVs are loaded. The fixed manifest excludes answer keys. Loading dimension exports
provides raw reference values for explicitly contracted lookups; no star-schema
warehouse, SCD reconstruction, quality-check suite or metric views are built here.

Only four feeds have official column contracts: `fact_anomaly`,
`fact_attrition_risk`, `fact_forecast` and `fact_task`. The 42 contract rows expand
to 44 physical columns. All other feeds are `LOADED_NO_CONTRACT` and stay in raw;
their passed count means successful ingestion, **not business validation**. The
existing planted errors in uncontracted feeds are left for PQ-03.

CSV source values are preserved literally, including blanks, leading zeros and
`NA` text. CSV has no declared storage types; raw uses VARCHAR. Each run's JSON
summary records source headers/counts, dictionary types where available and actual
contract types. Unexpected contracted-feed columns remain in raw/quarantine,
generate warnings and are excluded from clean. Missing contracted columns cause
`SCHEMA_FAILED`, retain raw rows and quarantine every row with schema reasons;
no substitute source columns or apparently valid clean table are manufactured.

Each raw/quarantine row carries source table, one-based data-record number,
physical CSV end-line, original column/value JSON, run ID and UTC processing time.
Quarantine additionally records failure level and a JSON array of reasons. Ragged
rows keep their full original value list and fail row-width validation. Unreadable
CSV syntax or invalid headers fail the run explicitly before publication.

Raw, clean and current quarantine snapshots are replaced together in a transaction.
Operational failures roll the snapshot back and retain a failed audit run. A schema
failure publishes inspectable raw/quarantine evidence, removes the stale clean
table and returns a failed run. `audit.pipeline_runs` and `audit.table_counts`
retain execution history. Reruns replace current quarantine; they do not append
duplicate current rows. This is full-refresh ETL; incremental loading is optional
in the guide and is not implemented.

## Verification and evidence

Run the test suite:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Regenerate automated test evidence and the two-run verification:

```powershell
.\.venv\Scripts\python.exe -m pytest -q --junitxml=data/logs/pytest_results.xml | Tee-Object data/logs/pytest.log
.\.venv\Scripts\python.exe -m src.verify | Tee-Object data/logs/verification.log
```

The full verification compares all 29 allowed workbook sheets with their CSVs,
then executes the real pipeline twice. It compares counts and content hashes for
all 62 current raw/clean/quarantine tables, excluding only execution run IDs and
processing timestamps. It checks unchanged workbook/CSV hashes and the named
official reference files. It does not read answer-key worksheets or the vault.

Evidence is preserved in `data/logs/`:

- `etl_<run_id>.log` and `summary_<run_id>.json`: execution, types, warnings and reasons.
- `row_count_summary.csv`: every feed's incoming/passed/quarantined counts and status.
- `pq01_verification.json`: both run IDs, both snapshots, source/reference hashes,
  workbook discrepancies and original quarantined-row samples.
- `verification.log`, `pytest.log`, `pytest_results.xml`: actual verification/test output.

Every table must satisfy `rows_in = rows_passed + rows_quarantined`; a discrepancy
raises an error and fails the run. Structural/operational failures return exit
code 1. Successfully accounted-for row rejections return exit code 0, with explicit
quarantine counts. Current runs are `SUCCESS_WITH_WARNINGS`, reflecting the
limitations below; this does not claim every anomaly reference rule was verified.

The verified dataset contains 62,770 rows: 62,320 passed ingestion/validation and
450 quarantined. Typed clean tables contain 29,325 accepted contracted records.
The count CSV provides the complete per-table breakdown. The 430-row attrition
batch has two as-of dates (425 rows at 2026-09-30; five at 2026-03-31), violating its
single-date contract. The entire batch is quarantined rather than choosing the
majority as authoritative. In tasks, 12 completions precede their start and eight
Done tasks lack completion dates; these 20 rows are quarantined.

The official PQ-01 task asks for working ETL and a log, not a screenshot. No manual
evidence capture is required. Git initialization, staging and publication remain
manual owner responsibilities.

## Documented limitations and source discrepancies

1. Anomaly `record_id` points to `attendance_monthly_features` or
   `payroll_monthly_features`, which are absent. No mapping from their AF/PF IDs
   to the supplied attendance/payroll fact IDs is documented. Existence is
   explicitly `NOT_VERIFIED`; no guessed mapping is used.
2. Anomaly `reason_code` says “one of the published codes,” but no authoritative
   allowed-code list is supplied. Membership is `NOT_VERIFIED`; observed codes
   are not treated as a specification. Non-null/string checks still apply.
3. On 19 October 2026, the owner approved the supplied anomaly model labels
   `iforest-attendance-0.1` and `iforest-payroll-0.1` as exceptions to the semantic
   version wording. Those two exact labels and standard semantic versions pass;
   arbitrary other labels fail. The exception is logged every run.
4. Workbook/CSV headers, dimensions and row counts match. Existing value differences
   are retained and recorded: 42 text `dim_account.parent_code` values are `1000`
   (or another account code) in Excel versus `1000.0` in CSV; one
   `dq_checks_catalog.tolerance` and nine `metric_dictionary.minimum_group_size`
   cells are `n/a` in Excel versus blank in CSV. They affect uncontracted raw
   references; no sources are rewritten. Exact locations are in the verification JSON.
5. The overview names an older workbook filename and broad project-wide tooling.
   The active `PulseIQ_Dataset.xlsx`, its README/contracts, the specific PQ-01
   playbook and the owner's revised scope govern this implementation. Generic
   kit Git/daily-log directions are superseded by the owner's manual-Git and
   no-development-diary instructions.

PQ-01's pipeline and evidence are delivered with the two unavailable anomaly
reference checks explicitly outstanding. Full anomaly-contract certification
requires the feature datasets and the published reason-code list. PQ-02 and later
tasks remain outside this implementation.
