# API deployment steps I prepared

I prepared the API as a second Render web service from this GitHub repository. Streamlit Community Cloud runs my Streamlit app, but not the separate Uvicorn process that FastAPI needs.

## Hosting choice I made

I reused the hosting facts recorded for Task 17; plan details can change, so I will confirm them in the provider before deployment.

| Service | Recorded free-plan details | Fit |
| --- | --- | --- |
| Streamlit Community Cloud | Free; an app without traffic sleeps after 12 hours. | I keep the existing dashboard here. |
| Render Free Web Service | $0 compute; 750 instance hours per workspace each month; no persistent disk; sleeps after 15 idle minutes and can take about a minute to wake. Render describes Free services as suitable for preview, not production. | I use a second service for a review deployment. The first request after sleep may be slow. |
| Tableau Public | Free, but it does not run my Streamlit app or Python refresh workflow. | I did not select it. |

## Steps I will follow in Render

1. I sign in to Render and choose **New +** then **Web Service**.
2. I connect the private GitHub repository that contains this project and authorize Render to read it.
3. I select branch `task-19-metrics-api` for this review deployment. After I later merge the branch, I can change the service to `main` in Render settings.
4. I select the repository root as the service root directory and choose the free plan.
5. I set the build command to `pip install -r api/requirements.txt`.
6. I set the start command to `uvicorn api.main:app --host 0.0.0.0 --port $PORT`.
7. I set the health check path to `/health`.
8. I set `PULSEIQ_PUBLIC_DATA_PATH` to `public_data/public_workforce.json`. I do not need a secret or private database file.
9. I create the service and wait for the deploy to finish. I copy its `onrender.com` URL into the API guide, dashboard link and evidence after checking it.
10. I open `/health`, `/docs`, `/metrics`, `/freshness`, and a metric URL. Then I run `python scripts/check_api_examples.py --base-url https://pulseiq-9byx.onrender.com`.

The repository's [`render.yaml`](../../render.yaml) records the service name, build and start commands, health path and data path. The data files are tracked in the repository, so the API does not depend on files from my computer. The service reads the same published snapshot as the dashboard. The daily refresh workflow opens a review PR at 03:29 UTC / 08:59 IST; new data reaches the API after I review and merge that PR and the service deploys the changed repository.

I checked the current provider details in the [Render free-service guide](https://render.com/docs/free), the [Render service FAQ](https://render.com/docs/faq), the [Render Python version guide](https://render.com/docs/python-version), the [Streamlit app management guide](https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app), and the [Streamlit Community Cloud overview](https://docs.streamlit.io/deploy/streamlit-community-cloud). Render can change free-plan limits, so I will confirm the service settings when I create it.

I deployed the service and verified it at **https://pulseiq-9byx.onrender.com**. All 17 saved example checks passed against the live service. The check output is in docs/evidence/pq19/live_check_output.txt.
