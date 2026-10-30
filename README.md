# PulseIQ Analytics

PulseIQ Analytics turns the supplied **Zenith Nova Technologies** workforce, attendance, payroll, finance, and productivity exports into reproducible business analysis. **PQ-01 through PQ-07** cover ingestion, a DuckDB star-schema warehouse, data-quality detection and remediation, 28 governed metric views, and interactive Streamlit dashboards for workforce, attendance and leave, and attrition analytics.

```text
Original CSV / Excel (preserved)
  → PQ-01: ETL, validation, and quarantine
  → PQ-02: DuckDB star-schema warehouse
  → PQ-03: 14 source quality checks
  → Traceable remediation and reporting-data revalidation
  → PQ-04: 28 governed SQL metric views + workforce mix views
  → PQ-05: Streamlit / Plotly workforce dashboard
  → PQ-06: Attendance and leave analytics dashboard
  → PQ-07: Actual attrition analytics + labelled historical predicted risk
```

The default **Cleaned Company Data** dashboards support internal review of validated, authorized workforce aggregates; **Synthetic Demonstration** is separate. The project is **not production-certified**. Original source-quality history remains **BLOCK (1 PASS / 13 FAIL)**; the corrected reporting layer's latest reported quality status is **BLOCK (12 PASS / 1 FAIL / 1 NOT_EVALUATED)**. The unresolved finance issue and current AI-feed freshness/evaluation limitation remain open; these do not invalidate separately verified workforce data or authorized historical analyses. See [remediation and limitations](docs/company_data_remediation.md).

## Run locally

Use Python **3.12 or newer** (the pinned privacy solver requires it). Project verification has used Python **3.13.5**. In PowerShell, from the repository root:

```powershell
# Create a fresh virtual environment if you do not already have one.
py -3 -m venv .venv

# Activate the environment and install the project dependencies.
. .\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt

# Build the private reporting database and local owner credential.
python -m src.reporting_remediation

# Start the localhost-only dashboard.
python -m src.local_dashboard
```

Open <http://127.0.0.1:8501>. Direct interpreter commands do not require PowerShell activation or execution-policy changes. If port 8501 is occupied, the existing launcher supports `--port 8511`:

```powershell
python -m src.local_dashboard --port 8511
```

The remediation command builds a new private reporting database with ingestion, warehouse construction, original data-quality evaluation, source-evidenced corrections, reporting checks and reconciliation. It does **not** rewrite supplied sources or the original historical database. Refresh when verification becomes more than 24 hours old.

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
git clone https://github.com/<owner>/PulseIQ.git
cd PulseIQ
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
python -m src.reporting_remediation
```

This creates the private reporting database under `data/remediation/`, validates the source data, executes the existing data-quality checks, rebuilds the reporting warehouse, and generates the local-owner credential used by the localhost-only launcher. The repository remains private; no credentials are committed.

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
python -m src.reporting_remediation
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
- The project is not production-certified: some source-quality issues, AI-feed limitations, and finance exceptions remain explicitly documented in the project docs.

### Known limitations

- The repository remains private and is not intended for public deployment.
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
| **PQ-08** | Team Productivity page: governed velocity, cycle time and on-time delivery; blocked, reopened and overdue work; team/sprint filters, three numerical findings and fair-comparison context across 16 teams and 38 sprints. See [definitions, two-team verification and desktop/mobile evidence](docs/pq08_team_productivity.md). |

### PQ-05 — Workforce dashboard

**Default company scope:** January–September 2026, ending September 30, 2026. Verified reporting figures: **441 employees** at period end, **398** at opening, **80 hires**, **37 exits**, and **+43 employees (+10.8%)** growth. Results are calculated for the selected scope, not hardcoded.

| CEO question | Default company answer |
| --- | --- |
| Current headcount | **441** at September month end. |
| Workforce change | Nine monthly headcounts; **+43 (+10.8%)** over the period. |
| Largest department | Engineering leads with **167**; smaller protected categories are combined where required. |
| Location mix | Tier 1 **404**, Tier 2 **26**, Tier 3 **11**. |
| Work mode | Hybrid **199**, Onsite **145**, Remote **97**. |

Date and department filters govern the selected scopes. Unsupported small or inferable counts are not estimated. See [PQ-05 methodology and screenshots](docs/pq05_workforce_dashboard.md).

### Phase 1 mini challenge — Hiring-to-Exit Ratio

The supplementary **Hiring-to-Exit Ratio** is **M02 hires ÷ M03 exits** for the same selected months, departments and governed population. It is a **custom metric**, not a modification of the 28 official views, and is implemented in [`sql/custom/hiring_to_exit_ratio.sql`](sql/custom/hiring_to_exit_ratio.sql) as `reporting_custom.hiring_to_exit_ratio`.

Aggregate scopes use **sum of hires ÷ sum of exits** (not the average of monthly ratios). If exits are zero, the result is **Not defined**. Both input counts must pass privacy restrictions, including complementary and retained disclosure checks. For January–September 2026, all departments: **80 ÷ 37 = 2.162162…**, displayed as **2.16 hires per exit**. This is a verified calculation, not an assertion of project-owner sign-off.

Evidence: [KPI](docs/screenshots/pq05_phase1_acceptance_20261024/hiring_to_exit_ratio.png) · [Full dashboard](docs/screenshots/pq05_phase1_acceptance_20261024/workforce_desktop.png).

### PQ-06 — Attendance and leave analytics

The attendance/leave dashboard separates observed attendance, lateness, overtime and approved leave metrics, using governed inputs and existing disclosure protection. The previously verified **January–September 2026** company-level scope showed:

- **93.9104% attendance rate**.
- **4,918 late arrivals**.
- **3,855 approved leave days**.

Where broader sensitive rates were not authorized, the dashboard supplied explicitly scoped, authorized alternatives rather than implying they represented the entire company: **7.1404% late rate for September 2026 (company-month only)** and **174.0 overtime hours for Operations & IT in September 2026 (department-month only)**. These values must not be compared as though they share identical populations and time windows. Remaining restrictions reflect existing quality/privacy rules; absent or withheld company-wide results are not fabricated.

PQ-06 was reviewed with focused tests, independent SQL reconciliation, and desktop/mobile browser checks before being merged. Existing project-level finance/AI quality limitations remain open.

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

1. **Engineering:** 21 of 57 exits (**36.8%**); weighted monthly attrition **1.1382%**, compared with **1.1676%** overall.
2. **October 2025:** 10 exits and **2.5381%** attrition, highest among the seven authorized nonzero monthly observations; restricted months cannot be ranked.
3. **Tenure:** 39 of 57 exits (**68.4%**) were among employees with 1 to under 5 years of tenure. This is an exit distribution, **not** a tenure-specific attrition rate.

PQ-07's last reported checks passed **90/90 focused tests**, **1/1 presentation AppTest**, and **154 independent numerical comparisons without mismatch**. Desktop (1440px), mobile (390px), and local-owner browser checks reported seven functioning charts and no browser errors. The previously completed **1,041-test full regression** was **not rerun after the final historical-risk correction**; do not misrepresent it as post-correction evidence.

Evidence: [PQ-07 methodology and verification](docs/pq07_attrition.md) · [Desktop dashboard](docs/screenshots/pq07_historical_20261027/attrition_desktop.png) · [Mobile dashboard](docs/screenshots/pq07_historical_20261027/attrition_mobile.png).

## Verification

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m pip check

# Optional browser evidence, with local dashboard running:
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe scripts/capture_company_dashboard.py
```

**Historical verification evidence (not all from the same code revision):**

- Phase 1 mini challenge: **261 tests passed**, 0 failures/errors/skips (547.04 seconds); screenshots and evidence in `data/logs/mini_challenge_20261024/`.
- Full repository regression on October 23: **831 passed**; subsequent Phase 1 acceptance full regression: **892 passed**, 0 failures/errors/skips (1,663.73 seconds), plus 80 targeted tests and a two-test presentation recheck.
- PQ-06: final reported **1,020 tests passed** with 2,191 independent SQL comparisons, plus browser/privacy verification.
- PQ-07 initial implementation: **1,041-test full regression passed** with 141 initial SQL checks; final targeted historical-prediction correction: **90 focused tests, one presentation test, and 154 numerical comparisons passed**, with no final full-regression rerun.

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
| `tests/`, `scripts/` | Regression suites, reconciliation and browser evidence utilities. |
| `docs/`, `data/logs/` | Methodology, screenshots and local evidence. |

- [PQ-01 evidence](data/logs/pq01_verification.json) and [contract notes](docs/data_contract_notes.md).
- [PQ-02 star schema](docs/pq02_star_schema.md).
- [PQ-03 data-quality checks](docs/pq03_data_quality.md).
- [Company-data remediation and limitations](docs/company_data_remediation.md).
- [PQ-04 governed metrics](docs/pq04_governed_metrics.md), [metric audit](docs/pq04_metric_audit.csv), [manual checks](docs/pq04_manual_verification.md) and [metric availability issues](docs/PQ04_Metric_Data_Availability_Issues.md).
- [PQ-05 workforce dashboard](docs/pq05_workforce_dashboard.md).
- PQ-06 attendance/leave dashboard and evidence: see the existing task-specific files in the repository.
- [PQ-07 attrition dashboard and verification](docs/pq07_attrition.md).

## Phase 1 acceptance corrections — October 24, 2026

The [requirement matrix](docs/pq05_workforce_dashboard.md#phase-1-acceptance-audit--24-october-2026) documents the supplied PQ-01–PQ-05 Goal, Use, Step, Core, Level-up, Watch and Deliver requirements. At that checkpoint, Core completion was **2/2, 2/2, 2/2, 1/2, 2/2**; each task's Level-up was implemented and tested. PQ-04's remaining core requirement was blocked by source limitations: all 28 views executed, but only 26 produced numeric **current company-feed** outputs. M27 had no accepted current prediction batch, and M28's 60 eligible forecasts had no matching actual headcounts. **PQ-07 subsequently added an explicitly historical, independently validated M27 group-level view without changing the current-feed status.**

M26's historical anomaly metric retains accepted prior scored events even after expiration from the current feed; its SQL/formula was not altered. At that checkpoint, 36 historical/provisional groups calculated. **DQ-C11 remains NOT_EVALUATED**. The corrected reporting quality gate remains **BLOCK**, including the unresolved **INR 18,450** June financial discrepancy. M20/M21 were valid for the supported September snapshot; unsupported company outputs remained explicitly unavailable.

The optional incremental pipeline atomically merges affected months while reusing unchanged validated records/decisions; reference changes, cross-month duplicates or cache tampering invalidate affected decisions. Mixed-date risk batches are **not** partitioned to manufacture current-feed acceptance; source/hash scans and lineage remain mandatory. Example using a separate database:

```powershell
.\.venv\Scripts\python.exe -m src.pipeline --database data/incremental_review.duckdb --evidence-dir data/logs/incremental_review --batch-date 2026-09-30 --incremental
```

The command returns exit code **1** for a genuine critical quality failure. ETL-only mode is `python -m src.etl --mode incremental`; full mode is default. Fiscal reporting tables `dw.dim_date_fiscal` and `reporting.dim_date_fiscal` use an April-start financial year/quarter. The Phase 1 acceptance run passed **57 focused tests** and **892 full-regression tests**, with subsequent fiscal compatibility checks (three tests; counts may overlap). Browser and evidence files are in `data/logs/phase1_acceptance_20261024/`.

## Limitations and next steps

- This is **not production-certified**: organizational SSO approvals, scheduled automatic refresh and production identity integration are not implemented.
- The **June finance source discrepancy** and current AI-feed quality/freshness limitation remain unresolved. The separate, labelled **historical September 30 risk snapshot** is not a replacement for a valid current prediction feed.
- Some low-count and inferable workforce metrics are deliberately suppressed under applicable minimum-group and disclosure-history rules, even for authenticated users.
- PQ-07 has passed reported implementation checks but, as of the supplied evidence, **Git staging/commit/PR/merge for PQ-07 had not yet been completed**. Git publication remains a manual project-owner action. No claim of full project completion or production approval is made.

## PQ-09 — Payroll Cost & Reconciliation

The authenticated **Cleaned Company Data** payroll page uses governed M07–M09 and official department-month M10. Multi-month filters show the selected-period extension: total employer cost divided by distinct verified payroll employees over the whole selection. It adds monthly trends, department/role comparisons, numerical findings and an exact company-month reference comparison. The default January–September 2026 employer cost is **INR 454,911,413.80**; all **54** monthly monetary comparisons match the authorized PQ-09 key. Departmental totals are independently source-verified; that key supplies no departmental reference.

The corrected reporting generation reconciles all 18 payroll months to the ledger, including the source-backed June correction already implemented before PQ-09. Earlier historical notes about the unresolved June difference describe older generations. Originals remain preserved, and the current AI-feed gate remains `NOT_EVALUATED` / global `BLOCK`. All ten default department groups pass the official five-employee rule and the additional individual-payroll protection checks. The previous historical-count uncertainty rule was an extra engineering safeguard; it is no longer used to suppress otherwise safe M10 values. Fixed monetary blocks, complementary role pools, authentication and signed history remain enforced.

See [PQ-09 definitions, reconciliation and acceptance](docs/pq09_payroll_cost.md). For local inspection while preserving the existing owner credential:

```powershell
.venv\Scripts\python.exe -m src.local_dashboard --port 8529 --reuse-credential
```

No individual salary route or production certification is provided. Git publication remains a manual project-owner action.

## PQ-10 — Budget vs Actual & KPI Targets

The authenticated page compares the original source payroll budget with validated M09 employer cost, ranks INR and percentage variances, and evaluates monthly attendance, overtime, attrition and task-completion targets. All ten existing financial groups display actual values. January–September 2026 actual is **INR 454,911,413.80**, against **INR 456,396,000.00** budget; variance (actual minus budget) is **INR −1,484,586.20**. Missing targets are excluded from scoring, and a clearly labelled hypothetical baseline panel addresses hiring-freeze interpretation without inventing a revision.

Prepare the additive, validated warehouse with `.venv\Scripts\python.exe -m src.budget_warehouse`, then use the existing local dashboard launcher above. Source data, prior signed generations and owner credentials are preserved. See [PQ-10 definitions, privacy review and acceptance](docs/pq10_budget_vs_actual.md) and [aggregate evidence](docs/evidence/pq10/verification.json). Global AI quality limitations and the internal-review boundary remain unchanged.
