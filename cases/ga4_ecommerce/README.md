# GA4 ecommerce case study

Where does the observed purchase journey lose sessions, and which customer groups warrant a closer look? This case uses the Google Merchandise Store's public GA4 sample. It has its own SQL and notebook and does not touch ProductPulse's synthetic PostgreSQL data or API.

**Completed analysis.** All 12 manual Sandbox exports were validated locally. They cover **4,295,584 events, 270,154 observed users and 360,129 sessions** from **2020-11-01 through 2021-01-31**. The case found **4,436 eligible purchases** and **USD 306,678 in covered gross revenue**. The notebook ran on the exports and produced nine reviewed figures. [Official sample](https://developers.google.com/analytics/bigquery/web-ecommerce-demo-dataset) · [Analysis report](report.md)

For a fresh export, use the [complete manual Studio instructions](manual_execution.md). The web exports completed the original run after the local ADC client received HTTP 403.

[Notebook](ga4_ecommerce.ipynb) · [SQL](sql/) · [Source and fields](source.md) · [Measurement contract](methodology.md) · [Analysis report](report.md) · [Figures](figures/)

## Reproduce in BigQuery Sandbox

The case runner uses project `productpulse-516712` and location `US`. Authenticate with your user account through `gcloud auth application-default login --project=productpulse-516712 --disable-quota-project`. The client sets the quota project explicitly. Keep the ADC file in your user profile. [Google ADC setup](https://cloud.google.com/docs/authentication/set-up-adc-local-dev-environment)

From the repository root, install the BigQuery dependency in a project-only environment, run the estimates and review the plan:

```powershell
python -m venv cases/ga4_ecommerce/.venv
.\cases\ga4_ecommerce\.venv\Scripts\python.exe -m pip install -r cases/ga4_ecommerce/requirements-bigquery.txt -r cases/ga4_ecommerce/requirements-notebook.txt
.\cases\ga4_ecommerce\.venv\Scripts\python.exe -m cases.ga4_ecommerce.bigquery_run dry-run .tmp-db/ga4-plan.json
.\cases\ga4_ecommerce\.venv\Scripts\python.exe -m cases.ga4_ecommerce.bigquery_run usage
```

The plan records all 12 estimates and caps in bytes. The `usage` command reads job metadata without submitting a query and includes the previous UTC day at the month boundary. Its project-local estimate uses a conservative one trillion-byte ceiling. Check other applicable quotas or usage before treating that estimate as the remaining allowance. If job history is incomplete or inaccessible, obtain the balance in Studio or from the project administrator. Keep the sum of the caps within the verified allowance, then pass the remaining bytes to the export command. The runner checks query hashes against the dry-run plan, sets `maximum_bytes_billed` on each query, and records the job IDs and processed bytes locally.

```powershell
$remainingBytes = [long](Read-Host 'Verified remaining Sandbox allowance in bytes')
.\cases\ga4_ecommerce\.venv\Scripts\python.exe -m cases.ga4_ecommerce.bigquery_run export .tmp-db/ga4-plan.json .tmp-db/ga4-new-run --remaining-bytes $remainingBytes
python -m cases.ga4_ecommerce.analysis verify .tmp-db/ga4-new-run
```

[BigQuery pricing and rounding](https://cloud.google.com/bigquery/pricing) · [Project query-job history](https://cloud.google.com/bigquery/docs/information-schema-jobs)

### Manual export in BigQuery Studio

1. Sign in to BigQuery Studio, select `productpulse-516712` in the project picker and confirm Sandbox mode. In **Query settings → Advanced options** choose processing location **US**. [BigQuery Studio for ProductPulse](https://console.cloud.google.com/bigquery?project=productpulse-516712) · [Google Sandbox setup](https://cloud.google.com/bigquery/docs/sandbox)
2. From the repository root, render the GoogleSQL statements. These commands create only local files.

   ```powershell
   python -m cases.ga4_ecommerce.analysis render .tmp-db/ga4-sql
   New-Item -ItemType Directory cases/ga4_ecommerce/exports/2026-12-04 -Force | Out-Null
   ```

3. Paste each rendered file from `.tmp-db/ga4-sql/` into a query tab and wait for the validator to show the estimate before clicking **Run**. Record estimates for all the reports listed below. Use bytes or round displayed values up when converting from units. Allow for the documented per-table minima and rounding. Set **Maximum bytes billed** in each query's settings and compare the combined caps with the verified remaining allowance. If the editor shows an error or cannot estimate a query, leave that query pending until it has a validated estimate. [Cost controls](https://cloud.google.com/bigquery/docs/best-practices-costs)

4. Run `inventory`, `quality` and `distribution` first. Compare the dates and event count with the preliminary check and confirm that all four funnel events appear. Run the remaining validated queries. In **Results → Save results → CSV (local file)**, save each full result as UTF-8 to `cases/ga4_ecommerce/exports/2026-12-04/` under these exact names:

   `inventory.csv`, `quality.csv`, `distribution.csv`, `activity.csv`, `funnel.csv`, `retention.csv`, `revenue.csv`, `products.csv`, `segments.csv`, `session_channels.csv`, `buyer_segments.csv`, `order_values.csv`.

   Compare the row count in each export with the query result total. Keep the job IDs, execution time, estimates, caps, processed bytes and billed bytes locally. If Studio cannot download a complete result, use the authorized client to fetch the full result without truncation. [Downloading query results](https://cloud.google.com/bigquery/docs/exporting-data#console)

### Verify and chart

Verify the exports, then run the notebook from a fresh kernel or generate PNGs directly. The notebook and chart dependencies live in a case-only virtual environment. Use the existing GA4 environment or create it once. From the repository root, for example on Windows:

   ```powershell
   python -m cases.ga4_ecommerce.analysis verify cases/ga4_ecommerce/exports/2026-12-04
   .\cases\ga4_ecommerce\.venv\Scripts\python.exe -m cases.ga4_ecommerce.visualize cases/ga4_ecommerce/exports/2026-12-04
   $env:GA4_EXPORT_DIR = (Resolve-Path cases/ga4_ecommerce/exports/2026-12-04).Path
   .\cases\ga4_ecommerce\.venv\Scripts\python.exe -m nbconvert --to notebook --execute cases/ga4_ecommerce/ga4_ecommerce.ipynb --output ga4-reproduced.ipynb --output-dir .tmp-db
   ```

Start the notebook kernel from the repository root or a subdirectory. Set `GA4_EXPORT_DIR` to an absolute directory if your CSVs are outside the default output path. The Python check reconciles independently grouped events, first-observed users, orders, priced orders, USD revenue and retention, and verifies the funnel's stage coverage and monotonicity. Only reviewed aggregate figures and prose belong in public documentation.

The dated export directory contains the preserved inputs, original executed notebook and hash manifest. Keep that snapshot intact when running a new export.

## Local tests

```powershell
python -m pytest -q cases/ga4_ecommerce/tests
```

Fixtures exercise explicit assumptions about identity, ordering, duplicates, maturity and USD coverage. BigQuery execution and source-level reconciliation require exported data.
