# PQ-17 live deployment record

## Live deployment

Live URL: https://pulseiq-rathish.streamlit.app/

Hosting is Streamlit Community Cloud. The app is deployed from the private
GitHub repository's `main` branch with `public_app/app.py` as its main file.
Streamlit has authorization to access the private repository, while app
sharing is public. No app secrets are configured. After a merge, the app may
need one manual **Reboot app**.

## Hosting choice

This short comparison reuses the platform facts in the
[PQ-17 readiness guide](pq17_production_readiness.md). Unknown platform limits
remain for the owner to confirm.

| Platform | Facts recorded in the repository | Choice |
| --- | --- | --- |
| Streamlit Community Cloud | Free. Apps without traffic sleep after 12 hours. Per file or app upload limit: OWNER TO FILL. | Selected because it runs the existing Streamlit app and supports the GitHub update flow. |
| Render Free Web Service | The guide records 750 instance hours per workspace each month, no persistent disk, and spin down after 15 idle minutes. App or file size limit: OWNER TO FILL. | Not selected because idle spin down and temporary storage are less suitable. |
| Tableau Public | Free, with public and downloadable visualizations. Workbook or data source limit: OWNER TO FILL. It does not run this Streamlit app or its Python refresh workflow. | Not selected because it is not a Streamlit runtime. |

## Verification record

| Check | Result | Date | Evidence |
| --- | --- | --- | --- |
| Opens in desktop incognito with no login | PASS, owner verified | OWNER TO FILL | Owner report; date and screenshot not supplied. |
| Opens in Chrome on three phones | PASS, owner verified | OWNER TO FILL | Owner report; screenshot records remain to add. |
| Opens in a Safari private tab | PASS, owner verified | OWNER TO FILL | Owner report; date not supplied. |
| Phone screenshots (4) | OWNER TO FILL | OWNER TO FILL | OWNER TO FILL |
| Incognito desktop screenshot | OWNER TO FILL | OWNER TO FILL | OWNER TO FILL |
| First load time on mobile data | OWNER TO FILL | OWNER TO FILL | OWNER TO FILL |
| Second load time | OWNER TO FILL | OWNER TO FILL | OWNER TO FILL |
| Stranger test, five questions, found or not and time for each | OWNER TO FILL | OWNER TO FILL | OWNER TO FILL |
| Scheduled refresh result, run 2 | OWNER TO FILL | OWNER TO FILL | OWNER TO FILL |
| Python version actually used by the Streamlit app | OWNER TO FILL (NOT VERIFIED) | OWNER TO FILL | The workflow requests Python 3.13 for its runner. The live app runtime version is NOT VERIFIED. |

## Refresh schedule and release gate

The workflow schedule is exactly `29 3 * * *`. This is 03:29 UTC daily.
India Standard Time is UTC plus 05:30, so `03:29 + 05:30 = 08:59 IST`.

The workflow builds and validates its inputs, then runs the public tests before
exporting the public snapshot and opening a review pull request. If the tests
fail, the later export and pull request steps do not run. The workflow opens a
review pull request against `main`; it does not change the live data directly.

The owner reports that run 1 failed at the test step after the Home page
redesign, so the gate blocked the refresh. The Home page fix was merged. Run 2
result: OWNER TO FILL.

## Honest limits and risks

DQ-C11 is **NOT_EVALUATED** because the risk feed was quarantined. There is no
external profit and loss tie out because the source has no official headline.
Forecast accuracy awaits actuals. The first mobile data load may be slow;
timings have not been recorded.

Small groups are suppressed. Zero size groups remain an accepted risk. One
iPhone in a normal Safari tab kept loading; the cause is not confirmed.

The owner reports local failures in
[test_scorecard.py](../tests/test_scorecard.py),
[test_reporting_remediation.py](../tests/test_reporting_remediation.py), and
[test_workforce_app.py](../tests/test_workforce_app.py). Their causes are not
confirmed. These private app tests are not part of the refresh workflow.

The data cutoff is **2026-09-30** and is shown on every page.
