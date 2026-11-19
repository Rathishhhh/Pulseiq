# Release notes

This project follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [1.0.0] - 2026-11-19

### Added

**Pipeline and warehouse**

- ETL pipeline that ingests the Zenith Nova Technologies CSV/Excel source files, runs data contracts and quarantine checks, and loads a governed DuckDB warehouse.
- 14 data-quality checks (DQ-C01 through DQ-C14) with a signed, hash-verified reporting generation and a 24-hour freshness window.
- 28 governed metric views (M01 through M28) covering headcount, attrition, attendance, payroll, budget, profit and loss, receivables, productivity and AI signals.

**Dashboard and reporting**

- Streamlit dashboard pages for workforce, attendance and leave, attrition, team productivity, payroll cost, budget vs actual/KPI targets, profit and loss with expense analytics, receivables and cash movement, cross-department impact, historical AI signals, the eight-KPI executive company-health scorecard, the PQ-16 monthly report release candidate, and the PQ-19 Metrics API lineage page. Live dashboard: <https://pulseiq-rathish.streamlit.app/>.
- PQ-16 monthly report builder and PDF-ready release candidate.

**Metrics API**

- FastAPI service exposing six published company aggregates: M01 Headcount, M03 Exits, M09 Employer payroll cost, M13 Attendance rate, M18 Operating margin, and M29 Company budget variance. Live service: <https://pulseiq-9byx.onrender.com>. Interactive documentation: <https://pulseiq-9byx.onrender.com/docs>.
- Published lineage traces (column-level, Mermaid diagrams, rename-impact endpoint) for all six exposed metrics.
- Final Challenge M29 company budget variance for January-September 2026, published as actual minus budget with actual, budget and variance percentage in the API response. The endpoint returns a company total only.

**Board pack**

- Nine-slide editable PowerPoint board pack (`docs/board_pack/PulseIQ_Board_Pack.pptx`) with one native chart and one recommendation per slide, aggregate-only figures, and a 2026-09-30 cutoff footer on every slide.
- Board findings narrative: `docs/board_pack/findings.md`.
- Independent reconciliation evidence: payroll (28,008 comparisons, 0 mismatches), budget (5,055 comparisons, 0 mismatches), receivables (9,509 comparisons, 0 mismatches), team productivity (8,240 comparisons) and cross-department reporting.
- Repeatable deck build command: `.venv\Scripts\python.exe -m scripts.build_board_deck`.

### Not included

- **M27 and M28** (AI attrition risk and anomaly scores): no current accepted inputs are available; these metrics have no valid output in this release.
- **Attrition rate (M04) in the Metrics API**: the only nonzero company-level values have a group size of 5, below the 10-person minimum required by the data privacy rules.
- **Company budget variance in the Metrics API**: no company-level variance row is published in the approved snapshot.
- **AI risk feed validation**: the DQ-C11 check requires current accepted `fact_attrition_risk` and `fact_anomaly` inputs; none are available. HR was asked for a feed; no reply has been received. M27 and M28 have no valid output.
- **PDF export**: a suitable converter (LibreOffice or equivalent) is not available in this environment. The PPTX file is the deliverable.

### Known limits

- **DQ-C11 is NOT_EVALUATED** and the company AI gate remains **BLOCK**. No AI-based hiring, retention or named-person decision should rely on the published headcount forecast ranges. The six published ranges have no paired actuals and their accuracy is not established.
- **Reporting verification expires after 24 hours.** Refresh with:
  ```powershell
  python -m src.reporting_remediation --pq06-corrections
  python -m src.budget_warehouse
  ```
  Then rebuild the deck: `.venv\Scripts\python.exe -m scripts.build_board_deck`.
- **September service-output fixture is rejected by design.** Use `--no-fixture` as the workaround if that fixture is needed in a test run.
- **Render and Streamlit free plans sleep when idle.** The first request after sleep can take about a minute to wake the Render service (<https://pulseiq-9byx.onrender.com>). The Streamlit app (<https://pulseiq-rathish.streamlit.app/>) sleeps after 12 hours without traffic.
- **M03 latest eligible period is November 2025.** Later company months are not published at the required group minimum. The API returns the last published value with its period and the September 2026 data cutoff.
- **Team productivity feed is a sample.** The 8,240-comparison reconciliation covers the accepted sample rows; 20 source rows were quarantined. The sample is not real-time operational evidence.
- **STALE_REPORTING_VERIFICATION**: if the board deck build raises this error, the signed generation is outside its 24-hour freshness window. Re-run remediation and budget warehouse before rebuilding.
