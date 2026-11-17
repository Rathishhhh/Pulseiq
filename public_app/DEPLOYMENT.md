# Deploy the public dashboard from the main repository

The app and its aggregate data are in the existing `Rathishhhh/Pulseiq`
repository. Do not copy the deployment to a separate repository.

1. Keep `Rathishhhh/Pulseiq` private. In Streamlit Community Cloud, authorize
   the GitHub account/repository when creating the app. A repository
   administrator must deploy from a private repository.
2. Choose repository `Rathishhhh/Pulseiq`, branch `main`, and main file path
   `public_app/app.py`.
3. In Advanced settings, choose Python `3.13`.
4. Leave the Secrets field empty. This snapshot-only app needs no app secrets
   or environment variables. GitHub Actions uses only its permission-limited
   built-in token for review pull requests.
5. After deployment, use the app's sharing settings to make the app public.
   The repository must remain private.

Community Cloud uses `public_app/requirements.txt`, located beside the
entrypoint, before the root dependency file. That file pins only Streamlit,
Plotly, and PyArrow. The app reads its metadata and Parquet tables from the
repository's `public_data/` folder.

The service receives read access to a checkout of the private repository.
Although this app imports only public dashboard code and reads only
`public_data/`, the owner must accept that hosting boundary before making the
app public. Never expose the source repository itself or add credentials to
the app.

The daily GitHub Actions refresh runs at 03:29 UTC (08:59 IST) and opens a
review PR on `data-refresh`; it does not push directly to `main`. It validates
the tracked CSV and workbook inputs and runs the approved correction rules.
Failed validation creates no PR. After a successful refresh PR is reviewed
and merged into `main`, Community Cloud redeploys the updated app/data from
the selected branch.

Official references:

- https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/app-dependencies
- https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy
- https://docs.streamlit.io/deploy/streamlit-community-cloud/share-your-app
- https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app
