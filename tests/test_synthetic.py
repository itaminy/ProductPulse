import hashlib
import json
import os
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from decimal import Decimal

import pyarrow as pa
import pyarrow.csv as csv
import pyarrow.parquet as pq
import pytest
from sqlalchemy import UniqueConstraint

from database.models import Base
from synthetic.__main__ import generate
from synthetic.config import Config, DAY
from synthetic.export import SCHEMAS, TABLE_SCHEMAS
from synthetic.simulation import month_due


@pytest.fixture(scope="module")
def dataset(tmp_path_factory):
    path = tmp_path_factory.mktemp("dataset") / "small"
    generate(Config(), path)
    return path


@pytest.fixture(scope="module")
def clean(dataset):
    path = dataset / "clean"
    return {
        name: parquet_rows(path / ("sources" if name == "signup_attempts" else "") / f"{name}.parquet")
        for name in SCHEMAS
    }


def manifest(path):
    return json.loads((path / "manifest.json").read_text(encoding="utf-8"))


def parquet_rows(path):
    table = pq.read_table(path)
    timestamps = []
    for index, field in enumerate(table.schema):
        if pa.types.is_timestamp(field.type):
            naive = pa.timestamp("us")
            table = table.set_column(index, field.with_type(naive), table.column(index).cast(naive))
            timestamps.append(field.name)
    rows = table.to_pylist()
    for row in rows:
        for name in timestamps:
            if row[name] is not None:
                row[name] = row[name].replace(tzinfo=timezone.utc)
    return rows


def test_same_seed_reproduces_files_and_other_seed_changes_them(tmp_path):
    start = date(2024, 1, 1)
    for name, seed in (("first", 10), ("repeat", 10), ("other", 11)):
        generate(Config(start=start, end=start + 30 * DAY, seed=seed, batch_size=137),
                 tmp_path / name, formats=("parquet",), mode="clean")
    first = manifest(tmp_path / "first" / "clean")
    repeat = manifest(tmp_path / "repeat" / "clean")
    other = manifest(tmp_path / "other" / "clean")
    assert first == repeat
    first_hashes = {entry["path"]: entry["sha256"] for entry in first["files"]}
    other_hashes = {entry["path"]: entry["sha256"] for entry in other["files"]}
    for export in ("users.parquet", "events.parquet", "experiment_assignments.parquet"):
        assert first_hashes[export] != other_hashes[export]


@pytest.mark.parametrize("mode", ["clean", "dirty"])
def test_export_schema_csv_parquet_parity_and_checksums(dataset, mode):
    path = dataset / mode
    report = manifest(path)
    assert report["schema_revision"] == "0001"
    for name, schema in SCHEMAS.items():
        directory = path / ("sources" if name == "signup_attempts" else "")
        as_parquet = pq.read_table(directory / f"{name}.parquet")
        as_csv = csv.read_csv(
            directory / f"{name}.csv",
            convert_options=csv.ConvertOptions(
                column_types=schema, strings_can_be_null=True, quoted_strings_can_be_null=False,
            ),
        )
        assert as_parquet.schema.names == schema.names
        assert as_parquet.equals(as_csv.cast(as_parquet.schema))
        assert len(as_parquet) == (report["rows"] | report["source_rows"])[name]
    for entry in report["files"]:
        file = path / entry["path"]
        assert file.stat().st_size == entry["bytes"]
        assert hashlib.sha256(file.read_bytes()).hexdigest() == entry["sha256"]
    assert set(TABLE_SCHEMAS) == set(Base.metadata.tables)
    assert not (path / "ground_truth.json").exists()


def test_database_keys_and_foreign_keys(clean):
    for table in Base.metadata.sorted_tables:
        rows = clean[table.name]
        for column in table.columns:
            if not column.nullable and column.computed is None:
                assert all(row[column.name] is not None for row in rows)
        for constraint in [table.primary_key, *[
            c for c in table.constraints if isinstance(c, UniqueConstraint)
        ]]:
            fields = list(constraint.columns.keys())
            if any(field not in TABLE_SCHEMAS[table.name].names for field in fields):
                continue
            keys = [tuple(row[field] for field in fields) for row in rows]
            assert len(set(keys)) == len(keys), constraint.name
        for constraint in table.foreign_key_constraints:
            fields = [element.parent.name for element in constraint.elements]
            if any(field not in TABLE_SCHEMAS[table.name].names for field in fields):
                continue  # The computed charge FK is verified by the payment and PostgreSQL tests.
            targets = [element.column.name for element in constraint.elements]
            valid = {tuple(row[field] for field in targets)
                     for row in clean[constraint.referred_table.name]}
            for row in rows:
                key = tuple(row[field] for field in fields)
                assert None in key or key in valid, constraint.name


def test_events_sessions_observation_window_and_countries(clean):
    config = Config()
    assert len(clean["users"]) == config.users
    assert 8_000 <= len(clean["sessions"]) <= 12_000
    assert 40_000 <= len(clean["events"]) <= 60_000
    registrations = {row["id"]: row["registered_at"] for row in clean["users"]}
    sessions = {row["id"]: row for row in clean["sessions"]}
    assert all(config.first <= when < config.stop for when in registrations.values())
    for session in sessions.values():
        assert registrations[session["user_id"]] <= session["started_at"] <= session["ended_at"]
        assert session["ended_at"] <= session["recorded_at"] < config.stop
    countries = set()
    for event in clean["events"]:
        when = event["occurred_at"]
        assert registrations[event["user_id"]] <= when <= event["recorded_at"] < config.stop
        if event["session_id"] is not None:
            session = sessions[event["session_id"]]
            assert session["user_id"] == event["user_id"]
            assert session["started_at"] <= when <= session["ended_at"]
        if event["event_type"] == "signup_completed":
            countries.add(json.loads(event["properties"])["country"])
    assert len(countries) == 30


def test_subscription_contracts_charges_and_refunds(clean):
    registrations = {row["id"]: row["registered_at"] for row in clean["users"]}
    subscribers = {row["id"]: row["user_id"] for row in clean["subscriptions"]}
    versions = {row["id"]: row for row in clean["plan_versions"]}
    histories = defaultdict(list)
    for event in clean["subscription_events"]:
        histories[event["subscription_id"]].append(event)
        if event["status"] == "active":
            assert versions[event["plan_version_id"]]["effective_at"] <= event["effective_at"]
        else:
            assert event["status"] == "ended" and event["plan_version_id"] is None
        assert event["effective_at"] <= event["recorded_at"] < Config().stop
    for subscription, history in histories.items():
        assert history == sorted(history, key=lambda row: (row["effective_at"], row["source_sequence"]))
        first = history[0]
        assert first["effective_at"] == registrations[subscribers[subscription]]
        assert versions[first["plan_version_id"]]["price"] == 0
    charges = {row["id"]: row for row in clean["payments"] if row["kind"] == "charge"}
    totals = defaultdict(Decimal)
    for payment in clean["payments"]:
        assert payment["amount"] > 0
        when = payment["occurred_at"]
        assert registrations[subscribers[payment["subscription_id"]]] <= when
        assert when <= payment["recorded_at"] < Config().stop
        if payment["kind"] == "charge":
            applicable = [row for row in histories[payment["subscription_id"]] if row["effective_at"] <= when]
            assert applicable[-1]["status"] == "active"
            price = versions[applicable[-1]["plan_version_id"]]
            assert (payment["amount"], payment["currency"]) == (price["price"], price["currency"])
            assert payment["refund_of_id"] is None
        else:
            original = charges[payment["refund_of_id"]]
            assert original["occurred_at"] < when
            assert original["currency"] == payment["currency"]
            assert original["subscription_id"] == payment["subscription_id"]
            totals[original["id"]] += payment["amount"]
    assert any(amount == charges[key]["amount"] for key, amount in totals.items())
    assert any(amount < charges[key]["amount"] for key, amount in totals.items())
    assert all(amount <= charges[key]["amount"] for key, amount in totals.items())


def test_monthly_billing_preserves_anchor_after_leap_february():
    january = datetime(2024, 1, 31, tzinfo=timezone.utc)
    february = month_due(january, 31)
    assert february == datetime(2024, 2, 29, tzinfo=timezone.utc)
    assert month_due(february, 31) == datetime(2024, 3, 31, tzinfo=timezone.utc)


def test_experiment_assignment_windows_and_signup_denominator(clean):
    experiments = {row["id"]: row for row in clean["experiments"]}
    users = {row["id"]: row["registered_at"] for row in clean["users"]}
    assignments = {(row["experiment_id"], row["user_id"]): row["variant_code"]
                   for row in clean["experiment_assignments"]}
    assert len(experiments) == 7
    groups = defaultdict(Counter)
    for row in clean["experiment_assignments"]:
        experiment = experiments[row["experiment_id"]]
        assigned = row["assigned_at"]
        assert experiment["started_at"] <= assigned < experiment["ended_at"]
        assert assigned >= users[row["user_id"]]
        groups[row["experiment_id"]][row["variant_code"]] += 1
    assert set(groups) == set(experiments)
    for counts in groups.values():
        assert .25 < counts["control"] / sum(counts.values()) < .75
    signup = next(key for key, row in experiments.items() if row["code"] == "signup_simplification")
    attempts = clean["signup_attempts"]
    assert len({row["attempt_id"] for row in attempts}) == len(attempts)
    assert {row["completed"] for row in attempts} == {True, False}
    for row in attempts:
        if row["completed"]:
            assert assignments[signup, row["user_id"]] == row["variant_code"]
        else:
            assert row["user_id"] is None


def test_dirty_defects_are_isolated_and_counted(dataset, clean):
    path = dataset / "dirty"
    expected = {
        "duplicate_event": 1, "missing_value": 1, "unknown_id": 1, "invalid_date": 1,
        "late_event": 1, "invalid_amount": 1, "excess_refund": 1,
    }
    assert manifest(path)["defects"] == expected
    assert manifest(dataset / "clean")["defects"] == {}
    events = parquet_rows(path / "events.parquet")
    assert len(events) == len(clean["events"]) + 1
    assert events[0] == events[1]
    assert events[2]["event_type"] is None
    assert events[3]["user_id"] == -1
    assert events[4]["occurred_at"] >= Config().stop
    assert events[5]["occurred_at"] < Config().stop <= events[5]["recorded_at"]
    assert events[6:] == clean["events"][5:]
    payments = parquet_rows(path / "payments.parquet")
    assert sum(row["amount"] < 0 for row in payments) == 1
    injected = [row for row in payments if row["external_id"].startswith("dirty-excess-refund-")]
    assert len(injected) == 2
    original = injected[0]["refund_of_id"]
    assert injected[1]["refund_of_id"] == original
    related = [row for row in payments if row["refund_of_id"] == original]
    charge = next(row for row in payments if row["id"] == original)
    assert all(0 < row["amount"] < charge["amount"] for row in injected)
    assert sum(row["amount"] for row in related) > charge["amount"]
    assert len(payments) == len(clean["payments"]) + 2


def test_clean_csv_loads_into_migrated_postgres(dataset):
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set TEST_DATABASE_URL to an empty migrated PostgreSQL database.")
    from psycopg import connect, sql
    from sqlalchemy import make_url

    connection_url = make_url(url)
    assert connection_url.drivername == "postgresql+psycopg"
    path = dataset / "clean"
    counts = manifest(path)["rows"]
    with connect(connection_url.set(drivername="postgresql").render_as_string(hide_password=False)) as conn:
        with conn.cursor() as cursor:
            for name, schema in TABLE_SCHEMAS.items():
                table = sql.Identifier(name)
                cursor.execute(sql.SQL("SELECT COUNT(*) FROM {}").format(table))
                assert cursor.fetchone()[0] == 0, "This test requires a dedicated empty database."
                columns = sql.SQL(", ").join(map(sql.Identifier, schema.names))
                query = sql.SQL("COPY {} ({}) FROM STDIN WITH (FORMAT CSV, HEADER TRUE)").format(table, columns)
                with cursor.copy(query) as copy, (path / f"{name}.csv").open("rb") as stream:
                    for block in iter(lambda: stream.read(65536), b""):
                        copy.write(block)
                assert cursor.rowcount == counts[name]
        conn.rollback()
