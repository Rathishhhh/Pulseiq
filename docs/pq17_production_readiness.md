# PQ-17 production readiness

## Status and scope

The public app contains the complete 14-page dashboard. Its release data is
intended to live in `public_data/` in this repository; the app reads only the
metadata JSON and page-level Parquet aggregates. The scheduled job is designed
to open a review pull request against `main` from `data-refresh`; it does not
push to `main` or publish without review. No cloud app has been deployed.

The new `public_data/` export was regenerated from a temporary copy of the
active sealed generation and privacy ledger. All 13 Parquet row counts and
SHA-256 checksums match the validated candidate. It contains 11,980 page rows
plus the metadata file and totals 115,694 bytes at cutoff `2026-09-30`. The
50,000,000-byte limit is our safeguard, not a Streamlit/provider limit.

| Page table | Rows | Bytes |
| --- | ---: | ---: |
| AI signals | 52 | 4,799 |
| Attendance | 1,052 | 11,002 |
| Attrition | 23 | 3,596 |
| Breakdowns | 22 | 3,338 |
| Budget | 2,038 | 17,152 |
| Cross-department | 1,457 | 14,038 |
| Definitions | 4 | 3,215 |
| Payroll | 1,083 | 15,371 |
| Productivity | 4,976 | 21,561 |
| Profit and loss | 72 | 3,501 |
| Receivables | 36 | 3,068 |
| Scorecard | 1,063 | 9,233 |
| Workforce | 102 | 2,077 |
| Metadata (`public_workforce.json`) | — | 3,743 |
| **Total** | **11,980** | **115,694** |

### Publication boundary

| Publish as aggregates | Leave out | Reason |
| --- | --- | --- |
| Workforce and approved breakdowns | `pq05_members`, employee IDs, employee-level rows | Employee-level disclosure risk; apply minimum-group and complementary suppression. |
| Data and definitions | Raw source CSV/XLSX and warehouse tables | Static definitions are sufficient; source files are not needed by the app. |
| Attendance, leave, actual attrition, and productivity | Person-level attrition risk and quarantine tables | Publish only validated aggregates; the risk feed failed validation. |
| Payroll, budget, P&L, cross-department, and scorecard | Individual salaries and ledger/bill-level rows | Finance summaries are useful; the source records and individual pay are not. |
| P&L monthly revenue/expense/margin, expense categories, top-10 vendor totals | Bill-level records and vendor transaction detail | Totals retain the approved business view without transaction-level data. |
| Receivables ageing, monthly cash movement, client-level overdue and average-days-to-pay totals | Invoice-level rows and invoice IDs | Client totals are aggregate outputs; invoice details are excluded. |
| AI anomaly types/money at risk and forecasts with confidence bands | Person-level risk and unvalidated feeds | AI is labelled for human review; no person-level predictions are published. |
| Metadata, checksums, cutoff, gate statuses and DQ exceptions | DuckDB files, private ledger, credentials, backups | The manifest supports integrity and transparency without private state. |

The product's export and loader enforce a minimum group size of five and
linked complementary suppression. The app does not load DuckDB, raw tables,
employee identifiers, salary columns, invoice IDs, bill IDs, or person-level
risk fields.

## Data quality and disclosures

The current sealed report has DQ-C01 **PASS** after the documented
source-supported payroll-run component corroboration; Finance confirmation
is still recommended. The app discloses that June source records differed by
INR 18,450 and that the paired entries were reconciled using the documented
rule. DQ-C11 is **NOT_EVALUATED** because the attrition-risk feed failed
validation (430 rows were quarantined because `as_of_date` differed within
the batch). Forecast error remains unavailable until actuals exist. The
company-wide gate therefore remains **BLOCK**; this does not get weakened.

The public exporter may accept only the explicitly declared DQ-C01 exception
when its status is FAIL, and the declared DQ-C11 exception when its status is
NOT_EVALUATED. ERROR and every other non-PASS check block export. Workforce
scope checks M01/M02/M03 must pass with zero mismatches. An active exception
and its reason remain in the metadata.

## Hosting comparison

These are platform details found in official documentation reviewed for
PQ-17. Any unquantified data-size limit is marked **NOT VERIFIED**. The
project's 50 MB total export cap is not a provider limit.

| Option | Free use / price | Data-size limits | Sleep/availability | Fit |
| --- | --- | --- | --- | --- |
| **Streamlit Community Cloud** | Free; official overview describes the service as free. | Per-file/app upload limit: **NOT VERIFIED**. Docs list up to 50 GB storage and approximate resources as of February 2024; those are not a per-file limit and may change. | Apps with no traffic for 12 hours sleep; a viewer can wake one. | Best match for the existing Streamlit app and GitHub-based update flow. |
| **Render Free Web Service** | Free tier includes 750 instance-hours per workspace/month; $0 for the free tier. | App/file size limit: **NOT VERIFIED**. Free web services have no persistent disk. | Spins down after 15 minutes idle; wake-up takes about one minute. | Supports Python, but idle spin-down and ephemeral storage are less suitable here. |
| **Tableau Public** | Free; visualizations are public and downloadable. | Numeric workbook/data-source limit: **NOT VERIFIED**. | Sleep policy for published visualizations: **NOT VERIFIED**; published static visualization, not a Streamlit runtime. | Does not run this Streamlit app or its Python refresh workflow. |

### Why Streamlit Community Cloud

It runs the existing Streamlit UI from GitHub and redeploys after a change to
the selected branch. Official docs confirm dependency files are sought first
beside the entrypoint, then at repository root; therefore
`public_app/requirements.txt` is the app dependency file for
`public_app/app.py`. It pins only `streamlit==1.66.1`, `plotly==7.1.0`, and
`pyarrow==26.0.0`. Python 3.13 is the documented target.

The Community Cloud docs say a private repository is accessed using a
read-only deploy key and requires repository authorization; a repository
administrator must deploy it. The app can be made public while the repository
remains private. This still gives the hosting service access to the repository
checkout, including files not used by the app. The owner must explicitly
accept that hosting boundary before deployment. Keep the GitHub repository
private; do not make the source repository public merely to make the app
public. The app itself requires no user-configured secrets.

## Refresh design and source availability

`.github/workflows/refresh-public-workforce.yml` is scheduled daily at
**03:29 UTC / 08:59 IST** (UTC+05:30; no daylight-saving shift) and also
supports manual dispatch on `main`. It uses full-SHA-pinned GitHub Actions
and a job-scoped `GITHUB_TOKEN` with only `contents: write` and
`pull-requests: write`. It rebuilds and validates the reporting generation,
exports into `public_data/`, then opens/updates a `data-refresh` pull request
against `main`. The default branch is never written directly. The app
redeploys from Community Cloud after the owner reviews and merges that PR.
Any failed source check, build, DQ validation, public export, or privacy check
halts the job before the PR step.

The CSV source files under `03_Data/csv/` and
`03_Data/PulseIQ_Dataset.xlsx` are tracked in the main repository. The
approved `--pq06-corrections` path uses the workbook to validate historical
risk-feed contracts. The workflow checks both tracked inputs before building;
it has not been run, as requested.

The app's dependencies are not the refresh job's dependencies: the action
uses the pinned root `requirements.txt` for build and validation, while the
hosted app uses only `public_app/requirements.txt`. No GitHub PAT or
application secret is stored in code. The Actions token is supplied by
GitHub at runtime and restricted by workflow permissions.

## 200 MB question and safeguards

The 200 MB figure is **NOT VERIFIED** as a Community Cloud upload or per-file
limit in the official pages reviewed. We publish only the compact aggregate
Parquet tables and metadata needed by the app. We leave out the full workbook,
raw CSVs, source databases, ledgers, backups, employee-level data, salary
details, invoice/bill records, quarantine data, and person-level risk. The
current previously validated candidate is 115,592 bytes, well under our
50,000,000-byte total project safeguard; confirm the newly generated files
before merge.

## Stranger test

Give a first-time visitor the deployed link and no instructions beyond “find
the answer.” Record completion and time; do not coach.

| Question | Correct destination / expected evidence | Result (owner fills in) |
| --- | --- | --- |
| What is the latest headcount? | Home card “How many people work here?” then Workforce breakdowns | |
| What happened to June payroll? | Payroll; INR 18,450 reconciliation disclosure | |
| Which client has the largest overdue total? | Receivables; largest client aggregate | |
| Which chart is AI-generated? | AI signals; visible human-review label | |
| What is the data cutoff? | Visible on every page | |

## Official references

- [Community Cloud app dependencies](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/app-dependencies)
- [Deploy an app and configure Python/secrets](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy)
- [Community Cloud repository access, resource notes, and hibernation](https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app)
- [Share a public app from a private repository](https://docs.streamlit.io/deploy/streamlit-community-cloud/share-your-app)
- [Render free plan limitations](https://render.com/docs/free)
- [Tableau Public](https://www.tableau.com/products/public)
- [GitHub Actions scheduled workflows](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)
- [GitHub Actions `GITHUB_TOKEN` permissions](https://docs.github.com/en/actions/tutorials/authenticate-with-github_token)

## Owner actions and release status

LIVE URL: pending

- [ ] Review the generated `public_data/` tables, counts, checksums, and
  50 MB safeguard before merging a refresh PR.
- [ ] Authorize Streamlit Community Cloud for the private main repository and
  accept that the hosting service can read its checkout.
- [ ] Deploy from `main`, entrypoint `public_app/app.py`, Python 3.13; keep
  Secrets empty, then make the app public in its sharing settings.
- [ ] Record the live URL, phone screenshot, and stranger-test results.

No deployment, live URL, public link, phone screenshot, owner test, or
workflow run is claimed as complete.
