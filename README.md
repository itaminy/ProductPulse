# ProductPulse

ProductPulse is a product analytics portfolio project for a subscription SaaS. It follows the work of a product analyst from event validation and loading through dashboard metrics, financial reconciliation, experiment analysis and reproducible reporting.

The business questions are where users stop progressing, whether acquisition translates into retained usage and subscription revenue, and whether an experiment changed the outcome enough to make a product decision. The main application uses **synthetic** events and transactions. The [GA4 ecommerce case](cases/ga4_ecommerce/README.md) is a separate analysis of Google's obfuscated public sample.

![ProductPulse Overview dashboard in light theme](docs/screenshots/overview-light.png)

## What the application covers

| Area | Workflows |
| --- | --- |
| Product | DAU, WAU, MAU, stickiness, conversion funnels, retention, cohorts, churn and behavioral segments |
| Finance | Revenue, MRR movements, historical subscription states, acquisition economics, cohort LTV and RFM |
| Experiments | Assignment and outcome checks, sample ratio mismatch, effect estimates, confidence intervals, Holm adjustment and planning |
| Data quality | Source manifests, replay-safe loads, quarantine, late events, ETL history and CSV/JSON exports |

The synthetic Full dataset contains **100,000 users, 1,045,579 sessions, 5,237,322 events and 7,208,837 records** across the loaded entities. Small is the default demo. Medium Clean is the regression dataset for dashboard checks. In the synthetic Medium case, 2,296 of 5,597 eligible checkout entrants reached payment in sequence (41.02%). The fixed analysis cohort had a 168-hour follow-up window. [Dataset design](docs/dataset.md) · [Medium case](docs/analysis_report.md) · [Experiment results](docs/ab_testing.md)

## Architecture

```mermaid
flowchart LR
  G[Synthetic generator] --> M[Manifest and dataset]
  M --> E[Python ETL and quarantine]
  E --> P[(PostgreSQL facts)]
  P --> Q[SQL and Python analytics]
  Q --> A[FastAPI]
  A --> N[Nginx]
  N --> F[React dashboards]
  O[Optional Airflow LocalExecutor] --> E
  O --> Q
  O --> S[(Airflow metadata PostgreSQL)]
```

Python, Psycopg, SQLAlchemy and Alembic handle loading and storage. FastAPI exposes typed, read-only analytics and exports. NumPy, Pandas, SciPy and Statsmodels support exploration and experiment statistics. React, TypeScript, Vite, TanStack Query and Plotly power the UI. Docker Compose packages the local stack and GitHub Actions defines regression checks. [Architecture](docs/architecture.md) · [Database and ER diagram](docs/database.md)

Metric definitions document the grain, denominator, time zone and window. SaaS event time is handled in UTC. Revenue and MRR derive from historical subscription states and transactions. The fixed synthetic seed, manifests and small manual fixtures support reproducibility. [Metric definitions](docs/metrics.md) · [SQL and plans](docs/sql_queries.md) · [Finance methodology](docs/financial_analytics.md)

| Analysis | How to read it |
| --- | --- |
| Activity and retention | Activity counts distinct users with qualifying events. Cohort retention measures returns against the original cohort and preserves the observation window. |
| Funnels and segmentation | Ordered funnels use eligible entrants as their denominator and apply the selected follow-up window. Behavioral segments group users by observed activity. RFM uses recency, frequency and monetary value. |
| Monetization | Revenue uses cash movements, while MRR follows subscription state at month boundaries. Cohort LTV and CAC use acquisition cohorts and comparable maturity. |
| A/B testing | Assignment balance and data quality are checked before interpreting effect estimates and confidence intervals. Holm adjustment accounts for the configured family of comparisons. |

## Screenshots

These are captures from the 9 December 2026 Playwright run on Medium Clean synthetic data. The interface supports both themes and a [mobile layout](docs/screenshots/overview-mobile.png).

| Product | Finance | Monitoring and experiments |
| --- | --- | --- |
| [Overview · dark](docs/screenshots/overview-dark.png) | [Revenue · dark](docs/screenshots/finance-revenue-dark.png) | [A/B Testing · light](docs/screenshots/ab-overview-light.png) |
| [User Activity · light](docs/screenshots/dashboard-activity-light.png) | [MRR Movement · light](docs/screenshots/finance-mrr-light.png) | [Data Quality · light](docs/screenshots/data-quality.png) |
| [Conversion Funnels · dark](docs/screenshots/dashboard-funnels-dark.png) | [Acquisition · dark](docs/screenshots/finance-acquisition-dark.png) | [ETL History · light](docs/screenshots/etl-history.png) |
| [Cohort Analysis · dark](docs/screenshots/dashboard-cohorts-dark.png) | [RFM · light](docs/screenshots/finance-rfm-light.png) | [Experiment details · dark](docs/screenshots/ab-details-dark.png) |
| [Retention · light](docs/screenshots/dashboard-retention-light.png) | | |
| [Churn · dark](docs/screenshots/dashboard-churn-dark.png) | | |
| [User Segments · light](docs/screenshots/dashboard-segments-light.png) | | |

## Run locally

Install Docker Engine with Compose v2 and start the engine. Copy `.env.example` to `.env` and fill in `POSTGRES_PASSWORD` and `COMPOSE_DATABASE_URL` using the documented connection settings. Leave the database hostname as `postgres` for the container connection. From the repository root run:

```powershell
docker compose up -d --build --wait
docker compose --profile demo run --rm demo
```

Open `http://127.0.0.1:8080`. The app uses a separate migration service and a PostgreSQL volume. The demo generates the selected synthetic dataset when its manifest is absent. Select Small, Medium or Full using `DEMO_SIZE`. Use a separate Compose project and port when switching data sizes. Stop with `docker compose down` to retain named volumes. [Setup, environment and backup](docs/deployment.md)

For Windows without Docker, follow the [native PostgreSQL and React setup](docs/frontend.md#windows-без-docker) and [FastAPI instructions](docs/api.md#запуск-в-windows). Generate a dataset with `python -m synthetic`, apply migrations with `python -m alembic upgrade head`, and import it with `python -m pipelines`. The app's Swagger UI is available at `http://127.0.0.1:8000/docs` when running FastAPI directly. [Generator options](docs/dataset.md) · [ETL contract](docs/etl.md) · [Analytics CLI](docs/analytics.md)

The optional Airflow profile uses LocalExecutor and an isolated metadata database. Its DAGs run ingestion, data quality and reporting. Static demo data uses manual triggers by default. [Airflow setup and schedules](docs/airflow.md)

## Testing and performance

Use the repository's `.venv/` for the platform and `cases/ga4_ecommerce/.venv/` for the GA4 notebook. Install the platform environment with `python -m pip install -r requirements-ci.txt` from the activated environment. Keep the synthetic datasets in `data/raw/`, local validation evidence in `.local-artifacts/validation/`, and use `.tmp-db/` for disposable runs. [GA4 reproduction](cases/ga4_ecommerce/README.md#verify-and-chart)

Provision the disposable PostgreSQL test databases described in the testing guide before Pytest, then start FastAPI with the appropriate Small or Medium seed before Playwright. Run these commands from the repository root with the platform environment activated:

```powershell
python -m pytest -q tests cases/ga4_ecommerce/tests
python -m alembic check
npm --prefix frontend ci
npm --prefix frontend run lint
npm --prefix frontend run typecheck
npm --prefix frontend run test
npm --prefix frontend run build
```

The final Windows regression on isolated PostgreSQL passed **83 platform Pytest cases, 11 GA4 fixture cases, 15 Vitest cases and 30 Playwright scenarios**. Alembic, SQL-to-API reconciliation and Small ETL replay passed. GitHub Actions verified the backend and Chromium and built and started the application containers in Compose smoke. Airflow DAG execution still requires a separate runtime check. [Test methodology](docs/testing.md) · [CI/CD workflows](docs/ci_cd.md) · [GitHub Actions results](https://github.com/itaminy/ProductPulse/actions)

The Full diagnostic measured Activity at 20.59 s, Churn Trend at 21.88 s and Overview at 11.36 s on PostgreSQL 18.6 before refreshing statistics. These are PostgreSQL execution times from one local run. A larger session-specific memory allowance reduced spill blocks without an observed latency improvement in that run. [Full diagnostics and limited HTTP load tests](docs/performance.md)

## GA4 ecommerce case

The standalone case reconciled 12 BigQuery Studio exports covering **4,295,584 events, 270,154 observed users and 360,129 sessions** from **2020-11-01 to 2021-01-31**. It measured **2.91%** sequential product-view-to-purchase conversion and **USD 306,678** in covered gross revenue from **4,436 eligible orders**. The report documents retention, attribution gaps, product coverage and RFM limitations. The public repository includes the SQL, notebook, report and nine reviewed charts. To rerun the notebook from a clean checkout, first export the aggregate CSVs following the case instructions. [Case and reproduction](cases/ga4_ecommerce/README.md) · [Notebook](cases/ga4_ecommerce/ga4_ecommerce.ipynb) · [Report and figures](cases/ga4_ecommerce/report.md)

## Repository map

| Directory | Contents |
| --- | --- |
| `analytics/`, `pipelines/`, `synthetic/` | Metric calculations, ETL and data generation |
| `database/`, `backend/`, `frontend/` | PostgreSQL schema, FastAPI and React |
| `orchestration/`, `.github/workflows/` | Airflow DAGs and CI checks |
| `cases/ga4_ecommerce/`, `notebooks/` | Standalone GA4 case and SaaS explorations |
| `tests/`, `docs/` | Regression tests, contracts, results and screenshots |

## Scope and next work

The local stack is designed for portfolio analysis with synthetic data. A public deployment would need authentication, TLS, narrowly scoped database roles and planned resource limits. Full query tuning remains an investigation, and the production build reports a large Plotly chunk. The GA4 conclusions apply to the observed sample and period. [Roadmap](docs/roadmap.md) · [Security notes](docs/security.md)

The full and production npm audits reported zero findings on 9 December 2026. The security notes record the audited dependency chains and the scope of that result.

## License

The original ProductPulse code is available under the [MIT License](LICENSE). Third-party dependencies, assets and data retain their respective licenses and terms. The GA4 case uses Google's public, obfuscated ecommerce sample through BigQuery. Source data and local CSV exports are excluded from the repository. [Google's GA4 sample dataset documentation](https://developers.google.com/analytics/bigquery/web-ecommerce-demo-dataset)
