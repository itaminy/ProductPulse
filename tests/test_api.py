import csv
import os
from datetime import date
from decimal import Decimal
from io import StringIO
from uuid import uuid4

import httpx
import psycopg
import pytest
from psycopg.types.json import Jsonb
from sqlalchemy import make_url

from analytics import Analytics, Scope
from analytics.activity import ACTIVITY
from analytics.finance import CASH, MRR
from backend.app.api import routes
from backend.app.core.config import Settings
from backend.app.main import create_app
from backend.app.services.reports import SPECS


pytestmark = pytest.mark.anyio
FULL = {"start_date": "2024-01-01", "end_date": "2025-12-31"}
DAY = {"start_date": "2025-12-31", "end_date": "2025-12-31"}
SNAPSHOT = {"end_date": "2025-12-31"}
PREFIX = "/api/v1"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def medium_url():
    return required_env("TEST_API_DATABASE_URL")


@pytest.fixture
def empty_url():
    return required_env("TEST_API_EMPTY_DATABASE_URL")


def required_env(name):
    value = os.getenv(name)
    if not value:
        pytest.skip(f"Set {name} to run this PostgreSQL test.")
    return value


def dsn(url):
    return make_url(url).set(drivername="postgresql").render_as_string(hide_password=False)


def client(app):
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


@pytest.fixture
async def medium(medium_url):
    app = create_app(Settings(database_url=medium_url))
    async with app.router.lifespan_context(app), client(app) as browser:
        yield browser


@pytest.fixture
async def empty(empty_url):
    app = create_app(Settings(database_url=empty_url))
    async with app.router.lifespan_context(app), client(app) as browser:
        yield browser


async def test_startup_openapi_docs_and_missing_database():
    app = create_app(Settings(database_url=None, _env_file=None))
    async with app.router.lifespan_context(app), client(app) as browser:
        assert (await browser.get("/health")).json() == {"status": "ok"}
        failed = await browser.get("/ready")
        assert failed.status_code == 503 and failed.json()["code"] == "database_unavailable"
        invalid = await browser.get(PREFIX + "/activity", params={"start_date": "today"})
        assert invalid.status_code == 422
        assert "Swagger UI" in (await browser.get("/docs")).text
        assert "ReDoc" in (await browser.get("/redoc")).text
        spec = (await browser.get("/openapi.json")).json()
    assert spec["openapi"].startswith("3.1")
    for name in SPECS:
        response = spec["paths"][PREFIX + "/" + name]["get"]["responses"]["200"]
        assert response["content"]["application/json"]["schema"]["$ref"]
    formats = spec["paths"][PREFIX + "/export"]["get"]["responses"]["200"]["content"]
    assert set(formats) == {"text/csv", "application/json"}
    assert len(formats["application/json"]["schema"]["anyOf"]) == len(SPECS)
    fields = {item["name"] for item in spec["paths"][PREFIX + "/export"]["get"]["parameters"]}
    assert {"report", "format", "start_date", "currency", "limit"} <= fields


async def test_readiness_with_real_postgresql_and_migration_check(medium):
    assert (await medium.get("/ready")).json() == {"status": "ready"}
    url = required_env("TEST_API_UNMIGRATED_DATABASE_URL")
    app = create_app(Settings(database_url=url))
    async with app.router.lifespan_context(app), client(app) as browser:
        response = await browser.get("/ready")
    assert response.status_code == 503 and response.json()["code"] == "schema_not_ready"


async def test_dashboard_weekdays_and_churn_share_canonical_scope(medium):
    weekdays = await medium.get(PREFIX + "/activity/weekdays", params=DAY)
    assert weekdays.status_code == 200
    rows = weekdays.json()["data"]
    assert len(rows) == 7
    assert [(row["weekday"], Decimal(row["mean_dau"])) for row in rows if row["observed_days"]] == [(3, 174)]
    assert all(row["mean_dau"] is None for row in rows if not row["observed_days"])
    trend = await medium.get(PREFIX + "/churn/trend", params=DAY)
    assert trend.status_code == 200
    [point] = trend.json()["data"]
    assert point.pop("start_date") == point.pop("end_date") == "2025-12-31"
    assert point == (await medium.get(PREFIX + "/churn", params=DAY)).json()["data"]


async def test_dashboard_retention_controls_and_segment_member_filter(medium):
    params = {"start_date": "2024-01-01", "end_date": "2025-09-30", "as_of_date": "2026-01-01",
              "split": "onboarding"}
    retention = await medium.get(PREFIX + "/retention/summary", params=params)
    assert retention.status_code == 200
    d30 = [row for row in retention.json()["data"] if row["period"] == 30]
    assert sorted(round(Decimal(row["retention"]) * 100, 2) for row in d30) == [Decimal("1.37"), Decimal("12.54")]
    assert len({row["eligible_cohorts"] for row in d30}) == 1

    summary = await medium.get(PREFIX + "/segments/summary", params=SNAPSHOT)
    assert summary.status_code == 200
    assert round(sum(Decimal(row["share"]) for row in summary.json()["data"]), 10) == 1
    filtered = await medium.get(PREFIX + "/segments", params={**SNAPSHOT, "behavior": "Power Users", "limit": 2})
    assert filtered.status_code == 200
    assert [row["behavior"] for row in filtered.json()["data"]] == ["Power Users", "Power Users"]


async def test_financial_medium_reconciliation_and_precise_export(medium):
    scope = {**FULL, "currency": "USD", "as_of_date": "2026-01-01"}
    result = await medium.get(PREFIX + "/mrr", params=scope)
    assert result.status_code == 200
    rows = result.json()["data"]
    assert len(rows) == 24
    for row in rows:
        parts = ("opening_mrr", "new_mrr", "expansion_mrr", "contraction_mrr", "churned_mrr", "reactivation_mrr")
        assert row["reconciled"] and sum(Decimal(row[key]) for key in parts) == Decimal(row["closing_mrr"])
    assert Decimal(rows[0]["closing_mrr"]) == 575 and rows[0]["grr"] is None
    assert [Decimal(rows[-2][k]) for k in ("net_mrr_change", "churned_mrr")] == [-758, -3624]
    assert [Decimal(rows[-1][k]) for k in ("closing_mrr", "arr")] == [16317, 195804]
    cash = (await medium.get(PREFIX + "/revenue", params=scope)).json()["data"]
    assert [round(Decimal(cash[k]), 2) for k in ("gross_cash", "refunds", "net_cash", "arpu", "arppu")] == [
        Decimal("231569"), Decimal("5335.05"), Decimal("226233.95"), Decimal("23.61"), Decimal("70.70"),
    ]
    month = (await medium.get(PREFIX + "/cash-trend", params=scope)).json()["data"]
    assert sum(Decimal(row["net_cash"]) for row in month) == Decimal(cash["net_cash"])
    plans = (await medium.get(PREFIX + "/plan-mix", params=scope)).json()["data"]
    assert sum(Decimal(row["mrr"]) for row in plans) == Decimal(rows[-1]["closing_mrr"])
    export_result = await medium.get(PREFIX + "/export", params={**scope, "report": "cash-trend", "format": "json"})
    assert export_result.status_code == 200 and export_result.json()["data"] == month


async def test_financial_acquisition_and_rfm_contracts(medium):
    scope = {**FULL, "end_date": "2025-09-30", "as_of_date": "2026-01-01", "horizon": 90}
    channels = {row["channel"]: row for row in (await medium.get(PREFIX + "/acquisition", params=scope)).json()["data"]}
    assert len(channels) == 8
    assert round(Decimal(channels["direct"]["observed_ltv"]), 2) == Decimal("15.31")
    assert channels["direct"]["ltv_cac"] is None
    assert round(Decimal(channels["referral"]["ltv_cac"]), 2) == Decimal("4.74")
    assert round(Decimal(channels["organic_search"]["ltv_cac"]), 2) == Decimal("4.73")
    country = (await medium.get(PREFIX + "/acquisition", params={**scope, "country": "US"})).json()["data"]
    assert all(row["cac"] is None and row["marketing_spend"] is None for row in country)
    response = await medium.get(PREFIX + "/cohort-ltv", params={**scope, "common_maturity": True})
    assert response.status_code == 200
    direct = [row for row in response.json()["data"] if row["channel"] == "direct"]
    assert len(direct) == 5 and all(row["mature"] for row in direct)
    assert len({row["registrations"] for row in direct}) == 1
    summary = await medium.get(PREFIX + "/rfm-summary", params={**SNAPSHOT, "rfm_segment": "Champions"})
    assert summary.status_code == 200
    [champions] = [row for row in summary.json()["data"] if row["grain"] == "segment"]
    assert champions["users"] == 315 and champions["segment"] == "Champions"
    page = await medium.get(PREFIX + "/export", params={**SNAPSHOT, "rfm_segment": "Champions",
                                                       "limit": 2, "format": "csv", "report": "rfm"})
    assert page.status_code == 200
    assert [row["segment"] for row in csv.DictReader(StringIO(page.text))] == ["Champions", "Champions"]


async def test_experiments_medium_and_signup_intention_to_treat(medium):
    root = PREFIX + "/experiments"
    overview = await medium.get(root)
    assert overview.status_code == 200 and len(overview.json()) == 11
    records = {row["code"]: row for row in overview.json()}
    assert records["project_creation_ui"]["comparisons"][0]["effect"] < 0
    assert records["pricing_page"]["comparisons"][0]["result"] == "Not statistically significant"
    checkout = records["checkout_redesign"]["comparisons"][0]
    assert checkout["adjusted_p"] < .05 and checkout["ci_low"] < 0 <= checkout["ci_high"]
    assert checkout["result"] == "Borderline · inconclusive"
    assert all(row["srm_p"] is not None and not row["srm_flag"] for row in records.values())
    signup = (await medium.get(root + "/signup_simplification")).json()
    [comparison] = signup["comparisons"]
    assert signup["unit"] == "signup attempt" and signup["assignments"] == 3528
    assert comparison["control_n"] + comparison["treatment_n"] == 3528
    assert comparison["control_events"] + comparison["treatment_events"] < 3528
    assert comparison["effect"] > 0 and signup["guardrail_available"] is False
    assert (await medium.get(root + "/signup_simplification/trend")).json() == signup["trends"]
    export_response = await medium.get(root + "/signup_simplification/export", params={"format": "csv"})
    assert export_response.status_code == 200 and "srm_p" in export_response.text
    size = await medium.get(root + "/sample-size", params={"baseline": .10, "mde": .02})
    assert size.json()["total"] == 7670
    bad_size = await medium.get(root + "/sample-size", params={"baseline": .99, "mde": .1})
    assert bad_size.status_code == 422


async def test_activity_mrr_revenue_and_overview_match_analytics(medium, medium_url):
    body = (await medium.get(PREFIX + "/overview", params=FULL)).json()
    metrics = body["data"]["current"]["metrics"]
    assert [metrics[name] for name in ("users", "dau", "wau", "mau")] == [10000, 174, 721, 1388]
    assert [Decimal(metrics[name]) for name in ("mrr", "arr", "net_cash")] == [
        Decimal("16317"), Decimal("195804"), Decimal("226233.95"),
    ]
    assert body["data"]["current"]["cohort_end_date"] == "2025-12-01"
    assert not body["data"]["previous"]["complete"]
    assert all(value is None for value in body["data"]["relative_change"].values())
    scope = Scope(date(2024, 1, 1), date(2025, 12, 31))
    with Analytics(medium_url).snapshot() as conn:
        expected_activity = ACTIVITY.run(conn, scope)[-1]
        expected_mrr = MRR.run(conn, scope)[-1]
        expected_cash = CASH.run(conn, scope)[0]
    activity = (await medium.get(PREFIX + "/activity", params=DAY)).json()["data"][0]
    mrr = (await medium.get(PREFIX + "/mrr", params=FULL)).json()["data"][-1]
    cash = (await medium.get(PREFIX + "/revenue", params=FULL)).json()["data"]
    assert activity["dau"] == expected_activity["dau"]
    assert Decimal(mrr["closing_mrr"]) == expected_mrr["closing_mrr"]
    assert Decimal(cash["net_cash"]) == expected_cash["net_cash"]
    pair = (await medium.get(PREFIX + "/overview", params=DAY)).json()["data"]
    assert pair["previous"]["end_date"] == "2025-12-30"
    assert pair["previous"]["metrics"]["dau"] == 189
    assert Decimal(pair["relative_change"]["dau"]) == (Decimal(174) - 189) / 189


@pytest.mark.parametrize(("endpoint", "params", "field"), [
    ("funnels", {"funnel": "checkout", "conversion_window": 24}, "stage"),
    ("cohorts", {"grain": "month", "split": "channel", "limit": 5}, "cohort_size"),
    ("retention", {"matrix": "month", "retention_period": 1, "limit": 5}, "retention"),
    ("churn", {}, "subscription_churn_rate"),
    ("acquisition", {"horizon": 90}, "observed_ltv"),
    ("segments", {"limit": 5}, "behavior"),
    ("rfm", {"limit": 5}, "frequency"),
])
async def test_analytical_endpoint_schemas(medium, endpoint, params, field):
    base = SNAPSHOT if endpoint in ("segments", "rfm") else {
        "start_date": "2025-01-01", "end_date": "2025-09-30", "as_of_date": "2026-01-01",
    }
    response = await medium.get(PREFIX + "/" + endpoint, params=base | params)
    assert response.status_code == 200, response.text
    parsed = SPECS[endpoint].schema.model_validate(response.json())
    data = parsed.model_dump()["data"]
    assert field in (data[0] if isinstance(data, list) else data)
    if endpoint == "retention":
        assert len(data) == 5 and {row["period"] for row in data} == {1}
        assert parsed.pagination.has_more


async def test_pagination_and_filter_catalog(medium):
    response = await medium.get(PREFIX + "/filters")
    assert response.status_code == 200 and len(response.json()["countries"]) == 30
    assert response.json()["observed_through"] == "2025-12-31"
    first = (await medium.get(PREFIX + "/segments", params=SNAPSHOT | {"limit": 3})).json()
    second = (await medium.get(PREFIX + "/segments", params=SNAPSHOT | {"limit": 3, "offset": 3})).json()
    assert first["pagination"] == {"limit": 3, "offset": 0, "has_more": True}
    assert first["data"][-1]["user_id"] < second["data"][0]["user_id"]
    sliced = (await medium.get(PREFIX + "/activity",
                                params=DAY | {"country": "US", "acquisition_channel": "referral"})).json()
    assert 0 <= sliced["data"][0]["dau"] < 174
    assert sliced["filters"]["acquisition_channel"] == "referral"
    runs = (await medium.get(PREFIX + "/etl/runs", params={"status": "succeeded", "limit": 1})).json()
    assert runs["data"][0]["loaded"] == 721968
    assert runs["last_successful_at"] and runs["data"][0]["timings_seconds"]
    quality = (await medium.get(PREFIX + "/data-quality")).json()
    assert quality["data"]["run"]["rejected"] == 0
    assert len(quality["data"]["tables"]) == 16


@pytest.mark.parametrize(("path", "params", "code"), [
    ("activity", DAY | {"start_date": "2025-02-30"}, "invalid_parameters"),
    ("activity", DAY | {"start_date": "2026-01-01"}, "invalid_parameters"),
    ("activity", DAY | {"start_date": "2020-01-01"}, "invalid_parameters"),
    ("activity", DAY | {"currency": "USD"}, "invalid_parameters"),
    ("activity", DAY | {"acquisition_channel": "referral'"}, "invalid_parameters"),
    ("activity", DAY | {"acquisition_channel": "missing_channel"}, "unknown_channel"),
    ("activity", DAY | {"country": "U;"}, "invalid_parameters"),
    ("revenue", DAY | {"currency": "ZZZ"}, "unknown_currency"),
    ("segments", SNAPSHOT | {"limit": 1001}, "invalid_parameters"),
    ("rfm", SNAPSHOT | {"start_date": "2025-01-01"}, "invalid_parameters"),
    ("retention", DAY | {"grain": "day", "matrix": "month"}, "invalid_parameters"),
    ("overview", DAY | {"retention_period": 14}, "invalid_parameters"),
    ("export", DAY | {"report": "activity", "format": "pdf"}, "invalid_parameters"),
])
async def test_invalid_dates_filters_limits_and_query_metacharacters(medium, path, params, code):
    response = await medium.get(PREFIX + "/" + path, params=params)
    assert response.status_code == 422
    body = response.json()
    assert body["code"] == code and body["request_id"] == response.headers["x-request-id"]
    assert "input" not in response.text and "referral'" not in response.text


async def test_empty_incomplete_and_undefined_metrics(empty):
    activity = (await empty.get(PREFIX + "/activity", params=DAY)).json()
    assert activity["data"][0]["dau"] == 0 and activity["data"][0]["dau_mau"] is None
    cash = (await empty.get(PREFIX + "/revenue", params=DAY)).json()
    assert cash["data"]["arpu"] is None and cash["data"]["net_cash"] == "0"
    assert (await empty.get(PREFIX + "/segments", params=SNAPSHOT)).json()["data"] == []
    assert (await empty.get(PREFIX + "/data-quality")).json()["data"] is None
    assert (await empty.get(PREFIX + "/data-quality", params={"run_id": 2})).status_code == 404
    incomplete = (await empty.get(PREFIX + "/activity", params=DAY | {"as_of_date": "2025-12-31"})).json()
    assert not incomplete["complete"] and incomplete["data"][0]["dau"] is None
    overview = (await empty.get(PREFIX + "/overview", params=DAY | {"retention_period": "30"})).json()
    assert overview["data"]["relative_change"]["users"] is None


async def test_exports_match_report_and_have_attachment_headers(medium):
    expected = (await medium.get(PREFIX + "/activity", params=DAY)).json()
    raw = await medium.get(PREFIX + "/export", params=DAY | {"report": "activity", "format": "json"})
    assert raw.headers["content-type"] == "application/json" and raw.json() == expected
    raw = await medium.get(PREFIX + "/export", params=DAY | {"report": "activity", "format": "csv"})
    assert raw.headers["content-type"].startswith("text/csv")
    assert raw.headers["content-disposition"] == 'attachment; filename="productpulse-activity.csv"'
    assert next(csv.DictReader(StringIO(raw.text)))["dau"] == "174"
    invalid = await medium.get(PREFIX + "/export", params=DAY | {
        "report": "activity", "format": "csv", "currency": "USD",
    })
    assert invalid.status_code == 422


async def test_quality_details_redact_source_and_payload(empty, empty_url):
    fingerprint = uuid4().hex * 2
    with psycopg.connect(dsn(empty_url), autocommit=True) as conn:
        conn.execute("INSERT INTO etl.sources(fingerprint,manifest,input_format) VALUES (%s,%s,'csv')",
                     (fingerprint, Jsonb({"parameters": {"start": "2024-01-01", "end": "2025-12-31"}})))
        key = conn.execute("""INSERT INTO etl.runs(source_id,source_path,status,finished_at,timings)
            VALUES (%s,'private-path','succeeded',now(),'{"extract":0.1}') RETURNING id""",
                           (fingerprint,)).fetchone()[0]
        try:
            conn.execute("INSERT INTO etl.quality VALUES (%s,'events',1,0,1,0,0,'{\"BAD\":1}')", (key,))
            conn.execute("INSERT INTO etl.quarantine VALUES (%s,'events',1,'private-file','BAD','private-reason','{}')",
                         (key,))
            conn.execute("""INSERT INTO etl.affected_periods VALUES
                (%s,'day','2025-09-01',1),(%s,'month','2025-09-01',1)""", (key, key))
            response = await empty.get(PREFIX + "/data-quality", params={"run_id": key, "limit": 1})
            assert response.status_code == 200 and "private-" not in response.text
            body = response.json()
            assert body["data"]["quarantine"] == [{"code": "BAD", "records": 1}]
            assert body["data"]["errors_by_code"] == {"BAD": 1}
            assert len(body["data"]["affected_periods"]) == 1 and body["pagination"]["has_more"]
        finally:
            for table in ("affected_periods", "quarantine", "quality", "runs"):
                field = "id" if table == "runs" else "run_id"
                conn.execute(f"DELETE FROM etl.{table} WHERE {field} = %s", (key,))
            conn.execute("DELETE FROM etl.sources WHERE fingerprint = %s", (fingerprint,))


async def test_operational_failure_and_safe_internal_errors(empty, monkeypatch):
    app = create_app(Settings(database_url="postgresql+psycopg://demo@127.0.0.1:1/test", db_connect_timeout=1))
    async with app.router.lifespan_context(app), client(app) as browser:
        unreachable = await browser.get("/ready")
    assert unreachable.status_code == 503 and "127.0.0.1" not in unreachable.text

    def broken(*args):
        raise RuntimeError("private-exception-text")

    monkeypatch.setattr(routes, "report", broken)
    error = await empty.get(PREFIX + "/activity", params=DAY)
    assert error.status_code == 500 and error.json()["code"] == "internal_error"
    assert "private-exception-text" not in error.text


async def test_real_statement_timeout_and_pool_cleanup(empty_url, monkeypatch):
    app = create_app(Settings(database_url=empty_url, db_statement_timeout_ms=100, db_pool_size=1))

    def slow(conn, *args):
        conn.execute("SELECT pg_sleep(0.25)")

    monkeypatch.setattr(routes, "report", slow)
    async with app.router.lifespan_context(app), client(app) as browser:
        db = app.state.database
        timeout = await browser.get(PREFIX + "/activity", params=DAY)
        assert timeout.status_code == 504 and timeout.json()["code"] == "query_timeout"
        assert (await browser.get("/ready")).status_code == 200
        assert db.engine.pool.checkedout() == 0 and db.engine.pool.checkedin() == 1
    assert db.engine.pool.checkedout() == db.engine.pool.checkedin() == 0


async def test_cors_allowlist():
    with pytest.raises(ValueError):
        Settings(cors_origins=["*"], cors_allow_credentials=True)
    with pytest.raises(ValueError) as invalid:
        Settings(database_url="postgresql://name:private-password@localhost/db")
    assert "private-password" not in str(invalid.value)
    app = create_app(Settings(database_url=None, cors_origins=["http://localhost:5173"]))
    async with app.router.lifespan_context(app), client(app) as browser:
        allowed = await browser.options("/health", headers={
            "Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET",
        })
        blocked = await browser.options("/health", headers={
            "Origin": "http://other.test", "Access-Control-Request-Method": "GET",
        })
    assert allowed.status_code == 200 and allowed.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert "access-control-allow-credentials" not in allowed.headers
    assert blocked.status_code == 400 and "access-control-allow-origin" not in blocked.headers
