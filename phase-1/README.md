# Phase 1 — Data Foundations & Workforce Analytics

[Project guide](../README.md) · [Phase 2](../phase-2/README.md) · [Restructuring and preservation record](../docs/repository-restructuring/REPORT.md)

Phase 1 establishes the path from the fictional Zenith Nova Technologies exports to authenticated workforce analysis. PQ-01 validates ingestion; PQ-02 supplies stable analytical grains and employee history; PQ-03 records source-quality decisions; PQ-04 defines and governs reusable metrics; PQ-05 presents authorized workforce aggregates. These are five parts of the same application, not separate deployments.

Implementation is present for all five tasks. Source limitations and restricted outputs remain part of the delivered behavior. Historical acceptance reports describe their own checkpoints; their test totals, quality states and branch notes must not be read as current execution results. See the [current restructuring verification](../docs/repository-restructuring/REPORT.md) separately.

## Task and implementation map

| Task | Objective | Implementation | Documentation | Evidence |
| --- | --- | --- | --- | --- |
| PQ-01: ETL Pipeline & Data Contracts | Ingest reproducibly and explain rejected records | [ETL](../src/etl.py), [contracts](../src/contracts.py), [validation](../src/validation.py) | [Contract notes](docs/task-documentation/data_contract_notes.md) | [Verification JSON](../data/logs/pq01_verification.json), [count image](docs/evidence/pq01_count_summary.png) |
| PQ-02: Star-Schema Warehouse | Make facts joinable without multiplying records | [Warehouse](../src/warehouse.py), [schema](../src/warehouse_schema.py) | [Schema, ER diagram and decisions](../docs/pq02_star_schema.md) | [Row reconciliation](../data/logs/pq02/reconciliation_summary.csv), [reference checks](../data/logs/pq02/orphan_check_summary.csv) |
| PQ-03: Data Quality Gatekeeper | Preserve measurable quality and explicit release decisions | [Quality engine](../src/dq.py), [14 SQL checks](../sql/dq/) | [Quality guide](docs/task-documentation/pq03_data_quality.md), [rule decisions](docs/task-documentation/pq03_rule_decisions.md) | [Documented verification and history](docs/task-documentation/pq03_data_quality.md#verification-and-remaining-limits) |
| PQ-04: Governed Metric Layer | Give dashboards consistent, reviewable definitions | [Metric deployment](../src/metrics.py), [28 SQL definitions](../sql/metrics/), [governance](../src/metric_governance.py) | [Implementation and acceptance](docs/task-documentation/pq04_governed_metrics.md) | [Audit CSV](docs/reports/pq04_metric_audit.csv), [manual workbook](docs/evidence/pq04_b6_manual_checks.xlsx) |
| PQ-05: Workforce & Headcount Dashboard | Answer workforce size, growth and composition questions safely | [Workforce page](../pages/1_Workforce.py), [metrics](../src/workforce_metrics.py), [SQL](../sql/dashboard/workforce.sql) | [Dashboard and acceptance](docs/task-documentation/pq05_workforce_dashboard.md) | [Desktop](docs/evidence/screenshots/pq05_phase1_acceptance_20261024/workforce_desktop.png), [browser receipt](docs/evidence/screenshots/pq05_phase1_acceptance_20261024/browser_checks.json) |

## Architecture and review sequence

```text
03_Data/ workbook + CSVs
  -> contracts / validation -> raw + staging + quarantine + audit
  -> dw dimensions and facts -> persistent dq results and gate
  -> source-evidenced private reporting generation
  -> governed reporting_metrics + authenticated CompanyService
  -> disclosure checks -> Streamlit workforce views
```

The [existing warehouse ER diagram](../docs/pq02_star_schema.md) and [metric deployment diagram](docs/task-documentation/pq04_governed_metrics.md#scope-and-architecture) provide the detailed architecture. Read the [shared remediation guide](../docs/company_data_remediation.md) before comparing original source-quality findings with corrected reporting results. Later phases reuse this boundary rather than bypassing it.

## PQ-01: ETL Pipeline & Data Contracts

**Business objective.** Establish a repeatable ingestion process in which every accepted and rejected source row is accounted for. Silent coercion, unexplained record loss and changing original exports would undermine every subsequent KPI.

**Implementation and technologies.** Python, pandas/openpyxl and DuckDB load the 29-feed manifest from preserved CSV/Excel inputs. [contracts.py](../src/contracts.py) reads official contracts; [validation.py](../src/validation.py) checks records; [dictionary_validation.py](../src/dictionary_validation.py) supports dictionary types; [database.py](../src/database.py) publishes the snapshots. [etl.py](../src/etl.py) coordinates transactions, run identity, logging and reconciliation. There is no task-specific dashboard at this stage.

**Sources and decisions.** [Source CSVs](../03_Data/csv/), the [workbook](../03_Data/PulseIQ_Dataset.xlsx), [data contracts](../03_Data/csv/data_contracts.csv) and [data dictionary](../03_Data/csv/data_dictionary.csv) retain their authority. Uncontracted fields are not falsely certified. Failures retain record/field/reason lineage in quarantine; source hashes and repeatability checks distinguish data changes from run metadata. The optional [incremental implementation](../src/incremental_etl.py) invalidates affected cached decisions when dependencies change; full ingestion remains available.

**Verification and outcome.** [test_etl.py](../tests/test_etl.py), [test_validation.py](../tests/test_validation.py), [test_repeatability.py](../tests/test_repeatability.py) and [test_incremental_etl.py](../tests/test_incremental_etl.py) cover ingestion, invalid inputs, repeatability and incremental invalidation. [src.verify](../src/verify.py) performs source/reconciliation checks and writes its established evidence paths. Existing [row counts](../data/logs/row_count_summary.csv), [verification receipt](../data/logs/pq01_verification.json) and [screenshot](docs/evidence/pq01_count_summary.png) support the reported 62,770 incoming = 62,320 accepted + 450 quarantined checkpoint. These are ingestion counts, not the population of every later corrected-reporting table.

**Limitations.** Not all feeds have official contracts. Anomaly feature datasets are absent; approved reason codes/model exceptions are described in the [contract notes](docs/task-documentation/data_contract_notes.md). Accepted ingestion alone does not certify source quality or release eligibility.

## PQ-02: Star-Schema Warehouse

**Business objective.** Provide analytical facts and dimensions that preserve source grain, monetary totals and employee history while avoiding duplicated joins or guessed historical assignments.

**Implementation and technologies.** [warehouse.py](../src/warehouse.py) builds DuckDB `dw` objects from validated ingestion; [warehouse_schema.py](../src/warehouse_schema.py) declares the 11 dimensions, 12 facts, keys and relationships. [verify_warehouse.py](../src/verify_warehouse.py) independently checks publication, relationships and the documented diagram. The [schema guide](../docs/pq02_star_schema.md) remains at its original path because that verifier reads it directly.

**Sources and technical decisions.** Supplied employee versions remain intact. Event facts use verified effective employee keys; task assignee identity uses a distinct identity projection, not a many-row SCD join. Task assignment dates are unknown, so history attribution remains `UNRESOLVED_ASSIGNMENT_DATE`. A provenance-labelled forecast calendar extends beyond the supplied calendar without inventing holiday knowledge. Payment client/account references come through a unique invoice lookup. Recorded payroll, employee-attributed payroll and unattributed payroll remain separate, reconciling views.

**Verification and outcome.** [test_warehouse.py](../tests/test_warehouse.py) covers keys, date roles, history, references, publication and preservation. Inspect the [reconciliation CSV](../data/logs/pq02/reconciliation_summary.csv) and [orphan/reference CSV](../data/logs/pq02/orphan_check_summary.csv), then the ER diagram and row-level exception explanation. Warehouse construction has no separate dashboard; it is the shared substrate for later pages.

**Limitations.** Unresolved task assignment history, source payroll identities and contradictory leave date fields are retained with explicit metadata. A safely published warehouse is not a declaration that those source issues are resolved. The later remediation layer documents corrections separately.

## PQ-03: Data Quality Gatekeeper

**Business objective.** Make data-quality failures observable and persistent before permitting analytical use. A quality failure must survive retries and must not be relabelled as success merely because a dashboard renders.

**Implementation and technologies.** The Python/DuckDB [engine](../src/dq.py), [catalog](../src/dq_catalog.py), [storage](../src/dq_storage.py) and [privacy adapter](../src/dq_privacy.py) execute all [DQ-C01–DQ-C14 SQL rules](../sql/dq/). [pipeline.py](../src/pipeline.py) coordinates ETL, warehouse construction and gate evaluation. Persistent `dq` run/result/violation records preserve the history and distinguish technical execution from business-quality outcomes.

**Sources and decisions.** The [official check catalog](../03_Data/csv/dq_checks_catalog.csv) supplies rule definitions. Batch date and evaluation/load clocks are explicit; historical training data does not automatically satisfy current-feed freshness. `BLOCK`, `FAIL` and `NOT_EVALUATED` are meaningful outcomes. Source-evidenced corrections belong to [reporting_remediation.py](../src/reporting_remediation.py) and [reporting_quality.py](../src/reporting_quality.py), with original inputs and quality history retained.

**Verification and outcome.** [test_dq_checks.py](../tests/test_dq_checks.py), [test_dq_execution.py](../tests/test_dq_execution.py) and [verify_dq.py](../src/verify_dq.py) cover the SQL checks, deterministic execution, retries, persistence, privacy and preservation. The [quality report](docs/task-documentation/pq03_data_quality.md) includes historical receipts and the original 1 PASS / 13 FAIL gate. Detailed original generated XML/JSON is retained locally under ignored `data/logs/pq03/`; it is not promised as a versioned artifact. There is no standalone PQ-03 dashboard screenshot bundle.

**Limitations.** Current AI-feed evaluation/freshness remains restricted; DQ-C11 has documented `NOT_EVALUATED` cases. Historical finance failures must be read alongside the later source-backed correction and reconciliation, not treated as still-open monetary differences. No production scheduler was activated by this task.

## PQ-04: Governed Metric Layer

**Business objective.** Ensure headcount, attrition, payroll, finance, delivery and AI measures have one traceable definition, documented grain and safe release policy.

**Implementation and technologies.** [metrics.py](../src/metrics.py) deploys the 28 [M01–M28 SQL definitions](../sql/metrics/) transactionally on explicitly selected development/reporting databases. [metric_catalog.py](../src/metric_catalog.py) validates the workbook/CSV dictionary and formula contracts. [metric_inputs.py](../src/metric_inputs.py), [metric_finance.py](../src/metric_finance.py), [metric_productivity.py](../src/metric_productivity.py) and [metric_governance.py](../src/metric_governance.py) implement governed inputs and acceptance policies. [CompanyService and DisclosureLedger](../src/company_reporting.py) provide fixed authenticated products rather than arbitrary SQL access.

**Sources and decisions.** The [metric dictionary](../03_Data/csv/metric_dictionary.csv) governs formula, grain, units and minima. Rates use their defined numerators/denominators; missing data remains unavailable. Minimum groups, complementary suppression, retained count equations and quantitative disclosure checks prevent reconstruction across repeated requests. [workforce_privacy.py](../src/workforce_privacy.py) supplies the solver-backed safeguards. All 28 views being implemented does not imply 28 numeric current-feed results.

**Verification and deliverables.** Review [test_metrics.py](../tests/test_metrics.py), [B2](../tests/test_metrics_b2.py), [B3](../tests/test_metrics_b3.py), [B4](../tests/test_metrics_b4.py), [B5](../tests/test_metrics_b5.py) and [individual calculations](../tests/test_metric_calculations_individual.py). Independent checks live in [verify_metrics.py](../src/verify_metrics.py), [verify_metric_governance.py](../src/verify_metric_governance.py) and [verify_metric_availability.py](../src/verify_metric_availability.py). The [audit CSV](docs/reports/pq04_metric_audit.csv), [five manual checks](docs/task-documentation/pq04_manual_verification.md) and [completed workbook](docs/evidence/pq04_b6_manual_checks.xlsx) retain separate evidence provenance; manual checks used synthetic verification data.

**Limitations and chronology.** The [availability investigation](docs/task-documentation/PQ04_Metric_Data_Availability_Issues.md) and [M20 targeted audit](docs/task-documentation/pq04_m20_targeted_audit.md) explain historical unavailable outputs. Later corrected-reporting snapshots support additional finance measures; historical M27 risk is explicitly separate from a current accepted prediction batch. M28 forecast accuracy still requires genuine matching actuals. There is no new dashboard in PQ-04; [Data and definitions](../pages/2_Data_and_definitions.py) exposes shared interpretation for users.

## PQ-05: Workforce & Headcount Dashboard

**Business objective.** Answer five executive questions: current headcount, workforce change, department concentration, location mix and work-mode mix, with safe scope selection.

**Implementation and technologies.** [The Streamlit page](../pages/1_Workforce.py), [Plotly charts](../src/workforce_charts.py), [metrics](../src/workforce_metrics.py), [runtime](../src/workforce_runtime.py), [shared dashboard](../src/company_dashboard.py) and [workforce SQL](../sql/dashboard/workforce.sql) read authorized reporting products. [app.py](../app.py) supplies integrated navigation; [CSS](../assets/workforce.css) supports responsive presentation. Company data and [synthetic demonstration](../src/workforce_demo.py) remain separate.

**Data, metrics and decisions.** Governed M01 headcount, M02 hires and M03 exits support the workforce trend and movement cards; department/location/work-mode aggregates use the same selected authorized population. Default scope is January–September 2026. The supplementary [hiring-to-exit ratio](../sql/custom/hiring_to_exit_ratio.sql) uses summed hires / summed exits, returns undefined for zero exits and requires both inputs to be safely releasable. It does not change an official metric.

**Dashboard and evidence.** Date/department filters, KPI cards, trend and composition charts, numerical findings and responsive layout are described in the [task report](docs/task-documentation/pq05_workforce_dashboard.md). Inspect [desktop](docs/evidence/screenshots/pq05_phase1_acceptance_20261024/workforce_desktop.png), [mobile](docs/evidence/screenshots/pq05_phase1_acceptance_20261024/workforce_mobile.png), [date filter](docs/evidence/screenshots/pq05_phase1_acceptance_20261024/workforce_date_filtered.png), [department filter](docs/evidence/screenshots/pq05_phase1_acceptance_20261024/workforce_department_filtered.png), [custom metric](docs/evidence/screenshots/pq05_phase1_acceptance_20261024/hiring_to_exit_ratio.png) and [browser checks](docs/evidence/screenshots/pq05_phase1_acceptance_20261024/browser_checks.json). The reported default period ends at 441 employees, with 80 hires and 37 exits; these are historical evidence values, not current business telemetry.

**Verification and limitations.** [test_workforce_dashboard.py](../tests/test_workforce_dashboard.py), [test_workforce_app.py](../tests/test_workforce_app.py), [test_custom_metrics.py](../tests/test_custom_metrics.py) and [test_reporting_remediation.py](../tests/test_reporting_remediation.py) cover formulas, authentication, inference protection, application rendering and signed generation integrity. [capture_pq05.py](../scripts/capture_pq05.py) and [capture_company_dashboard.py](../scripts/capture_company_dashboard.py) provide browser procedures. Protected small groups remain pooled or unavailable. Historical acceptance is internal-review evidence, not owner approval or production certification.

## Reproduce and assess this phase

Install and prepare the application using the [root setup guide](../README.md#run-locally). Run commands from the **repository root**, not this phase directory. Use the existing virtual environment directly in PowerShell:

```powershell
.venv\Scripts\python.exe -m pytest -q tests/test_etl.py tests/test_validation.py tests/test_repeatability.py tests/test_incremental_etl.py tests/test_warehouse.py
.venv\Scripts\python.exe -m pytest -q tests/test_dq_checks.py tests/test_dq_execution.py
.venv\Scripts\python.exe -m pytest -q tests/test_metrics.py tests/test_metrics_b2.py tests/test_metrics_b3.py tests/test_metrics_b4.py tests/test_metrics_b5.py tests/test_metric_calculations_individual.py
.venv\Scripts\python.exe -m pytest -q tests/test_workforce_dashboard.py tests/test_workforce_app.py tests/test_custom_metrics.py tests/test_reporting_remediation.py
```

The [root pipeline instructions](../README.md#etl-and-warehouse-review) document ETL/warehouse commands and the expected nonzero exit on a genuine gate `BLOCK`. Verification tools that rebuild databases or append signed disclosures should run serially, with fresh output locations; do not overwrite acceptance evidence or clear retained history. Browser capture requires development dependencies and a running authorized local app. Test execution results for this restructuring are recorded separately from the historical task reports.

## Documentation placement

`docs/task-documentation/` contains safe relocated task narratives; `docs/evidence/` contains existing screenshots/workbook; `docs/reports/` contains the existing PQ-04 CSV. PQ-02's diagram remains in root `docs/` for its executable verifier. Shared remediation stays in root `docs/`; tracked PQ-01/PQ-02 receipts and runtime log paths stay under `data/logs/`. The [migration record](../docs/repository-restructuring/REPORT.md) lists each move, unchanged evidence hashes and path-only documentation edits. No code is duplicated inside this phase.
