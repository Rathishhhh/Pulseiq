# PQ-19 acceptance record I prepared

I completed the Task 19 implementation against the approved public snapshot and deployed the Render service. I have not merged this branch or claimed production certification. I left the existing DQ-C11 BLOCK and all pre-existing reporting checks unchanged.

## Task 19 checklist

| Requirement | Status | Evidence I recorded |
| --- | --- | --- |
| Choose five important metrics | PASS | [`metric_selection.md`](../../api/metric_selection.md). I selected M01, M03, M09, M13 and M18. I withheld M04 because the nonzero public company rates have group size 5 below its 10-person minimum. I withheld company budget variance because no company row is published; I did not sum department rows. |
| FastAPI endpoints and metadata | PASS | `api/main.py`; local TestClient checks cover `/health`, `/metrics`, metric values, lineage, freshness and impact. |
| Five complete lineage paths | PASS | [`lineage/`](../../lineage/overview.md) and [`lineage.json`](../../../lineage/lineage.json). I checked SQL files, source CSV headers, warehouse references and catalog IDs. |
| Freshness statement in API and app | PASS | `src/public_freshness.py` supplies the shared wording; the API and Streamlit AppTest both render it. |
| API guide and examples | PASS | [`API guide`](../../api/README.md), [`saved response bodies`](../../api/examples/responses.json), and 17 local example checks. |
| Render service preparation | PASS | [`render.yaml`](../../../render.yaml) and [`deployment steps`](../../api/DEPLOYMENT.md). |
| Live Render deployment | PASS | I deployed the service at **https://pulseiq-9byx.onrender.com**. All 17 saved example checks passed against the live service (exit code 0). Output is in [live_check_output.txt](live_check_output.txt). |
| Streamlit lineage/API page | PASS | `public_app/pages/lineage_api.py`; AppTest rendered all five diagrams and the local API docs link. |
| Rename impact | PASS | [`column_rename_impact.md`](../../api/column_rename_impact.md), `lineage/lineage.json`, and [`column_rename_experiment.txt`](column_rename_experiment.txt). |
| Local API verification | PASS | 12 focused tests passed; 17 saved examples passed against Uvicorn; OpenAPI returned six paths. |
| API equals dashboard publication | PASS | I compared three periods for each metric against the same published page rows used by Streamlit: 15 comparisons and 0 mismatches. The exact results are in [`verification.json`](verification.json). |
| Independent raw-data checks | PASS | I recalculated M01 and M09 from source CSV rows for 2026-09. Both matched, with 0 mismatches; see [`raw_independent_checks.json`](raw_independent_checks.json). |
| FastAPI `/docs` screenshot | PARTIAL | Playwright is installed, but its Chromium executable is absent. I recorded the capture steps in [`screenshot_capture.txt`](screenshot_capture.txt). |
| Streamlit lineage screenshot | PARTIAL | Streamlit AppTest passed, but I could not capture a browser screenshot because Chromium is absent. I recorded the capture steps in [`screenshot_capture.txt`](screenshot_capture.txt). |
| Diagram image render | PARTIAL | Mermaid source is checked in. Mermaid CLI is not installed, so I did not create PNG/SVG images. GitHub renders the Mermaid blocks. |
| Existing baseline failures | PASS | [`baseline_tests.txt`](baseline_tests.txt) records the supplied baseline without rerunning the full suite or changing protected checks. |

## Focused test record

I ran only the new Task 19 tests and the directly affected Streamlit page tests:

```powershell
.venv\Scripts\python.exe -m pytest tests/test_pq19_api.py tests/test_pq19_app.py -q --tb=short
```

Result: **12 passed, 0 failed**. Starlette emitted a TestClient deprecation warning about `httpx`; it did not fail the tests. I did not run the full suite.

## Remaining items

The FastAPI `/docs` screenshot, the Streamlit lineage page browser screenshot, and the Mermaid diagram PNG/SVG images remain PARTIAL because Playwright's Chromium executable is absent in this environment and Mermaid CLI is not installed. I recorded the capture steps in [`screenshot_capture.txt`](screenshot_capture.txt). The STALE_REPORTING_VERIFICATION issue remains a known pre-existing limitation. I have not merged this branch or tagged Phase 4.
