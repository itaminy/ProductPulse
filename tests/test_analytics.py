import json
import os
from dataclasses import replace
from datetime import date, datetime, time, timezone
from decimal import Decimal
from io import StringIO
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

import psycopg
import pytest
from psycopg import sql
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from sqlalchemy import make_url

from analytics import Analytics, Scope
from analytics.experiments import analyze
from analytics.overview import OVERVIEW_ACTIVITY, OVERVIEW_NET_CASH
from analytics.reports import REPORTS, export, report_parameters
from analytics.retention import RETENTION, retention_parameters


FIXTURE = Path(__file__).with_name("fixtures") / "metric_scenarios.json"
MARCH = Scope(date(2025, 3, 1), date(2025, 3, 31), datetime(2025, 5, 1, tzinfo=timezone.utc))
APRIL = replace(MARCH, start=date(2025, 4, 1), end=date(2025, 4, 30))


def stamp(value):
    if len(value) == 10:
        return datetime.combine(date.fromisoformat(value), time.min, timezone.utc)
    return datetime.fromisoformat(value)


def report(conn, name, scope=MARCH, **options):
    return REPORTS[name].run(conn, scope, **report_parameters(name, **options))


@pytest.fixture
def connection():
    url = os.environ.get("TEST_ANALYTICS_DATABASE_URL")
    if not url:
        pytest.skip("Set TEST_ANALYTICS_DATABASE_URL to a separate empty migrated PostgreSQL database.")
    parsed = make_url(url)
    assert parsed.drivername == "postgresql+psycopg"
    with psycopg.connect(parsed.set(drivername="postgresql").render_as_string(hide_password=False),
                         options="-c timezone=UTC", row_factory=dict_row, autocommit=True) as conn:
        assert conn.execute("SELECT count(*) AS n FROM users").fetchone()["n"] == 0
        with conn.transaction(force_rollback=True):
            yield conn


class Scenario:
    def __init__(self, conn):
        self.conn = conn
        self.fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
        self.sequence = 0
        self.users = {}
        self.subscriptions = {}
        self.plans = {}
        self.versions = {}
        self.payments = {}
        self.channels = {}

    def put(self, table, primary="id", **fields):
        query = sql.SQL("INSERT INTO {} ({}) VALUES ({}) RETURNING {}").format(
            sql.Identifier(*table.split(".")), sql.SQL(",").join(map(sql.Identifier, fields)),
            sql.SQL(",").join(sql.Placeholder() for _ in fields), sql.Identifier(primary),
        )
        return self.conn.execute(query, tuple(fields.values())).fetchone()[primary]

    def key(self):
        self.sequence += 1
        return uuid5(NAMESPACE_URL, f"metric-scenario:{self.sequence}")

    def user(self, code, registered, channel="referral", country="US"):
        at = stamp(registered)
        self.users[code] = self.put("users", external_id=self.key(), registered_at=at, recorded_at=at,
                                    acquisition_channel_id=self.channels[channel])
        self.subscriptions[code] = self.put("subscriptions", user_id=self.users[code], recorded_at=at)
        self.state(code, "free", registered)
        self.event(code, "signup_completed", registered, properties={"country": country})

    def event(self, user, kind, when, recorded=None, properties=None, session_id=None):
        at = stamp(when)
        return self.put("events", external_id=self.key(), user_id=self.users[user], event_type=kind,
                        occurred_at=at, recorded_at=stamp(recorded) if recorded else at,
                        properties=Jsonb(properties or {}), session_id=session_id)

    def plan(self, code, price, months=1, currency="USD", effective="2025-01-01", key=None):
        if code not in self.plans:
            self.plans[code] = self.put("plans", code=code)
        at = stamp(effective)
        self.versions[key or code] = self.put(
            "plan_versions", plan_id=self.plans[code], name=code, currency=currency, price=Decimal(price),
            billing_months=months, effective_at=at, recorded_at=at,
        )

    def state(self, user, version, when):
        at = stamp(when)
        key = self.key()
        return self.put("subscription_events", external_id=key, subscription_id=self.subscriptions[user],
                        effective_at=at, recorded_at=at, source_sequence=self.sequence,
                        status="ended" if version is None else "active",
                        plan_version_id=None if version is None else self.versions[version])

    def payment(self, label, user, kind, amount, when, refund=None, currency="USD"):
        at = stamp(when)
        self.payments[label] = self.put(
            "payments", provider="fixture", external_id=label, subscription_id=self.subscriptions[user],
            currency=currency, amount=Decimal(amount), kind=kind, occurred_at=at, recorded_at=at,
            refund_of_id=self.payments[refund] if refund else None,
        )

    def load(self):
        for currency in ("USD", "EUR"):
            self.put("currencies", "code", code=currency)
        for channel in ("referral", "organic_search", "direct"):
            self.channels[channel] = self.put("acquisition_channels", code=channel, name=channel)
        for kind, active in (
            ("signup_completed", False), ("task_created", True), ("pricing_viewed", False),
            ("checkout_started", False), ("project_created", True), ("task_completed", True),
            ("onboarding_started", False), ("onboarding_completed", True), ("payment_failed", False),
        ):
            self.put("event_types", "code", code=kind, counts_as_activity=active)
        self.plan("free", "0")
        for code, plan in self.fixture["plan_versions"].items():
            self.plan(code, plan["price"], plan["billing_months"])
        for user in self.fixture["users"]:
            self.user(user["user"], user["registered_at"], user["channel"],
                      "GB" if user["user"] == "B" else "US")
        for user, days in self.fixture["activity_days_by_user"].items():
            for day in days:
                self.event(user, self.fixture["activity_event_type"],
                           f"{day}T{self.fixture['activity_event_default_time']}")
        for event in self.fixture["non_activity_events"]:
            self.event(event["user"], event["type"], event["occurred_at"])
        for state in self.fixture["paid_state_changes"]:
            self.state(state["user"], state["plan"], state["effective_at"])
        for payment in self.fixture["payments"]:
            self.payment(payment["id"], payment["user"], payment["kind"], payment["amount"],
                         payment["occurred_at"], payment.get("refund_of_id"))
        for spend in self.fixture["marketing_spend"]:
            self.put("marketing_spend", acquisition_channel_id=self.channels[spend["channel"]],
                     source="fixture", external_id=spend["channel"], spend_date=date.fromisoformat(spend["spend_date"]),
                     amount=Decimal(spend["amount"]), currency="USD", recorded_at=stamp(spend["spend_date"]))
        return self


@pytest.fixture
def scenario(connection):
    return Scenario(connection).load()


def test_activity_calendar_rolling_windows_sessions_and_filters(connection, scenario):
    scenario.event("A", "task_created", "2025-02-28")
    for user, end in (("A", "2025-03-31T12:01:00Z"), ("D", "2025-03-31T12:03:00Z"), ("A", None)):
        scenario.put("sessions", user_id=scenario.users[user], external_id=scenario.key(),
                     started_at=stamp("2025-03-31T12:00:00Z"), ended_at=stamp(end) if end else None,
                     recorded_at=stamp("2025-03-31T12:04:00Z"))
    rows = report(connection, "activity")
    expected = scenario.fixture["expected"]
    last = rows[-1]
    assert [last[k] for k in ("dau", "wau", "mau")] == [
        expected["dau_2025_03_31"], expected["rolling_wau_2025_03_31"], expected["rolling_mau_2025_03_31"],
    ]
    assert last["dau_mau"] == Decimal("0.5")
    assert last["wau_mau"] == Decimal("0.75")
    assert [last[k] for k in ("new_users", "returning_users", "sessions")] == [1, 1, 3]
    assert last["mean_session_seconds"] == last["median_session_seconds"] == 120
    assert last["sessions_per_user"] == Decimal("1.5")
    assert last["events_per_user"] == 2
    assert rows[4]["dau"] == 0
    assert report(connection, "activity", replace(MARCH, country="GB", channel="referral"))[-1]["mau"] == 1
    assert report(connection, "activity", replace(MARCH, country="GB", channel="organic_search"))[-1]["mau"] == 0
    scenario.event("B", "signup_completed", "2025-03-03", properties={"country": "US"})
    assert report(connection, "activity", replace(MARCH, country="US"))[-1]["mau"] == 3
    leading = report(connection, "activity", replace(MARCH, observed_from=MARCH.start))
    assert leading[0]["complete"] and leading[0]["wau"] is None and leading[0]["mau"] is None
    assert leading[6]["wau_complete"] and not leading[6]["mau_complete"]
    assert leading[29]["mau_complete"]
    partial = replace(MARCH, as_of=stamp("2025-03-31T14:00:00Z"))
    assert report(connection, "activity", partial)[-1]["dau"] is None


def test_funnels_temporal_order_distinct_users_and_censoring(connection, scenario):
    checkout = report(connection, "funnel", funnel="checkout", window_hours=24)
    assert [r["users"] for r in checkout] == [2, 1, 1]
    assert checkout[-1]["overall_conversion"] == Decimal("0.5")
    assert checkout[1]["lost_users"] == 1 and checkout[1]["loss_rate"] == Decimal("0.5")
    assert checkout[1]["mean_transition_seconds"] == checkout[1]["median_transition_seconds"] == 1800
    for user, project_at in (("A", "2025-03-02T00:00:00Z"), ("B", "2025-03-03T18:00:00Z")):
        scenario.event(user, "project_created", project_at)
        scenario.event(user, "task_completed", "2025-03-04T00:00:00Z")
    scenario.event("A", "task_created", "2025-03-03")
    scenario.event("A", "task_created", "2025-03-03T01:00:00Z")
    scenario.event("B", "task_created", "2025-03-01")
    scenario.event("A", "onboarding_started", "2025-03-01T01:00:00Z")
    scenario.event("A", "onboarding_completed", "2025-03-01T02:00:00Z")
    entrants = replace(MARCH, end=MARCH.start)
    assert [r["users"] for r in report(connection, "funnel", entrants, funnel="tasks")] == [2, 2, 1, 1]
    assert [r["users"] for r in report(connection, "funnel", entrants, funnel="tasks", mode="independent")] == [2, 2, 2, 2]
    assert report(connection, "funnel", entrants)[-1]["users"] == 1
    assert report(connection, "funnel", entrants, mode="independent")[-1]["users"] == 2
    assert report(connection, "funnel", entrants, funnel="activation", window_hours=336)[-1]["users"] == 2
    narrow = replace(entrants, as_of=stamp("2025-03-03"))
    assert report(connection, "funnel", narrow)[0]["censored_entrants"] == 2


def test_activation_uses_first_success_not_post_activation_renewal(connection, scenario):
    scenario.event("A", "project_created", "2025-03-11")
    scenario.payment("p6", "A", "charge", "9", "2025-03-20")
    rows = report(connection, "funnel", replace(MARCH, end=MARCH.start, country="US"),
                  funnel="activation", window_hours=720)
    assert [r["users"] for r in rows] == [1, 1, 0]


def test_cohorts_retention_matrices_censoring_and_splits(connection, scenario):
    daily = replace(MARCH, grain="day")
    cells = report(connection, "retention", daily)
    lookup = {(r["cohort"], r["period"]): r for r in cells}
    assert lookup[MARCH.start, 1]["cohort_size"] == 2
    assert lookup[MARCH.start, 1]["retention"] == Decimal("0.5")
    assert lookup[MARCH.start, 7]["retention"] == 0
    extra = RETENTION.run(connection, daily, **retention_parameters("classic", "none", [45]))
    assert next(r for r in extra if r["cohort"] == MARCH.end)["retention"] is None
    assert lookup[MARCH.end, 60]["mature"] is False
    monthly = report(connection, "retention", MARCH, matrix="month")
    assert monthly[0]["cohort_size"] == monthly[0]["returned_users"] == 4
    assert monthly[1]["retention"] == 0
    assert monthly[2]["retention"] is None
    weekly = report(connection, "retention", replace(MARCH, start=date(2025, 2, 24)), matrix="week")
    assert weekly[0]["cohort"] == date(2025, 2, 24) and weekly[0]["retention"] == 1
    assert weekly[1]["retention"] == Decimal("0.5")
    scenario.event("A", "onboarding_completed", "2025-03-01T01:00:00Z")
    groups = report(connection, "cohorts", daily, split="onboarding")
    assert {r["segment"] for r in groups if r["cohort"] == MARCH.start} == {"onboarded_d0", "not_onboarded_d0"}
    assert len(report(connection, "cohorts", daily, split="country")) == 4
    assert len(report(connection, "cohorts", daily, split="channel")) == 3


def test_historical_mrr_components_and_reconciliation(connection, scenario):
    march = report(connection, "mrr")[0]
    assert march["closing_mrr"] == Decimal(scenario.fixture["expected"]["mrr_before_2025_04_01"])
    assert march["arr"] == Decimal(scenario.fixture["expected"]["arr_before_2025_04_01"])
    assert march["new_mrr"] == 38 and march["opening_mrr"] == 0 and march["reconciled"]
    scenario.plan("pro", "29", effective="2025-04-02", key="new_pro")
    assert report(connection, "mrr", APRIL)[0]["churned_mrr"] == -19
    assert report(connection, "mrr", APRIL)[0]["closing_mrr"] == 19
    scenario.state("A", "new_pro", "2025-04-10")
    scenario.state("C", "basic", "2025-04-12")
    scenario.state("B", "pro", "2025-04-20")
    april = report(connection, "mrr", APRIL)[0]
    assert [april[k] for k in ("opening_mrr", "expansion_mrr", "contraction_mrr", "churned_mrr",
                              "reactivation_mrr", "closing_mrr")] == [38, 20, -1, -19, 19, 57]
    assert april["reconciled"]


def test_churn_distinguishes_behavior_paid_access_and_reactivation(connection, scenario):
    scenario.user("E", "2025-02-01")
    scenario.event("E", "task_created", "2025-02-10")
    scenario.event("E", "task_created", "2025-04-10")
    scenario.event("B", "task_created", "2025-04-20")
    row = report(connection, "churn", APRIL)[0]
    assert row["user_base"] == 2 and row["churned_users"] == row["reactivated_users"] == 1
    assert row["user_churn_rate"] == Decimal("0.5")
    assert row["paid_base"] == 3 and row["churned_subscribers"] == 1
    assert row["subscription_churn_rate"] == pytest.approx(Decimal(1) / 3)
    assert row["paid_access_ends"] == row["cancelled_subscriptions"] == 1
    assert row["scheduled_cancellations"] is None
    assert row["opening_mrr"] == 38 and row["lost_base_mrr"] == 19 and row["revenue_churn_rate"] == Decimal("0.5")
    scenario.state("B", "pro", "2025-04-22")
    restored = report(connection, "churn", APRIL)[0]
    assert restored["churned_subscribers"] == 0 and restored["reactivated_subscribers"] == 1


def test_cash_refunds_failure_rate_and_currency_isolation(connection, scenario):
    scenario.plan("eur_plan", "7", currency="EUR")
    scenario.state("D", "eur_plan", "2025-03-31")
    scenario.payment("eur", "D", "charge", "7", "2025-03-31", currency="EUR")
    scenario.event("B", "payment_failed", "2025-03-05")
    cash = report(connection, "cash")[0]
    assert [cash[k] for k in ("gross_cash", "refunds", "net_cash", "active_users", "paying_users")] == [148, 4, 144, 4, 3]
    assert cash["arpu"] == Decimal(scenario.fixture["expected"]["march_arpu"])
    assert cash["arppu"] == Decimal(scenario.fixture["expected"]["march_arppu"])
    assert cash["refund_rate"] == pytest.approx(Decimal(1) / 37)
    assert cash["payment_failure_rate"] == Decimal("0.2")
    assert report(connection, "cash", APRIL)[0]["net_cash"] == -19
    assert report(connection, "cash", replace(MARCH, currency="EUR"))[0]["net_cash"] == 7
    assert report(connection, "mrr", replace(MARCH, currency="EUR"))[0]["closing_mrr"] == 7


def test_overview_window_and_cash_match_full_reports(connection, scenario):
    for day in (date(2025, 3, 1), date(2025, 3, 7), date(2025, 3, 30), date(2025, 3, 31)):
        scope = replace(MARCH, end=day, observed_from=date(2025, 3, 1))
        daily = report(connection, "activity", scope)
        [snapshot] = OVERVIEW_ACTIVITY.run(connection, scope)
        for name in ("dau", "wau", "mau", "dau_mau"):
            assert snapshot[name] == daily[-1][name]
        assert snapshot["new_users"] == sum(row["new_users"] for row in daily)
        [cash] = OVERVIEW_NET_CASH.run(connection, scope)
        assert cash["net_cash"] == report(connection, "cash", scope)[0]["net_cash"]


def test_channel_unit_economics_horizons_zero_spend_and_country(connection, scenario):
    scope = replace(MARCH, end=MARCH.start, channel="referral", horizon=30)
    row = report(connection, "channels", scope)[0]
    assert [row[k] for k in ("registrations", "registration_share", "activation_d7", "paid_conversion",
                             "retention_d7", "retention_d30")] == [2, 1, 0, 1, 0, Decimal("0.5")]
    assert row["marketing_spend"] == 30 and row["cost_per_registration"] == 15
    assert row["cac"] == Decimal(scenario.fixture["expected"]["cac_30_days_referral_2025_03_01_cohort"])
    assert row["observed_ltv"] == Decimal(scenario.fixture["expected"]["ltv_30_days_2025_03_01_cohort"])
    assert row["ltv_cac"] == Decimal("0.8") and row["net_cash"] == 24
    assert row["ltv_cac"] == row["net_cash"] / row["marketing_spend"]
    assert report(connection, "unit-economics", scope)[0]["observed_ltv"] == 12
    assert report(connection, "channels", replace(scope, country="US"))[0]["cac"] is None
    assert report(connection, "channels", replace(scope, as_of=stamp("2025-03-20")))[0]["observed_ltv"] is None
    connection.execute("UPDATE marketing_spend SET amount=0")
    zero = report(connection, "channels", scope)[0]
    assert zero["cac"] == 0 and zero["ltv_cac"] is None


def test_financial_retention_uses_opening_customers_and_plan_versions(connection, scenario):
    march = report(connection, "mrr")[0]
    assert march["grr"] is march["nrr"] is None
    scenario.plan("basic", "15", effective="2025-04-01", key="basic_april")
    scenario.state("A", "basic_april", "2025-04-05")
    scenario.state("B", "pro", "2025-04-20")
    scenario.state("D", "basic", "2025-04-21")
    april = report(connection, "mrr", APRIL)[0]
    assert april["opening_mrr"] == 38 and april["closing_mrr"] == 53
    assert april["grr"] == 1 and april["nrr"] == pytest.approx(Decimal(44) / 38)
    assert april["paid_subscriptions"] == 4 and april["reconciled"]
    mix = REPORTS["plan-mix"].run(connection, APRIL, plan="basic")
    assert {row["plan_version_id"]: row["mrr"] for row in mix} == {
        scenario.versions["basic"]: Decimal(9), scenario.versions["basic_april"]: Decimal(15),
    }


def test_financial_cash_refunds_roll_up_and_rfm_assigns_each_customer_once(connection, scenario):
    rows = report(connection, "cash-trend", replace(MARCH, end=APRIL.end))
    assert [(row["gross_cash"], row["net_cash"], row["full_refunds"], row["partial_refunds"])
            for row in rows] == [(148, 144, 0, 1), (0, -19, 1, 0)]
    members = report(connection, "rfm", APRIL)
    summary = report(connection, "rfm-summary", APRIL)
    seg = [row for row in summary if row["grain"] == "segment"]
    heat = [row for row in summary if row["grain"] == "heatmap"]
    assert sum(row["users"] for row in seg) == sum(row["users"] for row in heat) == len(members) == 3
    assert sum(row["monetary"] for row in seg) == 125
    filtered = REPORTS["rfm"].run(connection, APRIL, rfm_segment=members[0]["segment"])
    assert {row["segment"] for row in filtered} == {members[0]["segment"]}


def test_cohort_ltv_uses_matching_population_maturity_and_cash_coverage(connection, scenario):
    scope = replace(MARCH, end=MARCH.start, channel="referral", horizon=30)
    scenario.user("E", "2025-03-01")
    comparable = report(connection, "channels", scope)[0]
    assert comparable["registrations"] == 3 and comparable["qualifying_payers"] == 2
    assert comparable["observed_ltv"] == 8 and comparable["cac"] == 15
    assert comparable["ltv_cac"] == Decimal("0.8")
    rows = REPORTS["cohort-ltv"].run(connection, scope, ltv_group="channel", maturity_floor=0)
    assert rows[0]["observed_ltv"] == 8 and rows[0]["coverage_status"] == "not_covered"
    assert not rows[2]["mature"] and rows[2]["observed_ltv"] is None
    common = REPORTS["cohort-ltv"].run(connection, scope, ltv_group="channel", maturity_floor=365)
    assert not common
    connection.execute("UPDATE marketing_spend SET amount=20")
    crossing = REPORTS["cohort-ltv"].run(connection, scope, ltv_group="monthly_channel", maturity_floor=0)[0]
    assert crossing["coverage_status"] == "covered" and crossing["coverage_day"] == 12 and crossing["cac"] == 10
    unavailable = REPORTS["cohort-ltv"].run(connection, replace(scope, country="US"), ltv_group="channel", maturity_floor=0)[0]
    assert unavailable["coverage_status"] == "spend_unavailable" and unavailable["coverage_day"] is None


def test_experiment_assignment_windows_and_maturity(connection, scenario):
    code = "project_creation_ui"
    exp = scenario.put("experiments", code=code, started_at=stamp("2025-03-01"),
                       ended_at=stamp("2025-04-20"), recorded_at=stamp("2025-03-01"))
    for arm in ("control", "treatment"):
        connection.execute("INSERT INTO experiment_variants VALUES (%s,%s,%s)", (exp, arm, arm == "control"))
    for user, arm, day in (("A", "control", 10), ("B", "treatment", 10), ("D", "treatment", 31)):
        at = stamp(f"2025-03-{day}T23:00:00Z")
        connection.execute("""INSERT INTO experiment_assignments
            (experiment_id,user_id,variant_code,assigned_at,recorded_at) VALUES (%s,%s,%s,%s,%s)""",
            (exp, scenario.users[user], arm, at, at))
    scenario.event("A", "project_created", "2025-03-10T22:00:00Z")
    scenario.event("B", "project_created", "2025-03-10T23:00:00Z")
    scenario.event("D", "project_created", "2025-04-01T08:00:00Z")
    [report_row] = analyze(connection, as_of=date(2025, 4, 1), code=code)
    primary = report_row["comparisons"][0]
    assert report_row["immature"] == 1 and report_row["provisional"]
    assert report_row["historical_target_events"] >= 1
    assert [primary[key] for key in ("control_n", "treatment_n", "control_events", "treatment_events")] == [1, 1, 0, 1]


def test_segments_followup_and_rfm(connection, scenario):
    members = {row["user_id"]: row for row in report(connection, "segments")}
    assert members[scenario.users["A"]]["behavior"] == "Active Users"
    assert members[scenario.users["B"]]["behavior"] == "Dormant Users"
    assert members[scenario.users["D"]]["behavior"] == "New Users"
    assert members[scenario.users["A"]]["paying"] and not members[scenario.users["D"]]["paying"]
    assert sum(r["followup_users"] for r in report(connection, "segment-summary")) == 4
    values = {r["user_id"]: r for r in report(connection, "rfm")}
    assert [values[scenario.users["A"]][k] for k in ("recency_days", "frequency", "monetary",
                                                      "r_score", "f_score", "m_score")] == [21, 1, 5, 3, 1, 1]
    assert next(r for r in report(connection, "rfm", APRIL) if r["user_id"] == scenario.users["B"])["monetary"] == 0
    for day in (24, 26, 27, 28, 29):
        scenario.event("A", "task_created", f"2025-03-{day}")
    scenario.event("B", "task_created", "2025-03-20")
    current = {row["user_id"]: row["behavior"] for row in report(connection, "segments")}
    assert current[scenario.users["A"]] == "Power Users"
    assert current[scenario.users["B"]] == "At Risk"
    after = {row["user_id"]: row["behavior"] for row in report(connection, "segments", APRIL)}
    assert after[scenario.users["C"]] == "Churned Users"


def test_late_event_scopes_and_read_through_recalculation(connection, scenario):
    fingerprint = "a" * 64
    scenario.put("etl.sources", "fingerprint", fingerprint=fingerprint, input_format="parquet",
                 manifest=Jsonb({"parameters": {"end": "2025-04-30"}}))
    run = scenario.put("etl.runs", source_id=fingerprint, source_path="fixture", status="succeeded",
                       finished_at=stamp("2025-04-04"))
    for day in (date(2025, 3, 3), date(2025, 3, 20)):
        scenario.put("etl.affected_periods", "period_start", run_id=run, grain="day", period_start=day, late_events=1)
    scenario.event("B", "task_created", "2025-03-20", recorded="2025-04-20")
    scenario.event("A", "project_created", "2025-03-03", recorded="2025-04-20")
    impact = report(connection, "late-impact", MARCH, run_id=run, window_hours=336)
    assert impact[-1]["wau_through"] == date(2025, 3, 26)
    assert impact[-1]["mau_through"] == date(2025, 4, 18)
    assert impact[-1]["cohort_days"] == [MARCH.start]
    assert impact[-1]["funnel_entrance_from"] == date(2025, 3, 6)
    before = replace(MARCH, as_of=stamp("2025-04-19"))
    assert report(connection, "activity", before)[19]["dau"] == 0
    assert report(connection, "activity")[19]["dau"] == 1
    for day, metric in ((date(2025, 3, 26), "wau"), (date(2025, 4, 18), "mau")):
        delta = report(connection, "activity", replace(MARCH, start=day, end=day))[0][metric]
        # Querying just the affected output date must agree with a full series.
        full = report(connection, "activity", replace(MARCH, end=APRIL.end))
        assert next(row[metric] for row in full if row["day"] == day) == delta
        assert report(connection, "activity", replace(before, start=day, end=day))[0][metric] == delta - 1
    options = retention_parameters("classic", "none", [19])
    current = RETENTION.run(connection, replace(MARCH, grain="day"), **options)
    old = RETENTION.run(connection, replace(before, grain="day"), **options)
    assert current[0]["retention"] == Decimal("0.5") and old[0]["retention"] == 0
    assert report(connection, "funnel", replace(MARCH, end=MARCH.start),
                  funnel="activation", window_hours=336)[-1]["users"] == 1
    assert report(connection, "funnel", replace(before, end=MARCH.start),
                  funnel="activation", window_hours=336)[-1]["users"] == 0


def test_all_reports_handle_empty_populations(connection):
    for name in REPORTS:
        rows = report(connection, name)
        if name == "activity":
            assert rows[0]["dau"] == rows[0]["wau"] == rows[0]["mau"] == 0 and rows[0]["dau_mau"] is None
        if name == "cash":
            assert rows[0]["gross_cash"] == 0 and rows[0]["arpu"] is None and rows[0]["payment_failure_rate"] is None
        if name == "churn":
            assert rows[0]["user_base"] == 0 and rows[0]["subscription_churn_rate"] is None
        if name == "mrr":
            assert rows[0]["closing_mrr"] == 0 and rows[0]["reconciled"]
        if name == "funnel":
            assert rows[-1]["users"] == 0 and rows[-1]["overall_conversion"] is None
        if name == "unit-economics":
            assert rows[0]["registrations"] == 0 and rows[0]["cac"] is None


def test_exports_preserve_decimal_and_readonly_snapshot():
    result = [{"day": date(2025, 1, 1), "amount": Decimal("0.10")}]
    encoded = StringIO()
    export(result, encoded, "json")
    assert json.loads(encoded.getvalue()) == [{"day": "2025-01-01", "amount": "0.10"}]
    encoded = StringIO()
    export(result, encoded, "csv")
    assert encoded.getvalue() == "day,amount\n2025-01-01,0.10\n"
    url = os.environ.get("TEST_ANALYTICS_DATABASE_URL")
    if url:
        with Analytics(url).snapshot() as conn:
            assert conn.execute("SHOW transaction_read_only").fetchone()["transaction_read_only"] == "on"
