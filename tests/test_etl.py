import json
import os
import shutil
import psycopg
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from sqlalchemy import make_url

import pipelines.__main__ as etl
from pipelines.extract import digest
from pipelines.monitoring import LOCK_KEY
from synthetic.__main__ import generate
from synthetic.config import Config
from synthetic.simulation import Simulation


@pytest.fixture(scope="module")
def source(tmp_path_factory):
    path = tmp_path_factory.mktemp("etl-source") / "small"
    generate(Config(), path)
    return path


@pytest.fixture
def empty_database():
    value = os.environ.get("TEST_ETL_DATABASE_URL")
    if not value:
        pytest.skip("Set TEST_ETL_DATABASE_URL to a dedicated empty migrated PostgreSQL database.")
    url = make_url(value)
    if url.drivername != "postgresql+psycopg":
        pytest.fail("TEST_ETL_DATABASE_URL must use postgresql+psycopg.")
    if url.database == "postgres" or value == os.environ.get("TEST_DATABASE_URL"):
        pytest.fail("Use a separate disposable database for the ETL tests.")
    from synthetic.export import TABLE_SCHEMAS

    tables = ", ".join(f"public.{name}" for name in TABLE_SCHEMAS)
    tables += (", etl.signup_attempts, etl.affected_periods, etl.quality, "
               "etl.quarantine, etl.runs, etl.sources")
    with open_db(url, autocommit=True) as conn:
        counts = conn.execute("SELECT " + ", ".join(
            f"(SELECT count(*) FROM {table})" for table in tables.split(", ")
        )).fetchone()
        if any(counts):
            pytest.fail("The disposable ETL database must be empty before each test.")
        try:
            yield url
        finally:
            conn.execute(f"TRUNCATE {tables} RESTART IDENTITY")


def open_db(url, **kwargs):
    return psycopg.connect(url.set(drivername="postgresql").render_as_string(hide_password=False), **kwargs)


def run(source, url, file_format="parquet"):
    return etl.run_etl(source, file_format, url, batch_size=5021)


def test_clean_load_and_replay(source, empty_database):
    first = run(source / "clean", empty_database)
    assert first["status"] == "succeeded"
    assert all(item["loaded"] == item["read"] and not item["rejected"] for item in first["tables"].values())
    second = run(source / "clean", empty_database)
    assert second["status"] == "replayed" and second["replay_of"] == first["run_id"]
    assert second["tables"] == {}
    with open_db(empty_database) as conn:
        assert conn.execute("SELECT count(*) FROM users").fetchone() == (1000,)
        assert conn.execute("SELECT count(*) FROM events").fetchone() == (54109,)
        assert conn.execute("SELECT count(*) FROM payments").fetchone() == (1417,)
        assert conn.execute("SELECT count(*) FROM etl.signup_attempts WHERE NOT completed").fetchone()[0] > 0
        assert conn.execute("SELECT count(*) FROM etl.affected_periods").fetchone() == (0,)
        assert conn.execute("""SELECT count(*) FROM etl.quality WHERE
            read_count<>accepted+rejected+skipped OR accepted<>loaded""").fetchone() == (0,)
        assert conn.execute("SELECT status FROM etl.runs ORDER BY id").fetchall() == [
            ("succeeded",), ("replayed",),
        ]


def test_dirty_quarantine_late_events_and_refund_policy(source, empty_database):
    result = run(source / "dirty", empty_database)
    assert result["tables"]["events"]["codes"] == {
        "MISSING_REQUIRED": 1, "OUTSIDE_OBSERVATION": 1, "UNKNOWN_REFERENCE": 1, "DUPLICATE_EXACT": 1,
    }
    assert result["tables"]["payments"]["codes"] == {
        "EXCESS_REFUND": 2, "INVALID_MONEY": 1, "INVALID_REFUND_TARGET": 1,
    }
    with open_db(empty_database) as conn:
        assert conn.execute("SELECT grain,late_events FROM etl.affected_periods ORDER BY grain").fetchall() == [
            ("day", 1), ("month", 1), ("week", 1),
        ]
        assert conn.execute("""SELECT count(*) FROM events
            WHERE recorded_at >= '2026-01-01T00:00:00Z'""").fetchone() == (1,)
        assert conn.execute("""SELECT count(*) FROM etl.quarantine
            WHERE run_id=%s AND source_file<>'' AND reason<>'' AND payload IS NOT NULL""",
                            (result["run_id"],)).fetchone() == (7,)
        assert conn.execute("""SELECT count(*) FROM (
            SELECT p.id FROM payments p JOIN payments r ON r.refund_of_id=p.id
            GROUP BY p.id HAVING sum(r.amount)>p.amount
        ) x""").fetchone() == (0,)
        with pytest.raises(psycopg.errors.CheckViolation), conn.transaction():
            conn.execute("UPDATE payments SET amount=-1 WHERE id=(SELECT min(id) FROM payments)")


def test_conflicting_identifier_and_csv_parity(source, empty_database, tmp_path):
    first = run(source / "clean", empty_database, "csv")
    assert first["tables"]["events"]["loaded"] == 54109
    equivalent = run(source / "clean", empty_database)
    assert all(item["skipped"] == item["read"] for item in equivalent["tables"].values())
    assert all(not item["rejected"] for item in equivalent["tables"].values())
    copy = tmp_path / "changed"
    shutil.copytree(source / "clean", copy)
    data_file = copy / "events.parquet"
    events = pq.read_table(data_file)
    index = events.schema.get_field_index("properties")
    properties = ['{"changed":true}', *events.column(index).to_pylist()[1:]]
    pq.write_table(events.set_column(index, events.schema.field(index), pa.array(properties)), data_file)
    refresh_manifest(copy, "events.parquet")
    changed = run(copy, empty_database)
    assert changed["tables"]["events"]["codes"] == {"KEY_CONFLICT": 1, "DUPLICATE_EXACT": 54108}
    with open_db(empty_database) as conn:
        assert conn.execute("SELECT properties ? 'changed' FROM events WHERE id=1").fetchone() == (False,)


def refresh_manifest(path, relative):
    manifest_path = path / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    file = path / relative
    entry = next(entry for entry in manifest["files"] if entry["path"] == relative)
    entry.update(bytes=file.stat().st_size, sha256=digest(file))
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")


@pytest.mark.parametrize(("error_type", "status", "public_error"), [
    (RuntimeError, "failed", "RuntimeError"),
    (KeyboardInterrupt, "interrupted", "Import interrupted by operator."),
])
def test_rollback_and_recovery_after_interruption(source, empty_database, monkeypatch, error_type, status, public_error):
    original = etl.load

    def fail_at_events(conn, run_id, origin, name):
        if name == "events":
            raise error_type("injected failure")
        return original(conn, run_id, origin, name)

    monkeypatch.setattr(etl, "load", fail_at_events)
    with pytest.raises(error_type, match="injected failure"):
        run(source / "clean", empty_database)
    with open_db(empty_database) as conn:
        assert conn.execute("SELECT status,error FROM etl.runs").fetchall() == [(status, public_error)]
        assert conn.execute("SELECT count(*) FROM users").fetchone() == (0,)
        assert conn.execute("SELECT count(*) FROM etl.quality").fetchone() == (0,)
        conn.execute("""INSERT INTO etl.runs(source_id,source_path,status)
            SELECT fingerprint,'interrupted-worker','running' FROM etl.sources""")
    monkeypatch.setattr(etl, "load", original)
    assert run(source / "clean", empty_database)["status"] == "succeeded"
    with open_db(empty_database) as conn:
        assert conn.execute("SELECT status FROM etl.runs ORDER BY id").fetchall() == [
            (status,), ("interrupted",), ("succeeded",),
        ]


def test_advisory_lock_blocks_a_second_import(source, empty_database):
    with open_db(empty_database) as conn:
        conn.execute("SELECT pg_advisory_lock(%s)", (LOCK_KEY,))
        with pytest.raises(RuntimeError, match="Another ProductPulse import"):
            run(source / "clean", empty_database)
        assert conn.execute("SELECT count(*) FROM etl.runs").fetchone() == (0,)


def test_experiment_configuration_scales_without_generating_full():
    assert [len(Simulation(Config(size=size), None).experiments)
            for size in ("small", "medium", "full")] == [7, 11, 15]


def test_multiple_dirty_cases_are_configurable(tmp_path):
    path = tmp_path / "dirty-test"
    generate(Config(), path, formats=("parquet",), mode="dirty", defect_count=3)
    manifest = json.loads((path / "dirty/manifest.json").read_text(encoding="utf-8"))
    assert set(manifest["defects"].values()) == {3}
    assert manifest["parameters"]["defect_count"] == 3
