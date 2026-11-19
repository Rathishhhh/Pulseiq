# PulseIQ Analytics

**Workforce analytics and BI for the fictional Zenith Nova Technologies dataset.** PulseIQ ingests preserved CSV/Excel exports, validates and reconciles the data into a DuckDB warehouse, publishes 28 governed metric definitions, and supports private, authenticated Streamlit/Plotly analytics.

**I document work from PQ-01 through PQ-19 here; I reorganized the phase guides on November 11, 2026.** My dashboards cover workforce, attendance and leave, attrition, team productivity, payroll cost, budget-versus-actual/KPI targets, profit/loss with expense analytics, receivables and cash movement, cross-department impact, historical AI signals, the eight-KPI executive company-health scorecard, the PQ-16 monthly report release candidate, and the PQ-19 Metrics API preparation. Historical task results below retain their checkpoint provenance. This guide does not establish production certification.

## Metrics API

I built and deployed a FastAPI service for five published company aggregates: headcount, exits, employer payroll cost, attendance rate and operating margin. It reads the approved snapshot used by my Streamlit dashboard. I withheld attrition rate and company budget variance because the available company-level data does not pass the existing privacy rules. The live service is at **https://pulseiq-9byx.onrender.com** ([/docs](https://pulseiq-9byx.onrender.com/docs)). It runs on Render's free plan and may take about a minute to wake after idle time. See my [API guide](docs/api/README.md), [deployment steps](docs/api/DEPLOYMENT.md), [metric selection](docs/api/metric_selection.md) and [lineage overview](docs/lineage/overview.md).

## Live dashboard

[Open the PulseIQ public dashboard](https://pulseiq-rathish.streamlit.app/). It shows aggregate workforce and business reporting.

Refresh runs daily at 08:59 IST (03:29 UTC) and opens a review pull request.
See the [Task 17 live deployment record](docs/pq17_live_deployment.md) and
[PQ-17 readiness guide](docs/pq17_production_readiness.md).
- The Task 18 [KPI explorer access matrix](docs/pq18_access_matrix.md) and [break-it notes](docs/pq18_break_it_notes.md) document its published metric and privacy rules.

**PQ-17 public deployment preparation:** the isolated aggregate-only entry point, fail-closed data exporter, scheduled refresh candidate workflow, hosting comparison, and remaining publication gates are documented in [the PQ-17 readiness guide](docs/pq17_production_readiness.md). The public snapshot contains page-level aggregates for the full dashboard, with employee-level, salary-level, invoice/bill-level, quarantine, and person-level risk data excluded. The current report has DQ-C01 **PASS** after the documented source-supported payroll-run component corroboration; Finance confirmation is still recommended. DQ-C11 remains **NOT_EVALUATED** because the attrition-risk feed failed validation, so the company-wide gate remains **BLOCK** while the scoped public export gate is **ALLOW**. The app discloses both quality statuses and the June payroll reconciliation note.

## Phase navigation

| Phase | Tasks | Focus | Documentation |
| --- | --- | --- | --- |
| Phase 1 | PQ-01–PQ-05 | Data Foundations & Workforce Analytics | [Technical review guide](phase-1/README.md) |
| Phase 2 | PQ-06–PQ-10 | People, Productivity & Cost Analytics | [Technical review guide](phase-2/README.md) |
| Phase 3 | PQ-11–PQ-15 | Finance, Intelligence & Executive Analytics | [Technical review guide](phase-3/README.md) |
| Phase 4 | PQ-16–PQ-20 | Go-Live and Final Submission | PQ-16 release candidate; PQ-17/PQ-18 complete; I prepared PQ-19 with Render deployment pending; PQ-20 not implemented |

Each phase guide maps its five official tasks to source, SQL, tests, decisions, limitations and evidence for the Aura Workforce Technical Review Team. Phase directories contain documentation and supporting evidence. Shared operational code remains at the repository root and the complete platform runs as **one integrated Streamlit application**. [The restructuring report](docs/repository-restructuring/REPORT.md) records safe moves, deliberately retained paths, preservation checks and actual validation for this change.

## Purpose and business problems

PulseIQ brings workforce, delivery and finance exports into a traceable internal analytics workflow. It was developed to answer management questions that otherwise require joining separate spreadsheets: how staffing changes, where attendance and delivery signals need investigation, how payroll compares with budget, what drives profitability and receivables, and which historical AI signals merit human review.

Its engineering purpose is equally important: retain source evidence, apply consistent metric definitions, expose genuine data-quality limitations and prevent disclosure of individual employment or salary information through aggregates. The fictional dataset supports technical demonstration and evaluation; the repository does not establish measured commercial savings, causal business improvements or a live production service.

## Integrated architecture and data flow

```mermaid
flowchart TD
    Sources[Preserved CSV and Excel exports in 03_Data] --> ETL[Contracts, validation, quarantine and audit]
    ETL --> Warehouse[DuckDB star schema and employee history]
    Warehouse --> Quality[14 persistent source quality checks]
    Quality --> Remediation[Source-evidenced private reporting generation]
    Remediation --> Revalidation[Reporting quality checks and signed integrity receipts]
    Revalidation --> Metrics[28 governed SQL metrics and dashboard queries]
    Metrics --> Services[Authenticated fixed reporting services]
    Services --> Privacy[Minimum groups, complementary and retained-history checks]
    Privacy --> App[Integrated Streamlit and Plotly pages]
    App --> Executive[Executive scorecard and A4 output]
    ETL --> Evidence[Reconciliation, tests and verification evidence]
    Metrics --> Evidence
    App --> Evidence
```

[ETL](src/etl.py) retains raw, staging, quarantine and audit records; [warehouse construction](src/warehouse.py) supplies facts/dimensions without multiplying source grains. The [existing warehouse ER diagram](docs/pq02_star_schema.md) describes keys, employee SCD history and explained exceptions. [Quality evaluation](src/dq.py) persists original decisions. [Reporting remediation](src/reporting_remediation.py) creates a separate immutable generation with documented source-backed corrections, then [integrity sealing](src/reporting_integrity.py) and [reporting validation](src/reporting_quality.py) establish the private review boundary.

[CompanyService and DisclosureLedger](src/company_reporting.py) authenticate fixed aggregate products; page-specific reporting adapters enforce applicable quality, freshness and disclosure rules. Streamlit pages consume those authorized products through metric/chart modules. Synthetic demonstration remains separate from Cleaned Company Data. The localhost launcher is the supported local review route; there is no claimed hosted deployment URL.

## Technologies

| Technology | Role | Repository reference |
| --- | --- | --- |
| Python 3.12+ | ETL, analytical services, verification and local launcher | [Runtime dependencies](requirements.txt) |
| DuckDB and SQL | Warehouse, quality history, governed metrics and signed reporting stores | [Schema](src/warehouse_schema.py), [SQL](sql/) |
| pandas and openpyxl | Tabular CSV/Excel handling and official workbook inspection | [Contracts](src/contracts.py), [ETL](src/etl.py) |
| Streamlit and Plotly | Integrated interactive dashboards and responsive charts | [Application](app.py), [pages](pages/), [assets](assets/) |
| SciPy | Solver-backed count/inference disclosure safeguards | [Privacy implementation](src/workforce_privacy.py) |
| pytest and Streamlit AppTest | Calculation, adversarial-input, service and page-initialization checks | [Tests](tests/), [pytest configuration](pytest.ini) |
| Playwright | Optional real-browser captures and interaction/export/print verification | [Development dependencies](requirements-dev.txt), [capture tools](scripts/) |

Exact package pins are maintained in the requirements files. No external database server, cloud API key or personal owner credential is required for the documented local installation.

## Metric governance, privacy and data quality

The [official dictionary](03_Data/csv/metric_dictionary.csv) defines each metric's formula, grain, unit, population and minimum group size. [Catalog validation](src/metric_catalog.py) checks the workbook/CSV contract; [SQL views](sql/metrics/) implement M01–M28. Independent Python/Decimal verifiers and controlled tests check source arithmetic, joins and reconciliation. Rates use their governed components; unavailable inputs, zero denominators and unsupported periods are handled explicitly. [The Phase 1 governance guide](phase-1/README.md#pq-04-governed-metric-layer) links the audit and manual calculation evidence.

The [14 original quality checks](sql/dq/) retain run/result/violation history. Original source failures and later corrected-reporting outcomes remain separate, with field-level correction evidence and source hashes. A correctly executed check can still produce `FAIL`, `NOT_EVALUATED` or a gate `BLOCK`. [The remediation record](docs/company_data_remediation.md) explains why later payroll reconciliation does not clear current-AI restrictions.

Authenticated reporting exposes fixed aggregate products. Metric-specific minima, complementary suppression, retained repeated-query equations and salary/quantitative block proofs protect small or inferable groups. Signed generation manifests, source/code fingerprints, ledger integrity and the 24-hour reporting-verification window fail closed when validation is stale or changed. Restricted values are not reconstructed from other displayed totals. Synthetic demonstrations, historical predictions and current accepted feeds are labelled separately. Production SSO and centralized organizational roles are outside the implemented local review boundary.

## Screenshots and review evidence

| Review area | Versioned entry point | Interpretation |
| --- | --- | --- |
| Foundation, workforce and disclosure | [Phase 1 evidence map](phase-1/README.md), [workforce screenshot](phase-1/docs/evidence/screenshots/pq05_phase1_acceptance_20261024/workforce_desktop.png) | Includes original foundation receipts and manual metric checks. |
| People, delivery, payroll and plans | [Phase 2 evidence map](phase-2/README.md), [budget acceptance](docs/evidence/pq10/acceptance/validation.json) | Read later corrections/policy alignment before older screenshots. |
| Finance, department and AI review | [Phase 3 evidence map](phase-3/README.md), [AI acceptance](docs/evidence/pq14/acceptance.json) | Source limitations and unmatched forecast actuals remain visible. |
| Latest documented executive runtime/print | [Runtime acceptance](docs/evidence/pq15/runtime/acceptance.json), [A4 PDF](docs/evidence/pq15/runtime/light/executive_a4.pdf) | Historical task receipts, separate from this documentation change. |
| Repository restructuring | [Current report](docs/repository-restructuring/REPORT.md) | Actual link, preservation, regression and initialization results for this layout. |

Most generated `data/logs/` output is ignored and local-only. Each phase guide distinguishes versioned artifacts from local reproduction paths; an external clone does not include the owner's private reporting databases, credentials or complete historical logs. Existing screenshots are references to captured runs, not evidence that current data freshness or production approval has been established.

```text
Original CSV / Excel (preserved)
  -> PQ-01  ETL, validation, quarantine
  -> PQ-02  DuckDB star-schema warehouse and employee history
  -> PQ-03  14 source data-quality checks
  ->        Source-evidenced remediation and reporting-data revalidation
  -> PQ-04  28 governed SQL metrics and disclosure controls
  -> PQ-05  Workforce / headcount dashboard
  -> PQ-06  Attendance / leave dashboard
  -> PQ-07  Actual attrition and labelled historical predicted risk
  -> PQ-08  Team productivity dashboard
  -> PQ-09  Payroll cost and official reconciliation
  -> PQ-10  Budget vs actual, KPI targets and privacy-aware scorecards
  -> PQ-11  Profit & loss, expense categories and vendor spending
  -> PQ-12  Receivables ageing, client payment behaviour and scoped cash movement
  -> PQ-13  Governed department-month workforce, cost, overtime, leave and attrition comparison
  -> PQ-14  Historical anomaly exposure, supplied forecast ranges and honest error availability
  -> PQ-15  Eight governed executive KPIs, department target exceptions, links and A4 print
```

**Data and quality boundary:** The default **Cleaned Company Data** dashboards support internal review of validated, authorized aggregates; **Synthetic Demonstration** is separate. The project is **not production-certified**. Original source-quality history is retained (historical **BLOCK: 1 PASS / 13 FAIL**). An earlier corrected-reporting checkpoint was **BLOCK: 12 PASS / 1 FAIL / 1 NOT_EVALUATED**; its June finance discrepancy was subsequently corrected and payroll reconciled, while the **current AI-feed quality/freshness restriction remains**. See [remediation and limitations](docs/company_data_remediation.md), the dated historical notes below, and the individual task acceptance reports. Do not interpret a valid financial reconciliation as certification of the entire quality gate.

## Run locally

Use Python **3.12 or newer** (the pinned privacy solver requires it). Project verification has used Python **3.13.5**. In PowerShell, from the repository root:

```powershell
# Create a fresh virtual environment if you do not already have one.

py -3 -m venv .venv

# Activate the environment and install the project dependencies.

. .\.venv\Scripts\Activate.ps1

python -m pip install --upgrade pip

python -m pip install -r requirements.txt

# Build private reporting data with the documented source-evidenced corrections.

python -m src.reporting_remediation --pq06-corrections

# Prepare the additive PQ-10 budget warehouse.

python -m src.budget_warehouse

# Start the localhost-only dashboard.

python -m src.local_dashboard
```

Open <http://127.0.0.1:8501>. Direct interpreter commands do not require PowerShell activation or execution-policy changes. If port 8501 is occupied, the existing launcher supports another available port, for example `--port 8511`:

```powershell
python -m src.local_dashboard --port 8511
```

The remediation command builds a new private reporting database with ingestion, warehouse construction, original data-quality evaluation, source-evidenced corrections, reporting checks and reconciliation. `--pq06-corrections` enables the documented paired-posting, attendance and leave corrections needed by the later analytical pages; the original unflagged entry point remains available for its earlier reporting scope. It does **not** rewrite supplied sources or the original historical database. Refresh when verification becomes more than 24 hours old.

Activation is optional. If the Windows `py`/`python` aliases or PowerShell activation are unavailable, use an installed Python 3.12+ executable to create the environment, then call its interpreter directly:

```powershell
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m src.reporting_remediation --pq06-corrections
.venv\Scripts\python.exe -m src.budget_warehouse
.venv\Scripts\python.exe -m src.local_dashboard
```

Configuration is local: [.streamlit/config.toml](.streamlit/config.toml) provides theme and localhost defaults; generated credentials, reporting generations and retained disclosure histories live under ignored `data/remediation/`. Keep these private and preserve existing history. Install [requirements-dev.txt](requirements-dev.txt) only when real-browser verification is needed. Use the repository root as the working directory so all source and evidence paths resolve.

## ETL and warehouse review

For ordinary dashboard use, the remediation command above runs ingestion and warehouse preparation in a new reporting generation. Reviewers who want to inspect the original foundation separately can select a **new disposable database path**, without overwriting the original warehouse:

```powershell
# Choose unused database/evidence names for each new audit.

.venv\Scripts\python.exe -m src.etl --database data/foundation_review.duckdb --log-dir data/logs/foundation_review/etl
.venv\Scripts\python.exe -m src.warehouse --database data/foundation_review.duckdb --evidence-dir data/logs/foundation_review/warehouse

# Alternative coordinated ETL + warehouse + original quality gate:

.venv\Scripts\python.exe -m src.pipeline --database data/coordinated_review.duckdb --evidence-dir data/logs/coordinated_review --batch-date 2026-09-30
```

The batch date declares the supplied historical prediction cohort; it does not make it current on the review date. The coordinated pipeline returns exit code **1** for a genuine quality `BLOCK`, and preserves the results. A nonzero quality-gate result must be distinguished from a Python execution failure. For analytical inspection, use DuckDB on an explicitly selected database and review the [warehouse schema](docs/pq02_star_schema.md); an original `dw` database does not grant permission to bypass authenticated dashboard release services. [The Phase 1 guide](phase-1/README.md) links standalone verifiers and repeatability tests.

**Local access and privacy:** The local-owner launcher binds to `127.0.0.1`, rotates its private credential, and only permits automatic owner access from the local machine. Do **not** publish or reverse-proxy this launcher. External deployments require explicit authentication; production SSO and organizational approvals are **not implemented**. Private databases, credentials and retained disclosure histories live under ignored locations such as `data/remediation/`. Do not delete disclosure history to change suppression. Existing minimum-group-size and inference-disclosure rules apply to authorized aggregates; this README does not claim an unverified CEO/HR/manager role-permission matrix.

## External Reviewer — Local Installation and Access

This repository is designed for a private GitHub review workflow, not a hosted public deployment. An authorized reviewer can install and run the project on their own computer without using the project owner's passwords, `.env` file, or previously generated local databases.

### Prerequisites

- Windows 10 or 11 with PowerShell

- Python 3.12 or newer (3.13.5 is the verified environment)

- GitHub repository access granted by the repository owner

- A local clone of the private repository

### 1) Clone the repository

```powershell
# Paste the HTTPS clone URL copied from GitHub's Code menu.

git clone "https://github.com/Rathishhhh/Pulseiq.git"
# Enter the folder created by git clone.

cd Pulseiq
```

### 2) Create and activate a virtual environment

```powershell
py -3 -m venv .venv

. .\.venv\Scripts\Activate.ps1

python -m pip install --upgrade pip
```

### 3) Install dependencies

```powershell
python -m pip install -r requirements.txt
```

### 4) Initialize the local reporting database and credentials

```powershell
python -m src.reporting_remediation --pq06-corrections
```

This creates the private reporting database under `data/remediation/`, validates the source data, executes the existing data-quality checks, rebuilds the reporting warehouse, and generates the local-owner credential used by the localhost-only launcher. Then prepare PQ-10's additive budget tables before starting the dashboard:

```powershell
python -m src.budget_warehouse
```

The repository remains private; no credentials are committed.

### 5) Launch PulseIQ locally

```powershell
python -m src.local_dashboard
```

Then open <http://127.0.0.1:8501> in the browser. If port 8501 is already in use, run:

```powershell
python -m src.local_dashboard --port 8511
```

### 6) How local authentication works

- The launcher binds only to `127.0.0.1`.

- It creates a fresh local credential under `data/remediation/owner_token.txt` during `python -m src.reporting_remediation`.

- The Streamlit app automatically authenticates when it is running through the dedicated localhost-only launcher.

- A reviewer does not need the owner's personal `.env`, tokens, or prior database files.

- GitHub repository access is separate from local app access. A clone is not a centrally managed service login.

### 7) Refresh the reporting verification after 24 hours

```powershell
python -m src.reporting_remediation --pq06-corrections
```

This regenerates the private reporting data and reauthorizes the local reporting view. The refresh preserves the original data-quality gate and disclosure-history protections.

### 8) Restart or stop the app

```powershell
# Stop the running Streamlit process in the terminal window with Ctrl+C.

# To restart:

python -m src.local_dashboard
```

### Troubleshooting

- `python -m src.reporting_remediation` fails because data files are missing: make sure you cloned the full repository and that `03_Data/` and `data/` are present.

- The browser says the app is unavailable: rerun `python -m src.reporting_remediation` and then start `python -m src.local_dashboard` again.

- Port 8501 is already in use: launch with `--port 8511`.

- Authentication is rejected: ensure the app is started through the local-owner launcher and not via a public web server or proxy.

- The project is not production-certified: historical source-quality issues and current AI-feed limitations remain documented. The formerly unresolved June finance discrepancy was corrected and reconciled in the later reporting generation.

### Known limitations

- The repository remains private. Only the aggregate public dashboard in
  `public_app/` is deployed to Streamlit Community Cloud, reading the published
  snapshot in `public_data/`; the private owner app stays local-only.

- External authentication, SSO, and hosted reviewer access are not implemented.

- Some company metrics are intentionally unavailable when disclosure or data-quality constraints apply.

- The reporting layer requires a fresh local remediation/regeneration after the 24-hour verification window expires.

## What is implemented

| Task | Result |
| --- | --- |
| **PQ-01** | 29 feeds ingested; official contracts and opt-in dictionary types checked. **62,770 incoming = 62,320 accepted + 450 quarantined**. Warnings lacking an official contract remain explicit. |
| **PQ-02** | **11 dimensions and 12 facts**, historical employee keys, event-effective attribution, and key/relationship/row reconciliation. Unproven identity/history remains in exceptions. |
| **PQ-03** | All **14 original SQL data-quality checks** and quality history preserved; 11 planted issue categories verified. Corrections require evidence; invalid or stale records are excluded or quarantined. |
| **PQ-04** | All **28 official governed SQL metric definitions** retained, with independent Python/Decimal checks. Workforce disclosure protection includes minimum groups, complementary constraints, and repeated-query history. Some company-feed metrics remain legitimately unavailable. |
| **PQ-05** | Interactive workforce dashboard with five CEO questions, KPIs, headcount trend, department/location/work-mode charts, filters, numerical findings, responsive layout and a supplementary hiring-to-exit ratio. |
| **PQ-06** | Attendance and leave dashboard with KPI cards and eight visualizations; meaningful authorized company/department-month results, documented restrictions, desktop/mobile verification and privacy checks. |
| **PQ-07** | Attrition dashboard with monthly/department exits and rates, historical tenure at exit, voluntary/other exit split, exactly three numerical findings, and a separate **“Predicted, not certain”** section with authorized **September 30, 2026 historical group-level** predicted-risk results. |
| **PQ-08** | Team Productivity page: governed velocity, cycle time and on-time delivery; blocked, reopened and overdue work; team/sprint filters, three numerical findings and fair-comparison context across 16 teams and 38 sprints. See [definitions, two-team verification and desktop/mobile evidence](phase-2/docs/task-documentation/pq08_team_productivity.md). |
| **PQ-09** | Payroll Cost & Reconciliation: M07–M09 totals, M10 employer cost per employee, trends and department/role comparisons; official payroll reference reconciliation and salary-level privacy controls. See [PQ-09 report](phase-2/docs/task-documentation/pq09_payroll_cost.md). |
| **PQ-10** | Budget vs Actual & KPI Targets: original payroll budget against validated M09 employer cost, month/department variance, overspend rankings, four KPI families, privacy-aware scorecards, recommendations and a labelled hypothetical baseline. See [PQ-10 acceptance](phase-2/docs/task-documentation/pq10_final_acceptance.md). |
| **PQ-11** | Profit & Loss and Expenses: governed M16–M18, monthly P&L, category spending/change, top-10 vendors, three findings and hypotheses, independent source verification and desktop/mobile themes. **README financial headline tie-out is BLOCKED because the source workbook supplies no financial reference amounts.** See [PQ-11 methodology and acceptance](phase-3/docs/task-documentation/pq11_profit_loss.md). |
| **PQ-12** | Receivables & Cash Flow: fixed 30 September 2026 ageing, exact open statuses, M21 overdue reconciliation, verified settled-invoice payment speed, collections priorities and customer receipts versus identifiable company bank outflows. Client and cash-period controls have explicit scopes. See [methodology, verification and acceptance](phase-3/docs/task-documentation/pq12_receivables_cash_flow.md). |
| **PQ-13** | Cross-Department Impact: verified department-month comparisons of headcount, payroll, attendance, leave and attrition with privacy safeguards and reference reconciliation. See [PQ-13 report](docs/pq13_cross_department.md). |
| **PQ-14** | AI Signals: historical anomaly exposure and supplied forecasts with visibly labelled uncertainty; future forecast accuracy remains `AWAITING_ACTUAL`. See [PQ-14 report](phase-3/docs/task-documentation/pq14_ai_signals.md). |
| **PQ-15** | Executive Company Health: eight governed KPIs with Value, Target/availability, Trend, department achievement or factual status, and Explore links; supporting department-target and payroll-budget exceptions; month selection and one-page A4 landscape printing. **47 PASS / 3 PARTIAL** reported; not production-certified. See [latest correction](docs/pq15_final_correction.md). |

### PQ-05 — Workforce dashboard

**Default company scope:** January–September 2026, ending September 30, 2026. Verified reporting figures: **441 employees** at period end, **398** at opening, **80 hires**, **37 exits**, and **+43 employees (+10.8%)** growth. Results are calculated for the selected scope, not hardcoded.

| CEO question | Default company answer |
| --- | --- |
| Current headcount | **441** at September month end. |
| Workforce change | Nine monthly headcounts; **+43 (+10.8%)** over the period. |
| Largest department | Engineering leads with **167**; smaller protected categories are combined where required. |
| Location mix | Tier 1 **404**, Tier 2 **26**, Tier 3 **11**. |
| Work mode | Hybrid **199**, Onsite **145**, Remote **97**. |

Date and department filters govern the selected scopes. Unsupported small or inferable counts are not estimated. See [PQ-05 methodology and screenshots](phase-1/docs/task-documentation/pq05_workforce_dashboard.md).

### Phase 1 mini challenge — Hiring-to-Exit Ratio

The supplementary **Hiring-to-Exit Ratio** is **M02 hires ÷ M03 exits** for the same selected months, departments and governed population. It is a **custom metric**, not a modification of the 28 official views, and is implemented in [`sql/custom/hiring_to_exit_ratio.sql`](sql/custom/hiring_to_exit_ratio.sql) as `reporting_custom.hiring_to_exit_ratio`.

Aggregate scopes use **sum of hires ÷ sum of exits** (not the average of monthly ratios). If exits are zero, the result is **Not defined**. Both input counts must pass privacy restrictions, including complementary and retained disclosure checks. For January–September 2026, all departments: **80 ÷ 37 = 2.162162…**, displayed as **2.16 hires per exit**. This is a verified calculation, not an assertion of project-owner sign-off.

Evidence: [KPI](phase-1/docs/evidence/screenshots/pq05_phase1_acceptance_20261024/hiring_to_exit_ratio.png) · [Full dashboard](phase-1/docs/evidence/screenshots/pq05_phase1_acceptance_20261024/workforce_desktop.png).

### PQ-06 — Attendance and leave analytics

The attendance/leave dashboard separates observed attendance, lateness, overtime and approved leave metrics, using governed inputs and existing disclosure protection. The previously verified **January–September 2026** company-level scope showed:

- **93.9104% attendance rate**.

- **4,918 late arrivals**.

- **3,855 approved leave days**.

Where broader sensitive rates were not authorized, the dashboard supplied explicitly scoped, authorized alternatives rather than implying they represented the entire company: **7.1404% late rate for September 2026 (company-month only)** and **174.0 overtime hours for Operations & IT in September 2026 (department-month only)**. These values must not be compared as though they share identical populations and time windows. Remaining restrictions reflect existing quality/privacy rules; absent or withheld company-wide results are not fabricated.

PQ-06 was reviewed with focused tests, independent SQL reconciliation, and desktop/mobile browser checks before being merged. The finance issue described in that historical checkpoint was later corrected for PQ-09; the current AI-feed restriction persists.

### PQ-07 — Attrition analytics

**Default verified actual-attrition scope:** October 2025–September 2026, all departments (distinct from PQ-05's January–September default).

| Actual attrition indicator | Verified result |
| --- | ---: |
| Employee exits | **57** |
| Weighted monthly attrition | **1.1676%** |
| Voluntary exits | **50** |
| Other exits | **7** |
| Exits from Engineering | **21** |
| Departures after 1 to under 5 years' tenure | **39** |

Six actual-attrition charts cover monthly exits, monthly attrition rate, departmental exits, departmental attrition rates, tenure at exit and voluntary/other exits. Governed metric inputs and historical employee records drive calculations. Months with protected small exit counts intentionally remain gaps rather than showing invented zeros or an interpolated trend. **Marketing genuinely has 0 exits and 0.00% attrition** for the selected period. The **17 exits** in pooled “Other selected departments” can be disclosed, but their attrition percentage is **Restricted** by complementary/inference-disclosure safeguards; it must not be reconstructed from underlying denominators.

**Predicted, not certain — historical snapshot (September 30, 2026):** The prediction feed contains **425 records for September 30** (plus **five separate older records for March 31**, not part of the September snapshot). These are modelled **future-exit risk estimates**, **not actual departures on either snapshot date**. Of the September records, **43** are classified High, **86** Medium and **296** Low. Grouped high-risk shares from governed **M27** are:

| Authorized reporting group | High-risk share |
| --- | ---: |
| Engineering | **7.36%** |
| Customer Support | **34.48%** |
| Other authorized departments, combined | **5.39%** |

All ten represented departments meet the M27 **minimum group size of 10**, but complementary high/non-high disclosure protection requires combining eight departments. Users cannot split that protected remainder through filters. No names, employee IDs, individual scores or prediction reasons are exposed. The historical snapshot is **not represented as current**: **DQ-C11 remains NOT_EVALUATED**, the **current feed is empty**, and the global quality gate is still **BLOCK**. The historical reporting path does not change those statuses or fabricate new predictions.

**Three source-reconciled business findings:**

1\. **Engineering:** 21 of 57 exits (**36.8%**); weighted monthly attrition **1.1382%**, compared with **1.1676%** overall.

2\. **October 2025:** 10 exits and **2.5381%** attrition, highest among the seven authorized nonzero monthly observations; restricted months cannot be ranked.

3\. **Tenure:** 39 of 57 exits (**68.4%**) were among employees with 1 to under 5 years of tenure. This is an exit distribution, **not** a tenure-specific attrition rate.

PQ-07's last reported checks passed **90/90 focused tests**, **1/1 presentation AppTest**, and **154 independent numerical comparisons without mismatch**. Desktop (1440px), mobile (390px), and local-owner browser checks reported seven functioning charts and no browser errors. At the time of PQ-07's own acceptance, the previous **1,041-test full regression** was **not rerun after that task's historical-risk correction**. A later **1,172-test full regression** was reported in the PQ-10 acceptance audit; those results belong to that later checkpoint.

Evidence: [PQ-07 methodology and verification](phase-2/docs/task-documentation/pq07_attrition.md) · [Desktop dashboard](phase-2/docs/evidence/screenshots/pq07_historical_20261027/attrition_desktop.png) · [Mobile dashboard](phase-2/docs/evidence/screenshots/pq07_historical_20261027/attrition_mobile.png).

### PQ-08 — Team productivity analytics

The Team Productivity page uses governed definitions for velocity, cycle time and on-time delivery, with blocked, reopened and overdue work across **16 teams and 38 sprints**. Team/sprint selectors, three numeric findings and fair-comparison context support management review; the reported acceptance includes independent two-team verification and desktop/mobile evidence. See [PQ-08 methodology and evidence](phase-2/docs/task-documentation/pq08_team_productivity.md). A supplied sample task feed must not be represented as a live, current team system.

### PQ-09 — Payroll cost and reconciliation

The authenticated **Cleaned Company Data** payroll page uses governed **M07–M09** and official department-month **M10**. Multi-month reporting calculates the selected-period extension as employer cost divided by distinct verified payroll employees over the entire selection (not the average of monthly averages). Monthly trends, department/role comparisons, numerical findings and reference reconciliation are shown at authorized aggregate scope.

For **January–September 2026**, validated employer cost is **INR 454,911,413.80**. All **54** monthly monetary comparisons match the authorized PQ-09 reference, whose scope does not include department reference totals. Department totals are independently source-verified. All **18 payroll months** reconcile to the ledger in the corrected reporting generation, including the source-backed June correction. Older documentation describing an unresolved June difference is historical, not the current PQ-09/PQ-10 reconciliation result.

Privacy safeguards preserve the official five-employee minimum where applicable, additional individual-payroll protections, fixed monetary blocks, complementary role pools, authentication and retained signed disclosure history. No individual salary route or production certification is claimed. See [PQ-09 definitions, reconciliation and acceptance](phase-2/docs/task-documentation/pq09_payroll_cost.md).

### PQ-10 — Budget vs actual and KPI targets

The authenticated **Budget vs Actual & KPI Targets** page compares the **original source payroll budget** against validated **M09 employer cost** for selected months and financial groups. It shows budget, actual, INR variance, variance %, monthly comparisons, department overspend rankings, four KPI families, a department status matrix, monthly actual/target detail, two evidence-based management recommendations, and an explicitly **hypothetical** budget-baseline scenario. Baseline changes are not misrepresented as approved revisions.

**Sign convention:** `variance = actual - budget`; **positive means overspend**, **negative means underspend**. Percentage variance divides the summed variance by summed budget × 100; a zero or missing budget must not be treated as a meaningful percentage.

**Default reported scope: January–September 2026, all 10 authorized financial groups.**

| Financial measure | Reconciled value |
| --- | ---: |
| Source payroll budget | INR 456,396,000.00 |
| Validated employer cost / actual | INR 454,911,413.80 |
| Variance (actual − budget) | INR -1,484,586.20 |
| Variance % | -0.33% |
| Financial groups over budget | 4 / 10 |
| Validated gross payroll | INR 448,695,299.91 |
| Validated net payroll | INR 395,522,854.46 |
| Selected-period cost per employee | INR 951,697.52 |
| Official reconciliation difference | **INR 0.00 — MATCH** |

The financial grouping is deliberately **one-to-one**: source departments **D00 + D10** map to the single financial reporting group **Other departments**; **D01–D09** retain their own groups. This mapping accounts for **all 99 budget department-months** and **3,781 validated payroll employee/run pairs**, with no duplicate allocation. KPI targets remain source-department-specific; a source department labelled **Legal & Compliance (D10)** in the KPI matrix is represented financially inside **Other departments** and is not an additional financial group.

**KPI target scorecard, default scope (not all observations are evaluated):**

| KPI | Green / evaluated comparisons |
| --- | ---: |
| Attendance | 43 / 83 |
| Overtime share | 90 / 90 |
| Monthly attrition | 56 / 56 |
| Task completion | 68 / 81 |
| **Total** | **257 / 310** |

Across **360** department-month-KPI observations, the final classifications are **257 green, 23 amber, 30 red, 41 privacy-protected and 9 missing targets**. The **310 evaluated** comparisons exclude the 50 protected/missing-target observations. In particular, `56 / 56` attrition scores **do not** mean that all attrition observations were released or evaluated. There are **27 retained protected attrition rates**. An additional **27 pooled numeric KPI actuals** are available separately without implying a complete-pool source target.

**Privacy and source-coverage audit:** The audited **36 non-comparable observations** all came from the D00+D10 source pool: nine each for attendance, overtime, monthly attrition and task completion. The final decision restored **13** safe comparisons (**2 attendance + 9 overtime + 2 attrition**) and retained restrictions where attendance could expose individual records, attrition failed the official **M04 minimum of 10 opening employees**, or task targets/appropriate team-sprint actuals were absent. All original **27 protected attrition rates remain protected** because release would also permit inference of protected **M03 exit counts**; the audit documents 23 released-opening-count cases and four unique-integer-inversion cases using the payroll-population bound. A private-cohort inference prototype was rejected, quarantined and not published. This is a defense-in-depth protection beyond simply checking whether a displayed rate is numeric.

**Reported final PQ-10 acceptance:** **112 targeted/privacy tests passed**; **1,172 complete pytest tests passed** (0 failed, errored or skipped); **5,055 independent comparisons** produced **zero mismatches**; browser testing passed at **1440px desktop** and **390px mobile** with no browser errors; screenshot visual inspection and `git diff --check` passed. A separate manual desktop screenshot review also found all major dashboard sections populated and readable. These are reported verification results, not a claim of independent code execution by the README editor.

The audit and screenshots support reported reporting completeness while retaining genuine limitations: privacy-protected results, missing task targets/appropriate feed, no approved budget revision history, and an **unrelated AI-feed quality BLOCK**. Evidence and details: [final acceptance report](phase-2/docs/task-documentation/pq10_final_acceptance.md), [36-row case audit](docs/evidence/pq10/acceptance/noncomparable_36.csv), [task methodology](phase-2/docs/task-documentation/pq10_budget_vs_actual.md) and [verification evidence](docs/evidence/pq10/verification.json). Signed verification artifacts were refreshed while earlier generations were preserved.

**PQ-10 local preparation:**

```powershell
# From the repository root, with dependencies already installed:

.\.venv\Scripts\python.exe -m src.budget_warehouse
.\.venv\Scripts\python.exe -m src.local_dashboard --port 8529 --reuse-credential
```

Use an available port if `8529` is occupied, or open an already-running authorized dashboard instance. Do not expose the local-owner launcher publicly. Original inputs, prior signed generations and owner credentials are preserved by the reported additive budget-warehouse workflow.

### PQ-11 — Profit & loss and expense analytics

The authenticated **Profit & Loss and Expenses** page defaults to September 2026. A month selector controls financial KPI cards, the P&L, expense categories, vendor spending, category movements, findings and the downloadable tie-out. The trend is explicitly labelled full history, **April 2025–September 2026**. Existing **M16 service revenue**, **M17 net profit** and **M18 net profit/service revenue** remain authoritative; interest income is shown separately, heading accounts are excluded and negative adjustments are retained.

For all 18 months, independently calculated **service revenue is INR 1,259,204,600.00**, **interest income INR 1,725,452.00**, **expenses INR 1,036,246,464.42** and **net profit INR 224,683,587.58** (17.843295% of service revenue). All **501 expense bills**, totalling **INR 168,245,930.00 before GST**, match one ledger category posting each. Bills provide vendor attribution and are never added to ledger expenses again. Vendor and bill-category populations remain distinct from all ledger expenses.

**Reference limitation:** the dataset workbook's `README` headline section contains row counts, not revenue, expense or profit figures. The page and [financial tie-out](docs/evidence/pq11/financial_tie_out.csv) therefore show **BLOCKED** with missing reference/difference fields. Internal financial controls passing does not establish the unavailable official headline tie-out. The unrelated current AI-feed quality BLOCK also remains unchanged.

PQ-11 launch and verification, using the existing private owner workflow:

```powershell
# Only refresh when evidence is stale; preserve existing generations/history.

.venv\Scripts\python.exe -m src.reporting_remediation --pq06-corrections
.venv\Scripts\python.exe -m src.budget_warehouse
.venv\Scripts\python.exe -m src.local_dashboard --port 8531 --reuse-credential
# In another terminal:

.venv\Scripts\python.exe scripts/verify_pq11.py
.venv\Scripts\python.exe -u scripts/capture_pq11.py
```

Definitions, source audit, test counts, three findings, three hypotheses, preservation, beginner explanation and final checklist: [PQ-11 report](phase-3/docs/task-documentation/pq11_profit_loss.md). Screenshots: [desktop](docs/evidence/pq11/profit_loss_desktop.png), [phone](docs/evidence/pq11/profit_loss_mobile.png), [dark](docs/evidence/pq11/dark/profit_loss_desktop.png). At the **PQ-11 checkpoint**, PQ-12–PQ-15 had not yet been implemented; those subsequent tasks are documented below.

### PQ-13 — Cross-department impact

The **Cross-Department Impact** page combines headcount, validated payroll,
attendance and approved leave through separately aggregated department-month
feeds. Its private reusable SQL view retains **891 unique keys** (11 departments,
81 headcount months); **198 keys** have payroll/attendance coverage for April
2025–September 2026. Missing older financial/activity values remain unknown.
The dashboard uses the existing ten authorized financial groups, including the
fixed Other departments pool, and defaults to September 2026.

Overtime cost is recorded payroll `overtime_pay`, already included in M09 employer
cost. Leave follows the approved PQ-06 request-start convention and divides by
ending headcount; cross-month requests are not presented as daily consumption.
M04 attrition uses exits/opening headcount, while range comparisons use a
denominator-weighted monthly rate. Existing authentication, payroll/attendance/
leave masks, count inference protection and signed history remain enforced.

The page has consistent month/group filters, one interactive bubble comparison
with a labelled department-axis alternative for identical or protected attrition,
monthly/comparison tables, numerical findings and an authorized aggregate export.
September employer cost is **INR 55,519,621.87**, including **INR 192,996.43**
overtime. All **16,667 independent checks** and **2,376 applicable PQ-13 reference
comparisons** match. The key has no leave fields; that comparison is explicitly
unavailable. Final regression, browser and preservation outcomes are recorded in
the [18-part report and acceptance matrix](docs/pq13_cross_department.md) and
[task evidence](docs/evidence/pq13/). This is scoped historical internal review;
the existing global AI-feed quality BLOCK and production-access limitations remain.

Initial implementation verification: **45 focused tests passed**, **1,307 full-regression tests
passed before the final chart presentation fixes**, **66 additional source SQL
checks passed**, and corrected Chrome checks passed at **1440px / 390px** in
both light and dark themes with no browser errors. The final focused tests and
both browser runs followed the visual fixes; the complete regression was not
repeated at that checkpoint. The subsequent quality review passed **52 focused
tests** and **1,316 full-regression tests against the final application code**,
plus **12 desktop/mobile browser scenarios** across light and dark themes.
The final independent audit additionally passed **63 PQ-13/privacy tests**,
reproduced all **2,376 required reference comparisons**, and explained why the
optional task fields reflect original CSV records that include 20 validly
quarantined tasks. No application formulas or privacy rules changed in the audit.
See the report for exact chronology, screenshots and
preservation of 329 existing tracked files, 90 private artifacts and all prior
signed disclosure rows. The original handoff recorded uncommitted work on
`task-13-cross-department-impact-view`; that describes its historical checkpoint, not the current restructuring branch.

## Verification

**Current restructuring verification — November 11, 2026:** the full suite executed **1,428 tests: 1,323 passed, 1 failed, 104 errors, 0 skipped**. Every unsuccessful case reports `STALE_REPORTING_VERIFICATION` against the retained signed company state; its 24-hour gate was not bypassed. All 12 real application pages initialized without exceptions in unauthenticated states. Authenticated business rendering remains withheld until authorized reporting preparation is fresh. See the [current verification report](docs/repository-restructuring/REPORT.md) for links, preservation, exact test nodes and readiness; the passing task checkpoints below are historical.

```powershell
.\.venv\Scripts\python.exe -m pytest -q

.\.venv\Scripts\python.exe -m pip check

# Optional browser evidence, with local dashboard running:

.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt

.\.venv\Scripts\python.exe scripts/capture_company_dashboard.py
```

**Reported verification checkpoints (not all from the same code revision):**

- Phase 1 mini challenge: **261 tests passed**, 0 failures/errors/skips (547.04 seconds); screenshots and evidence in `data/logs/mini_challenge_20261024/`.

- Full repository regression on October 23: **831 passed**; subsequent Phase 1 acceptance full regression: **892 passed**, 0 failures/errors/skips (1,663.73 seconds), plus 80 targeted tests and a two-test presentation recheck.

- PQ-06: final reported **1,020 tests passed** with 2,191 independent SQL comparisons, plus browser/privacy verification.

- PQ-07 initial implementation: **1,041-test full regression passed** with 141 initial SQL checks; final targeted historical-prediction correction: **90 focused tests, one presentation test, and 154 numerical comparisons passed**; no full regression was rerun at that PQ-07 checkpoint.
- PQ-08: team productivity verification and visual evidence described in the [PQ-08 methodology](phase-2/docs/task-documentation/pq08_team_productivity.md); a full-suite count was not provided in this README source.
- PQ-09: **54** official monthly monetary comparisons matched; the full corrected reporting generation reconciled **18 payroll months**.
- **PQ-10 final acceptance (October 30, 2026): 112 targeted tests passed, 1,172 full pytest tests passed, 5,055 independent comparisons with zero mismatches; 1440px desktop and 390px mobile browser passes, plus preservation and Git whitespace checks.** See [final acceptance report](phase-2/docs/task-documentation/pq10_final_acceptance.md).
- **PQ-11 (November 2, 2026): 1,214 full-suite tests passed; final 42 focused tests passed; 19,858 independent comparisons had zero mismatches; 7,340 salary-record privacy witnesses passed; light/dark desktop and phone browser checks passed.** Official financial headline reconciliation remains **BLOCKED** because the supplied workbook README has no financial reference amounts. See [PQ-11 acceptance and test chronology](phase-3/docs/task-documentation/pq11_profit_loss.md).

- **PQ-15 final correction (reported November 7, 2026):** 1,426 full-suite tests passed; 589 numerical comparisons matched; 373 source checks completed; eight Explore links and light/dark desktop/mobile scenarios were reported successful. September and longer-exception-list July were reported to fit on one A4 landscape sheet. **Overall acceptance: 47 PASS / 3 PARTIAL** for missing approved company targets, official amber thresholds and unmeasured two-minute usability. These are implementation-report claims, not an independent rerun by the README editor.

See linked per-task documentation for calculation methods, permissions, scope, reproducible checks and screenshots. Test results do not constitute production certification or managerial approval.

## Project structure and documentation

| Path | Purpose |
| --- | --- |
| `03_Data/` | Preserved source CSV/Excel exports and official dictionaries/contracts. |
| `src/etl.py`, `src/warehouse.py`, `src/pipeline.py` | ETL, warehouse and pipeline entry points. |
| `src/reporting_remediation.py`, `src/reporting_quality.py` | Corrected reporting layer and quality revalidation. |
| `sql/dq/`, `sql/metrics/`, `sql/dashboard/` | Original quality checks, 28 governed metrics and dashboard SQL. |
| `src/company_reporting.py`, `src/workforce_privacy.py` | Authorized aggregate reporting and inference-disclosure protection. |
| `app.py`, `pages/`, `assets/`, `src/company_dashboard.py` | Streamlit/Plotly application, navigation and shared styling. |
| `pages/4_Attrition.py`, `src/attrition_metrics.py`, `src/attrition_reporting.py`, `src/attrition_charts.py` | PQ-07 attrition page, governed reporting logic and chart rendering. |
| `src/budget_reporting.py`, `src/budget_privacy.py` | PQ-10 reporting and cross-metric disclosure protection modules. |
| `src/budget_warehouse.py` | PQ-10 additive budget warehouse preparation entry point. |
| `pages/12_Executive_scorecard.py`, `src/scorecard_reporting.py`, `src/scorecard_metrics.py`, `src/scorecard_ui.py`, `assets/scorecard.css` | PQ-15 executive page, governed KPI assembly, formatting, target/status display and A4 print styling. |
| `tests/`, `scripts/` | Regression suites, reconciliation and browser evidence utilities. |
| `phase-1/`, `phase-2/`, `phase-3/` | Standalone task review guides and safely relocated narratives/evidence; no application copies. |
| `docs/` | Shared remediation, runtime-dependent task narratives, retained evidence bundles and restructuring verification. |
| `data/`, `data/logs/` | Original/local generated databases, retained private reporting history and verification output; most generated content is ignored. Selected foundation receipts are versioned. |
| `.streamlit/`, `requirements.txt`, `requirements-dev.txt`, `pytest.ini` | Runtime presentation/network defaults, pinned runtime/browser dependencies and test discovery settings. |

- [PQ-01 evidence](data/logs/pq01_verification.json) and [contract notes](phase-1/docs/task-documentation/data_contract_notes.md).

- [PQ-02 star schema](docs/pq02_star_schema.md).

- [PQ-03 data-quality checks](phase-1/docs/task-documentation/pq03_data_quality.md).

- [Company-data remediation and limitations](docs/company_data_remediation.md).

- [PQ-04 governed metrics](phase-1/docs/task-documentation/pq04_governed_metrics.md), [metric audit](phase-1/docs/reports/pq04_metric_audit.csv), [manual checks](phase-1/docs/task-documentation/pq04_manual_verification.md) and [metric availability issues](phase-1/docs/task-documentation/PQ04_Metric_Data_Availability_Issues.md).

- [PQ-05 workforce dashboard](phase-1/docs/task-documentation/pq05_workforce_dashboard.md).

- [PQ-06 attendance/leave decisions and acceptance](phase-2/docs/task-documentation/pq06_attendance_leave.md), with [implementation and evidence guidance](phase-2/README.md#pq-06-attendance--leave-trends).

- [PQ-07 attrition dashboard and verification](phase-2/docs/task-documentation/pq07_attrition.md).
- [PQ-08 team productivity methodology and evidence](phase-2/docs/task-documentation/pq08_team_productivity.md).
- [PQ-09 payroll reconciliation](phase-2/docs/task-documentation/pq09_payroll_cost.md).
- [PQ-10 methodology](phase-2/docs/task-documentation/pq10_budget_vs_actual.md), [final acceptance](phase-2/docs/task-documentation/pq10_final_acceptance.md), [36-row privacy/source audit](docs/evidence/pq10/acceptance/noncomparable_36.csv) and [verification summary](docs/evidence/pq10/verification.json).
- [PQ-11 profit/loss methodology, acceptance and learning report](phase-3/docs/task-documentation/pq11_profit_loss.md), [financial tie-out](docs/evidence/pq11/financial_tie_out.csv) and [independent verification](docs/evidence/pq11/verification.json).
- [PQ-12 receivables and cash-flow methodology, acceptance and learning report](phase-3/docs/task-documentation/pq12_receivables_cash_flow.md), [independent financial checks](docs/evidence/pq12/verification.json) and [exact comparisons](docs/evidence/pq12/financial_checks.csv).
- [PQ-13 cross-department impact, formulas and acceptance](docs/pq13_cross_department.md), [reference reconciliation](docs/evidence/pq13/reconciliation.json) and [authorized department comparison](docs/evidence/pq13/department_comparison.csv).

- [PQ-14 AI signals and evidence](phase-3/docs/task-documentation/pq14_ai_signals.md), [PQ-14 evidence](docs/evidence/pq14/).

- [PQ-15 latest correction report](docs/pq15_final_correction.md), [earlier enhancement](docs/pq15_executive_enhancement.md), [original eighteen-part scorecard handoff](docs/pq15_executive_scorecard.md), and [PQ-15 evidence](docs/evidence/pq15/).

## Phase 1 acceptance corrections — October 24, 2026

The [requirement matrix](phase-1/docs/task-documentation/pq05_workforce_dashboard.md#phase-1-acceptance-audit--24-october-2026) documents the supplied PQ-01–PQ-05 Goal, Use, Step, Core, Level-up, Watch and Deliver requirements. At that checkpoint, Core completion was **2/2, 2/2, 2/2, 1/2, 2/2**; each task's Level-up was implemented and tested. PQ-04's remaining core requirement was blocked by source limitations: all 28 views executed, but only 26 produced numeric **current company-feed** outputs. M27 had no accepted current prediction batch, and M28's 60 eligible forecasts had no matching actual headcounts. **PQ-07 subsequently added an explicitly historical, independently validated M27 group-level view without changing the current-feed status.**

M26's historical anomaly metric retains accepted prior scored events even after expiration from the current feed; its SQL/formula was not altered. At that checkpoint, 36 historical/provisional groups calculated. **DQ-C11 remains NOT_EVALUATED**. At that **October 24 checkpoint**, the corrected reporting gate was **BLOCK**, including an **INR 18,450 June financial discrepancy**. The discrepancy was subsequently corrected with source evidence and all 18 payroll months reconciled in the PQ-09/PQ-10 reporting generation; the current AI-feed quality gate remains separately blocked. M20/M21 were valid for the supported September snapshot; unsupported company outputs remained explicitly unavailable.

The optional incremental pipeline atomically merges affected months while reusing unchanged validated records/decisions; reference changes, cross-month duplicates or cache tampering invalidate affected decisions. Mixed-date risk batches are **not** partitioned to manufacture current-feed acceptance; source/hash scans and lineage remain mandatory. Example using a separate database:

```powershell
.\.venv\Scripts\python.exe -m src.pipeline --database data/incremental_review.duckdb --evidence-dir data/logs/incremental_review --batch-date 2026-09-30 --incremental
```

The command returns exit code **1** for a genuine critical quality failure. ETL-only mode is `python -m src.etl --mode incremental`; full mode is default. Fiscal reporting tables `dw.dim_date_fiscal` and `reporting.dim_date_fiscal` use an April-start financial year/quarter. The Phase 1 acceptance run passed **57 focused tests** and **892 full-regression tests**, with subsequent fiscal compatibility checks (three tests; counts may overlap). Browser and evidence files are in `data/logs/phase1_acceptance_20261024/`.

## Limitations, status and next steps

- **Not production-certified:** I have not completed organizational SSO approval, centralized roles or production identity integration. I deployed the PQ-19 Metrics API to Render at https://pulseiq-9byx.onrender.com; it is a free-plan service and not production-certified.
- **Quality boundaries remain distinct:** the current latest reporting generation `0aee55ac9cac47c1b3ad0e06fd34f970` is `BLOCK` with 12 PASS / 1 FAIL / 0 ERROR / 1 NOT_EVALUATED. Its DQ-C01 result reports a June 2026 payroll-to-ledger difference of INR 18,450.00 across 452 rows. Older generation `508b105518df49aa837a0bf9d593ee1c` remains a distinct verified snapshot with 13 PASS / 0 FAIL / 0 ERROR / 1 NOT_EVALUATED. Reports identify which generation they use and show the current latest status separately; one generation's counts must not be applied to another.
- **Disclosure protection is intentional:** small or inferable workforce/payroll/attrition results are withheld even for authenticated local users. PQ-10's 41 privacy-protected observations must not be reconstructed using other released totals.
- **PQ-10 target/source limitations:** nine task-completion source targets are absent; source D10 also lacks an appropriate team/sprint actual for the target comparison. Additional source limitations and 27 supplementary numeric pooled actuals are explained in the acceptance report. No approved budget revision history is supplied; scenario analysis is explicitly hypothetical.
- **Git publication is manual:** dated task reports retain historical branch/staging notes. This documentation task began on `chore/phase-wise-repository-structure`; it performs no commits, pushes, merges or branch operations. Consult the restructuring report for the final inspected state.
- **Present development status:** PQ-01 through PQ-18 are complete. I completed the PQ-19 API, lineage and deployment files; the Render service is live at https://pulseiq-9byx.onrender.com. The later PQ-15 runtime correction is documented and verified in its own archived receipts; original company-target/policy/usability requirements remain PARTIAL. Current restructuring checks are reported separately. Obtain matching forecast actuals and the missing Finance headline references before asserting those unavailable outcomes.
- **Phase 4 status:** PQ-16 remains a release candidate; PQ-17/PQ-18 are complete; I completed PQ-19 with the Metrics API live at https://pulseiq-9byx.onrender.com; PQ-20 is not implemented. I do not claim production certification.

### PQ-14 — AI Signals

The **AI Signals** page ranks retained historical anomalies by estimated INR
exposure, protects small categories, compares authorized actual history with
the supplied model outlook and displays the original **80% range**. Every AI
chart visibly says **AI-generated, for human review**. Historical exposure is
**INR 31,421,239.07** across 184 payroll flags; 221 attendance flags have no
monetary estimate. These are estimated review leads, not confirmed losses.

All 72 forecasts cover October 2026–March 2027; actuals end September 2026.
The monthly error table and CSV therefore retain `AWAITING_ACTUAL` and blank
errors. No observed MAE/MAPE, confidence claim or historical backcast is invented.
Current AI-feed restrictions and global `BLOCK` remain. See the
[source audit, formulas, verification and local demonstration](phase-3/docs/task-documentation/pq14_ai_signals.md)
and [PQ-14 evidence](docs/evidence/pq14/).

### PQ-15 — Executive Company Health Scorecard

Select **Executive Company Health** in the private Streamlit navigation. The page provides an eight-card, decision-oriented executive summary for a selected reporting month. Every card retains a governed **Value → Target (or a truthful availability label) → Trend → Status/decision signal → Explore** structure, with links to the existing detailed dashboards. The same executive scorecard is intended to print on **one A4 landscape page**, not as four additional charts or a multipage report.

**Eight September 2026 headline actuals** (from the documented scorecard evidence; not forecasts):

| Governed metric | Company value | Context |
| --- | ---: | --- |
| M01 Headcount | 441 | Month-end company workforce; growth is context-dependent. |
| M05 Rolling annual attrition | 13.88% | Trailing 12-month rate; M04 monthly department checks are a *separate* comparison. |
| M13 Attendance | 95.19% | Company actual; official operational targets apply at department grain. |
| M22 Task completion | 85.63% | Governed sample-task feed, not necessarily total company delivery. |
| M09 Employer payroll cost | INR 55,519,621.87 | Employer cost, with a separately labelled department-budget analysis. |
| M17 Net profit | INR 14,985,979.13 | Includes interest income per source definitions. |
| M18 Operating margin | 18.67% | Official dictionary name; calculated as net profit ÷ revenue, not conventional EBIT margin. |
| M21 Overdue receivables | INR 27,110,866.00 | Only the 30 September 2026 snapshot exists; no defensible MoM trend. |

**Official department target and budget checks for September 2026** (as reported by the PQ-15 enhancement/correction; recalculate with the live selected-month data):

| Supporting comparison | Achieved / within | Missed / over | Not evaluated |
| --- | ---: | ---: | ---: |
| M13 department attendance targets | 7 | 2 | 1 |
| M22 department task-completion targets | 9 | 0 | 1 |
| M04 **monthly** attrition targets (supporting M05 only) | 8 | 0 | 2 |
| M09 department payroll **budgets** (not `kpi_targets`) | 7 | 3 | 0 |

The interactive cards list missed/overspending departments with actual-versus-target or actual-versus-budget evidence and provide Explore links to the corresponding detail pages. The original source has **department targets for four operational metrics**, **no approved company-level goals**, and **no official company amber warning bands**. The interface therefore cannot honestly certify company-level green/amber/red compliance. Supporting department results are **not** company target statuses, and historical/suppressed values are never invented. The overall AI-feed quality `BLOCK` also remains; this is **authenticated internal review**, not a public production release.

**Reported PQ-15 correction evidence:** 1,426 full-suite tests passed; 589 independent numerical matches; 373 source checks; eight working detail links; light/dark desktop/mobile verification; and single-page A4 landscape proofs for September and July. The latest reported requirement matrix remains **47 PASS / 3 PARTIAL** (company goals, official amber thresholds, and empirical two-minute usability). These results were provided in the task handoff; they were not rerun by the author of this README.

**Latest documented runtime status:** The later [runtime correction report](docs/pq15_runtime_import_fix.md) and [acceptance receipt](docs/evidence/pq15/runtime/acceptance.json) supersede the earlier unresolved `summary_html` import warning. A long-lived worker cached an older UI module; the scoped reload guard and two real-page initialization tests address that lifecycle case. The archived receipt reports **1,428 full-suite passes**, **66 focused passes**, eight cards in the previously failing server and light/dark browser/A4 checks. Those are historical task results, not a fresh browser run for this documentation change. Original company-goal, amber-policy and empirical-usability requirements remain PARTIAL.

**Relevant documentation:** [latest correction](docs/pq15_final_correction.md) · [enhancement report](docs/pq15_executive_enhancement.md) · [source and company-target audit](docs/pq15_final_acceptance_audit.md) · [original 18-section handoff](docs/pq15_executive_scorecard.md) · [evidence](docs/evidence/pq15/).

**Local run:** from the repository root, refresh private reporting verification only if required by its 24-hour freshness rule, then launch:

```powershell
.venv\Scripts\python.exe -m src.local_dashboard --port 8535 --reuse-credential
```

If port 8535 is already in use, first identify the existing process and stop only the old project instance, or select another free port, such as `--port 8536`. Never expose the local-owner launcher on a public interface. Review the rendered page and the A4 output before Git publication.

## PQ-16 Monthly Report Builder (release candidate)

PQ-16 Core acceptance was verified on 16 November 2026, including supported-month generation, the Windows monthly task, and a clean-copy setup. This remains an owner preview; the current reporting gate is BLOCK and no production certification is claimed. See the [final acceptance record](docs/pq16_report_builder_acceptance.md).

Build a monthly management workbook from the project root:

```powershell
.venv\Scripts\python.exe -m src.monthly_report --month 2026-09
```

The command writes `data/logs/pq16_candidate/PulseIQ_Monthly_Report_2026-09.xlsx`. Use `--output <path>` to select another destination. Existing workbooks are protected from accidental replacement; pass `--overwrite` only when replacement is intended. An existing checkout may use the repository-relative September fixture at `data/logs/pq16_candidate/service_outputs_2026-09.pkl` after checking its month, generation integrity, and 24-hour freshness. A fresh clone without that local fixture queries the governed services. The fixture cannot be relabelled for another month.

For other months, the command authenticates to the selected reporting generation, validates the five service-output schemas and requested period, checks month availability in all five governed services, and reports a service-by-service coverage error if any service lacks the month. Missing metric values are labelled **Unavailable**; they are not replaced with zero. Supply `--generation <32-character-id>` to select a generation explicitly; otherwise the current `data/remediation/latest.json` generation is used. A generation older than 24 hours is rejected by the existing CompanyService freshness rule. Generate or refresh a private reporting generation with the documented remediation command when due; inspect its data-quality gate before distributing a workbook. A `BLOCK` gate remains visible in the workbook and is not a certification. The Data Quality and Metadata sheets show the generation used alongside the verified current latest generation, so historical fixture results cannot be mistaken for latest results.

The Executive Summary uses wrapped, print-fitted KPI cards and source-derived takeaways. Report section sheets print landscape one page wide, and charts have space reserved between report blocks to prevent overlap. The **Data Quality** worksheet includes the governed status counts, check-level results, exceptions, limitations and the exact **Owner preview; not production certified** disclaimer. DQ-C11 remains `NOT_EVALUATED` when accepted current AI inputs are absent or stale. The builder stages each workbook in the destination directory, reopens it to validate its sheet structure, and publishes without replacing an existing destination. A concurrent destination collision fails safely; temporary files are cleaned up after failed generation. `--overwrite` explicitly allows replacing a workbook.

The verified `508b105518df49aa837a0bf9d593ee1c` generation has common payroll, budget, P&L and receivables coverage from April 2025 through September 2026. It reports BLOCK with 13 PASS / 0 FAIL / 0 ERROR / 1 NOT_EVALUATED. The current latest generation `0aee55ac9cac47c1b3ad0e06fd34f970` reports BLOCK with 12 PASS / 1 FAIL / 0 ERROR / 1 NOT_EVALUATED; DQ-C01 records the June 2026 INR 18,450.00 difference. These snapshots are distinct. August and September 2026 reports were verified against the explicitly selected 508 generation and disclose the current latest status separately. October 2026 is unavailable in all five catalogs for the supported generations, so report creation fails with a coverage message and does not leave an October workbook. See the [PQ-16 acceptance record](docs/pq16_report_builder_acceptance.md) for exact commands and generated-workbook checks.

Receivables ageing and collection priority describe the service snapshot cut-off, currently September 30, 2026; they are not historical ageing for earlier selected months. Payroll period cut-off and the snapshot cut-off are shown separately. The P&L report explains that its README headline reference tie-out is blocked due to absent comparable reference figures, which does not indicate a numerical mismatch.

### Windows setup and dashboard packaging

For a fresh Windows clone, run this repository-provided setup helper from PowerShell. The process-scoped execution-policy option avoids changing the machine policy:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup_pulseiq.ps1
```

It creates `.venv` if needed, installs the pinned runtime dependencies, builds private reporting data, prepares the additive PQ-10 warehouse, and leaves credentials in the ignored `data/remediation/` directory. If the Python launcher is unavailable, pass `-PythonPath <python.exe>` to identify an installed Python 3.12+ executable. Start the existing integrated dashboard with:

```powershell
.venv\Scripts\python.exe -m src.local_dashboard
```

The setup helper supports `-SkipReportingData` when private data already exists and `-StartDashboard` to launch the existing dashboard after setup. A newly built generation can legitimately be BLOCK; setup does not weaken its source-quality rules. Run it only from a trusted local clone. Do not copy `data/remediation/owner_token.txt`, private DuckDB files, or local disclosure history into a release archive. The repository, requirements files, preserved source data, existing Streamlit app, and setup helper are the package; no second dashboard is created.

### Windows monthly scheduling

The included runner refreshes the private reporting generation (the governed services reject verification older than 24 hours), rebuilds the additive PQ-10 warehouse for that generation, and then attempts the previous calendar month's workbook using live services. It forces `--no-fixture` because a saved fixture must not outlive its own generation freshness window. Output and errors go under `data/logs/monthly_reports/`:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\run_previous_month_report.ps1
```

To register a Task Scheduler task for 8:00 a.m. local time on the first day of each month, then inspect, run, disable, or remove it:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\manage_monthly_report_task.ps1 -Mode Register
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\manage_monthly_report_task.ps1 -Mode Inspect
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\manage_monthly_report_task.ps1 -Mode Run
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\manage_monthly_report_task.ps1 -Mode Disable
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\manage_monthly_report_task.ps1 -Mode Unregister
```

Change the schedule with `-At '07:30'`, or the task name with `-TaskName 'My-PulseIQ-Report'`. Registration creates a day-1 monthly CalendarTrigger for all twelve months at the configured local time. The task uses the registering Windows account with an interactive token and least privilege; that account must be logged on when the task runs. Registering/unregistering modifies only the named Task Scheduler task. The task refreshes data using the project virtual environment and repository root; no token is placed in task arguments or logs. If the requested prior month is unavailable, the CLI logs a clear failure and returns a nonzero exit code instead of producing a relabelled workbook.
