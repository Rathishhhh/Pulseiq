# PulseIQ Analytics

PulseIQ Analytics turns the supplied Zenith Nova Technologies workforce,
attendance, payroll, finance and productivity exports into reproducible business
analysis. PQ-01 through PQ-05 provide ingestion, a DuckDB warehouse, data-quality
detection, evidence-based remediation, 28 governed metrics and an interactive
Streamlit workforce dashboard.

```text
Original CSV / Excel (preserved)
  → PQ-01 ETL, validation and quarantine
  → PQ-02 DuckDB star-schema warehouse
  → PQ-03: 14 source quality checks
  → Traceable remediation and reporting-data revalidation
  → PQ-04: 28 governed SQL metric views + reconciled workforce mix views
  → PQ-05: Streamlit / Plotly workforce dashboard
```

The default **Cleaned Company Data** dashboard supports internal review of
validated workforce aggregates. It is not production-certified. Unresolved
financial/AI dependencies remain unavailable where relevant; they do not turn
verified workforce results into missing data. Original quality history remains
**BLOCK, 1 PASS / 13 FAIL**. See [remediation and limitations](docs/company_data_remediation.md).

## Run locally

Use Python 3.12 or newer (required by the pinned privacy solver); verification
uses Python 3.13.5. Run from this repository
in PowerShell. To create a fresh environment, use your installed Python
interpreter (the verified installation on this Windows machine is shown):

```powershell
& 'D:\Anaconda navigator\python.exe' -m venv .venv
```

For this checkout's existing environment, start here:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m src.reporting_remediation
.\.venv\Scripts\python.exe -m src.local_dashboard
```

Open <http://127.0.0.1:8501>. Direct interpreter commands work without activating
PowerShell scripts or changing execution policy. The Windows Store `python`/`py`
aliases were unavailable in the verification shell; the explicit paths above
were used. Use `.\.venv\Scripts\python.exe -m src.local_dashboard --port 8511`
if port 8501 is occupied.

The remediation command runs ingestion, warehouse construction, original DQ,
remediation, all reporting checks and independent verification on a new private
database. It never rewrites the supplied sources or main historical database.
Every build preserves reconciliation, exceptions and correction provenance.
Rebuild when verification becomes more than 24 hours old.

The local launcher binds **127.0.0.1 only**, rotates the private owner credential,
and enables automatic local access without copying a token. It rejects automatic
access for forwarded/proxy-marked requests or non-loopback Host/Origin. Do not
publish or reverse-proxy this local-owner launcher. Externally bound deployments
retain explicit authentication; production SSO and organizational approvals are
not implemented. Secrets, databases and persistent disclosure history are ignored
under `data/remediation/`; do not delete history to change suppression.

## What is implemented

| Task | Result |
| --- | --- |
| PQ-01 | All 29 feeds ingested; official contracts and opt-in dictionary types checked; 62,770 incoming = 62,320 accepted + 450 quarantined. Warnings without an official contract remain explicit. |
| PQ-02 | 11 dimensions and 12 facts; employee-key history and event attribution; primary-key, relationship and row reconciliation checks. Unproven identities/history remain exceptions. |
| PQ-03 | All 14 original SQL checks and history preserved; 11 planted categories verified against original data. Recoverable corrections have source evidence; invalid/stale inputs are quarantined or excluded. |
| PQ-04 | All 28 official definitions and complete catalog retained; independent Python/Decimal calculations and five worked company checks. The five completed synthetic owner checks remain intact. Workforce counts use the dictionary minimum of five people, with complementary and repeated-query protection. |
| PQ-05 | Five visible CEO questions, dynamic KPIs, monthly trend, department/location/work-mode charts, optional levels, department/date filters and numerical insights below charts. Arial, navy/blue/orange styling and responsive mobile layout. Synthetic Demonstration remains clearly separate. |

Default company scope: **January–September 2026**, closing at **30 September 2026**.
The governed result is **441 employees**, opening **398**, **80 hires**, **37 exits**,
and **+43 (+10.8%)** growth. The dashboard recalculates these values from its
selected scope; no business result is hardcoded in presentation code.

| CEO question | Default company answer |
| --- | --- |
| How many employees do we currently have? | 441 at September month end. |
| How has our workforce changed over time? | All nine monthly headcounts shown; +43 employees (+10.8%) during the period. |
| Which departments have the largest workforce? | Engineering leads with 167; smaller protected categories are combined in Other. |
| How is our workforce distributed across location tiers? | Tier 1: 404; Tier 2: 26; Tier 3: 11. |
| How is our workforce distributed by work mode? | Hybrid: 199; Onsite: 145; Remote: 97. |

Filters apply to ending-month stock/mix and selected-period hires/exits.
Unsupported small or inferable counts remain unavailable, never estimated.
See [dashboard methodology, filters and screenshots](docs/pq05_workforce_dashboard.md).

## Phase 1 mini challenge: Hiring-to-Exit Ratio

The supplementary **Hiring-to-Exit Ratio** answers how many employees were hired
for every employee who left: **total M02 hires ÷ total M03 exits**, using the same
selected months, departments and governed population. It appears below the
workforce movement KPI row in Cleaned Company Data. It is a custom metric, separate
from the unchanged 28 official definitions and catalog.

Reusable view: `reporting_custom.hiring_to_exit_ratio`, defined in
[`sql/custom/hiring_to_exit_ratio.sql`](sql/custom/hiring_to_exit_ratio.sql).
Department/month rows carry additive hire/exit inputs; larger scopes divide
their sums, never average monthly ratios. Missing inputs withhold the result.
Zero exits display **Not defined**, without a zero or infinite ratio.
Both underlying counts must independently pass the existing privacy guard,
including complementary and retained-history checks, before the ratio is shown.

For **January–September 2026, all departments**, verified company data gives
**80 hires / 37 exits = 2.162162…**, displayed as **2.16 hires per exit**.
The card explains: “For every employee who exited, approximately 2.16 employees
were hired.” All inputs, the value and the explanation respond to filters.
To repeat the calculator check, select this scope, confirm Hires **80** and
Exits **37**, then calculate **80 ÷ 37**, rounding only the final answer to two
decimals. Automated SQL/Python verification is not project-owner sign-off.

[KPI screenshot](docs/screenshots/pq05_phase1_acceptance_20261024/hiring_to_exit_ratio.png)
and [full dashboard](docs/screenshots/pq05_phase1_acceptance_20261024/workforce_desktop.png).
Remediated quality remains **12 PASS / 1 FAIL / 1 NOT_EVALUATED**; the financial,
AI and production-certification limitations remain unchanged.

## Verify

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m pip check
# Optional browser evidence, with the local dashboard running:
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe scripts/capture_company_dashboard.py
```

The Phase 1 mini-challenge regression passed **261 tests / 0 failures / 0 skips /
0 errors**, exit **0**, in **547.04 seconds**. It includes custom calculations,
remediation, dashboard AppTest, privacy and original DQ checks/execution. Current
company browser checks pass the new KPI, five CEO questions, both filters,
authentication and 390px mobile layout. SQL and independent Python/Decimal agree.
Evidence: `data/logs/mini_challenge_20261024/` and the screenshots linked above.

The full repository regression on **23 October 2026** passed **831 tests**, exit
**0**; that is historical evidence. The subsequent Phase 1 acceptance audit
completed a new **892-test** full run, described below.
Its targeted suite passed **80** tests and final presentation recheck passed **2**.
See [PQ-05 verification and evidence](docs/pq05_workforce_dashboard.md#verification).
Earlier 817-pass remediation and 790/39-test synthetic results are historical.

## Project structure and documentation

| Path | Purpose |
| --- | --- |
| `03_Data/` | Original CSV/Excel and official dictionaries/contracts; never edited by remediation. |
| `src/etl.py`, `src/warehouse.py`, `src/pipeline.py` | Existing PQ-01/PQ-02/PQ-03 entry points. |
| `src/reporting_remediation.py`, `src/reporting_quality.py` | Reproducible corrected reporting layer and revalidation. |
| `sql/dq/`, `sql/metrics/`, `sql/dashboard/` | Original 14 checks, 28 metric definitions and governed workforce extensions. |
| `src/company_reporting.py`, `src/workforce_privacy.py` | Authorized aggregate API and persistent count-inference control. |
| `app.py`, `pages/`, `assets/`, `src/company_dashboard.py` | Streamlit pages, Plotly charts and shared visual styling. |
| `tests/`, `scripts/` | Automated regression and independent/browser verification. |
| `docs/`, `data/logs/` | Documentation, screenshots and local verification evidence. |

- [PQ-01 evidence](data/logs/pq01_verification.json) and [contract notes](docs/data_contract_notes.md).
- [PQ-02 star schema and reconciliation](docs/pq02_star_schema.md).
- [PQ-03 quality checks](docs/pq03_data_quality.md).
- [Company-data remediation](docs/company_data_remediation.md).
- [PQ-04 governed metrics](docs/pq04_governed_metrics.md), [metric catalog/audit](docs/pq04_metric_audit.csv) and [manual checks](docs/pq04_manual_verification.md).
- [Verified availability of all 28 metrics and exact unresolved inputs](docs/PQ04_Metric_Data_Availability_Issues.md).
- [PQ-05 dashboard and screenshots](docs/pq05_workforce_dashboard.md).

Production certification, Finance resolution of the June ledger discrepancy and
fresh contract-valid AI inputs remain outstanding. This repository does not
claim production identity integration or an automatic source-refresh scheduler.

## Phase 1 acceptance corrections — 24 October 2026

The [requirement matrix](docs/pq05_workforce_dashboard.md#phase-1-acceptance-audit--24-october-2026)
records each supplied PQ-01–PQ-05 Goal, Use, Step, Core, Level-up, Watch and
Deliver requirement. Core completion is **2/2, 2/2, 2/2, 1/2, 2/2** respectively;
each task's single Level-up is implemented and tested. PQ-04's remaining Core
item is blocked by genuine input limitations: all 28 views execute, but only
26 have numeric company results. M27 has no accepted current prediction batch;
M28's 60 eligible forecasts have no matching actual headcounts. See the
[all-metric evidence and exact source requests](docs/PQ04_Metric_Data_Availability_Issues.md).

M26's historical anomaly metric now retains accepted past scored events even
when they expire from the current feed. Its original SQL/formula is unchanged;
36 historical/provisional groups now calculate correctly. Current-feed freshness
still fails eligibility: DQ-C11 remains NOT_EVALUATED. Quality remains
**12 PASS / 1 FAIL / 1 NOT_EVALUATED**, gate **BLOCK**, with June's **INR 18,450**
financial conflict unresolved. M20/M21 are valid for the supported September
snapshot; earlier reports about unavailable original-data outputs are preserved.

The optional incremental pipeline merges affected months atomically and reuses
unchanged records/validation decisions. Reference changes, cross-month duplicate
IDs and cache tampering invalidate affected decisions. Whole mixed-date risk
batches are never partitioned to manufacture acceptance. Complete source/hash
scans and current-run lineage remain mandatory. Example on a separate database:

```powershell
.\.venv\Scripts\python.exe -m src.pipeline --database data/incremental_review.duckdb --evidence-dir data/logs/incremental_review --batch-date 2026-09-30 --incremental
```

The command still returns **1** for a genuine critical quality failure. ETL-only
mode is `python -m src.etl --mode incremental`; full mode remains the default.
`dw.dim_date_fiscal` and `reporting.dim_date_fiscal` add April-start financial
year/quarter labels. Dedicated source-oracle tests now cover each of the 28
official metrics. Focused verification passed **57 tests**, exit **0**; final
full regression passed **892 tests / 0 failures / 0 errors / 0 skipped**, exit
**0**, in **1,663.73 seconds**. The fiscal compatibility recheck passed **3**
tests; these counts overlap the full run. Browser and preservation evidence is in
`data/logs/phase1_acceptance_20261024/` and the linked acceptance matrix.

The current dashboard retains all five CEO questions and the **2.16** custom
Hiring-to-Exit Ratio. [Current screenshot](docs/screenshots/pq05_phase1_acceptance_20261024/hiring_to_exit_ratio.png).
No new owner calculator approval or production certification is asserted.
Git publication remains manual; no commit, push, merge, PR or branch switch
was performed. Full Phase 1 acceptance is not claimed with these open limits.
