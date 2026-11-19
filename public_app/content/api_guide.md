# Metrics API guide

This FastAPI service publishes five company-level measures from the same approved snapshot as my Streamlit dashboard. The API publishes aggregate values only.

## Live service

The live API is available at <https://pulseiq-9byx.onrender.com>. The API uses the interactive schema at <https://pulseiq-9byx.onrender.com/docs>.

The API publishes these measures:

| ID | Measure | Publication note |
| --- | --- | --- |
| M01 | Headcount | The API publishes the approved company aggregate. |
| M03 | Exits | The API returns the latest eligible published period with its period and cutoff. |
| M09 | Employer payroll cost | The API publishes the approved company aggregate. |
| M13 | Attendance rate | The API publishes the approved company aggregate. |
| M18 | Operating margin | The API publishes the available approved finance measure. |

I withhold attrition rate because the available company group does not meet the required minimum. The API does not publish company budget variance because the approved snapshot has no company-level variance row.

## Endpoints

| Request | What I return |
| --- | --- |
| `GET /health` | I check that the service responds. |
| `GET /metrics` | The API lists the published measures and their endpoints. |
| `GET /metrics/{slug}` or `GET /metrics/{id}` | The API returns an available company value. |
| `GET /metrics/{slug}?month=2026-09` | The API returns an available month in `YYYY-MM` format. |
| `GET /metrics/{slug}/lineage` | The API returns the source columns, processing path and lineage diagram. |
| `GET /freshness` | The API returns the snapshot cutoff, refresh time and schedule. |
| `GET /lineage/impact?column=employer_cost` | The API lists published measures affected by a source-column change. |
| `GET /docs` and `GET /openapi.json` | I provide the interactive docs and API schema. |

## Examples

List the measures and request Headcount from the live service:

```sh
curl https://pulseiq-9byx.onrender.com/metrics
curl https://pulseiq-9byx.onrender.com/metrics/headcount
curl "https://pulseiq-9byx.onrender.com/metrics/headcount?month=2026-09"
```

The same value can also be requested with Python:

```python
import requests

response = requests.get(
    "https://pulseiq-9byx.onrender.com/metrics/headcount",
    timeout=90,
)
response.raise_for_status()
print(response.json())
```

Allow up to 90 seconds because the service can take about a minute to wake after it has been idle.

Here is a Headcount response example:

```json
{
  "metric_id": "M01",
  "name": "Headcount",
  "value": "441",
  "unit": "employees",
  "period": "2026-09",
  "as_of": "2026-09-30",
  "definition": "Active employees on the last day of the month.",
  "grain": "Company aggregate at month end",
  "source": "Approved public workforce snapshot",
  "owner": "HR Analytics",
  "data_cutoff": "2026-09-30",
  "privacy_note": "Company-level published aggregate; minimum-group and suppression rules apply.",
  "lineage": "/metrics/headcount/lineage"
}
```

## Errors and privacy

The API returns 404 for an unknown measure or an unpublished month, 422 for an invalid month format, and 503 when the approved snapshot is unavailable. The API does not replace unavailable values with zero.

The API reads the approved public snapshot and its published aggregate tables. The loader checks snapshot metadata, checksums, publication status and minimum-group suppression. Only approved company-level aggregates are published.

The dashboard and API use the same freshness statement. A scheduled source refresh opens a review pull request; new values become public after review, merge and deployment.

## Lineage

Each measure traces from approved source columns through validation and the warehouse to its governed metric and dashboard page. The API returns lineage for each published measure and can list the measures affected by a named source-column change.
