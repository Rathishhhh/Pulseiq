# Metrics API

This FastAPI service exposes six published company aggregates from the same snapshot as the Streamlit dashboard. The API does not read a local-only DuckDB file and does not return employee-level or salary-level rows.

## Base URLs

- Local: `http://127.0.0.1:8000`
- Live: https://pulseiq-9byx.onrender.com

## Run locally

The API uses the repository Python environment and the tracked public snapshot:

```powershell
python -m pip install -r api/requirements.txt
python -m uvicorn api.main:app --host 127.0.0.1 --port 8000
```

Set `PULSEIQ_PUBLIC_DATA_PATH` if I want to read another approved snapshot. The implementation keeps `.env` out of Git. FastAPI interactive documentation is at `http://127.0.0.1:8000/docs`; the schema is at `/openapi.json`.

## Metrics API

The API exposes M01 Headcount, M03 Exits, M09 Employer payroll cost, M13 Attendance rate, M18 Operating margin and M29 Company budget variance. M29 is the January-September 2026 company total from the authorized M09 payroll and validated budget service. It returns actual, budget and variance percentage with the variance. M04 Attrition rate remains withheld because its only nonzero company values have group size 5, below the 10-person Task 18 minimum.

In the checked-in snapshot, the latest eligible M03 company exits period is November 2025. Later company months are not published at the required group minimum. The API returns that last published value with its period and the September 2026 data cutoff; I do not imply that exits are current through the cutoff.

## Endpoints

Verification covered these requests against the checked-in snapshot. The saved responses in [`examples/`](examples/) are the response bodies I captured from the local API.

| Request | Purpose |
| --- | --- |
| `GET /health` | I check that the service responds. The saved response is [`health.json`](examples/health.json). |
| `GET /metrics` | The API lists the six metrics, their IDs, definitions and endpoint links. The saved response is [`metrics.json`](examples/metrics.json). |
| `GET /metrics/{slug}` or `GET /metrics/{id}` | The API reads the latest company value. The saved Headcount response is [`headcount.json`](examples/headcount.json). |
| `GET /metrics/{slug}?month=2026-09` | The API reads an available month. The format is `YYYY-MM`. |
| `GET /metrics/{slug}/lineage` | The API reads the raw columns, warehouse path, edges and Mermaid diagram. |
| `GET /metrics/budget-variance` | The API reads the M29 January-September company variance with actual, budget, and variance percentage. |
| `GET /freshness` | The API reads the snapshot cutoff, last refresh and refresh schedule. The saved response is [`freshness.json`](examples/freshness.json). |
| `GET /lineage/impact?column=employer_cost` | The API lists the exposed metrics affected by a raw column rename. |
| `GET /docs` and `GET /openapi.json` | I browse or reuse the API schema. |

For example, I request a latest value with curl:

```powershell
curl http://127.0.0.1:8000/metrics/headcount
curl http://127.0.0.1:8000/metrics/budget-variance
```

The same request can also call it with Python:

```python
import requests

response = requests.get("http://127.0.0.1:8000/metrics/headcount", timeout=10)
response.raise_for_status()
print(response.json())
```

The saved headcount response is in [`examples/headcount.json`](examples/headcount.json). Its `metric_id` and `name` identify the measure; `value`, `unit`, `period` and `as_of` describe the observation; `definition`, `grain`, `formula`, `source` and `owner` explain its meaning and origin; `last_refresh`, `data_cutoff` and `freshness_statement` describe the snapshot; `privacy_note` states the release boundary; and `lineage` links to its trace.

The response below shows a Headcount response from the local service:

```json
{
  "metric_id": "M01",
  "name": "Headcount",
  "value": "441",
  "unit": "employees",
  "period": "2026-09",
  "as_of": "2026-09-30",
  "definition": "Active employees on the last day of the month (permanent and contract).",
  "grain": "Company aggregate at month end; catalog grain: Department x month",
  "formula": "COUNT(DISTINCT employee_id) with hire_date <= month_end AND (exit_date IS NULL OR exit_date > month_end)",
  "source": "03_Data/csv/fact_headcount_monthly.csv + dim_employee.csv -> dw.fact_headcount_monthly + dw.dim_employee -> M01 governed metric -> published workforce dashboard",
  "owner": "HR Analytics",
  "last_refresh": "2026-11-18T11:18:43.655404+00:00",
  "data_cutoff": "2026-09-30",
  "freshness_statement": "Data cutoff: 2026-09-30. Last refreshed: 2026-11-18 11:18 UTC. Refreshes: daily at 03:29 UTC / 08:59 IST after source checks and owner-reviewed pull request.",
  "privacy_note": "Company-level published aggregate only; the dashboard minimum-group and suppression rules apply.",
  "lineage": "/metrics/headcount/lineage"
}
```

## Live API

The service is deployed at Render at **https://pulseiq-9byx.onrender.com**. The service runs on Render's free plan, which sleeps after 15 minutes of inactivity. The first request after sleep can take about a minute to wake the service; subsequent requests respond normally.

Checks covered all 17 saved examples against the live service and they all passed. The result is in `docs/evidence/pq19/live_check_output.txt`.

The service can be called the live service with curl:

```powershell
curl https://pulseiq-9byx.onrender.com/health
curl https://pulseiq-9byx.onrender.com/metrics/headcount
curl "https://pulseiq-9byx.onrender.com/metrics/headcount?month=2026-09"
```

The same request can also call it with Python:

```python
import requests

response = requests.get("https://pulseiq-9byx.onrender.com/metrics/headcount", timeout=90)
response.raise_for_status()
print(response.json())
```

The API uses `timeout=90` because the free service may need up to a minute to wake from sleep. The interactive API documentation is at [https://pulseiq-9byx.onrender.com/docs](https://pulseiq-9byx.onrender.com/docs).

## Errors

The API returns 404 for an unknown metric or an unpublished month. The API returns 422 when `month` is not `YYYY-MM`. The API returns 503 when the approved snapshot cannot be loaded. An unavailable value is an error; I do not replace it with zero.

```powershell
curl -i http://127.0.0.1:8000/metrics/not-a-metric
curl -i "http://127.0.0.1:8000/metrics/headcount?month=2026-13"
```

## Privacy and freshness

The API reads only `public_data/public_workforce.json` and its page-level Parquet files by default. That loader verifies the snapshot metadata, checksums, publication gate and existing small-group rules. The API returns company aggregates only. M09 is an approved company aggregate; I never expose employee IDs, pay rows, or individual salary detail. The API does not expose M27 or M28.

The API uses the same freshness statement on the dashboard and API. The cutoff and refresh timestamp come from snapshot metadata. The schedule is daily at 03:29 UTC / 08:59 IST, after source checks and an owner-reviewed pull request. A scheduled job does not make new values live until the owner reviews and merges its refresh PR.

## How I read lineage

Each metric diagram follows raw CSV columns, ETL checks and quarantine, warehouse tables, governed metric SQL, and the published Streamlit page. The API uses `/lineage/impact` to list dependencies for a named raw column. The implementation keeps the machine-readable map in [`lineage/lineage.json`](../../lineage/lineage.json) and the diagrams in [`docs/lineage/`](../lineage/).

M29 combines payroll and budget inputs through `CompanyBudgetService`. Its company-only lineage is in [`m29.md`](../lineage/m29.md). A company total sums all authorized groups together; the API does not publish department, team or individual rows.

I check the saved examples with:

```powershell
python scripts/check_api_examples.py
```

Verification covered the live service with:

```powershell
python scripts/check_api_examples.py --base-url https://pulseiq-9byx.onrender.com
```
