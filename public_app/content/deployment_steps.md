# Metrics API deployment steps

I prepared this FastAPI service as a Render web service alongside my Streamlit dashboard. I use the following steps when I create or update the service.

## Render setup

1. I sign in to Render and choose **New +**, then **Web Service**.
2. I connect the project repository and authorize the service to read the selected project.
3. I select the branch approved for this service.
4. I choose the repository root as the service root directory and select the available plan that fits the review deployment.
5. I set the build command to `pip install -r api/requirements.txt`.
6. I set the start command to `uvicorn api.main:app --host 0.0.0.0 --port $PORT`.
7. I set the health check path to `/health`.
8. I set `PULSEIQ_PUBLIC_DATA_PATH` to `public_data/public_workforce.json` so the service reads the published snapshot.
9. I create the service and wait for deployment to finish. I check the service URL before I use it in the dashboard.
10. I open `/health`, `/docs`, `/metrics`, `/freshness` and a measure endpoint to check the deployment.

I keep the service configuration aligned with the approved public snapshot.

## Refresh and release

I use the daily source-refresh workflow to validate the published data and open a review pull request. I review and merge an accepted update before the service deploys the new snapshot. A scheduled workflow does not publish new values by itself.

Render plan details can change, so I confirm the current service settings in Render when I deploy. The service may sleep while idle, and its first request after sleep can take about a minute.

## Provider references

- [Render free services](https://render.com/docs/free)
- [Render service FAQ](https://render.com/docs/faq)
- [Render Python version](https://render.com/docs/python-version)
- [Streamlit Community Cloud app dependencies](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/app-dependencies)
- [Streamlit Community Cloud deployment](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy)
