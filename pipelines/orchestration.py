"""Orchestration operations independent of the Airflow installation."""
import argparse
import hashlib
import json
import logging
import os
from datetime import date
from pathlib import Path
from tempfile import NamedTemporaryFile

from alembic.config import Config
from alembic.script import ScriptDirectory
from psycopg import sql

from analytics import Analytics, Scope
from analytics.reports import REPORTS, export, report_parameters
from pipelines.__main__ import run_etl
from pipelines.extract import Source
from pipelines.staging import destination
from scripts.audit_dataset import CHECKS

LOG = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parents[1]
KEY_METRICS = ("activity", "churn", "cash", "mrr")


def source_path(root, relative):
    root = root.resolve()
    path = (root / relative).resolve()
    if path == root or not path.is_relative_to(root) or not (path / "manifest.json").is_file():
        raise ValueError("Choose a dataset directory containing manifest.json under the source mount.")
    return path


def readiness(conn):
    unavailable = "ProductPulse database requires the current Alembic migration."
    relations = conn.execute("""SELECT to_regclass('public.alembic_version') AS version_table,
        to_regclass('etl.runs') AS runs_table""").fetchone()
    if not all(relations.values()):
        raise RuntimeError(unavailable)
    config = Config(ROOT / "alembic.ini")
    config.set_main_option("script_location", str(ROOT / "database" / "migrations"))
    heads = set(ScriptDirectory.from_config(config).get_heads())
    actual = {row["version_num"] for row in conn.execute("SELECT version_num FROM public.alembic_version")}
    if heads != actual:
        raise RuntimeError(unavailable)


def committed_run(conn, run_id):
    row = conn.execute("""SELECT r.id, r.status, r.replay_of, r.source_id, s.manifest
        FROM etl.runs r JOIN etl.sources s ON s.fingerprint = r.source_id
        WHERE r.id = %s""", (run_id,)).fetchone()
    if not row or row["status"] not in ("succeeded", "replayed"):
        raise RuntimeError("ETL did not commit a successful or replayed run.")
    return row


def quality(conn, run_id=None):
    readiness(conn)
    latest = conn.execute("SELECT id, status FROM etl.runs ORDER BY id DESC LIMIT 1").fetchone()
    if run_id is None:
        if not latest:
            raise RuntimeError("No ETL execution found.")
        run_id = latest["id"]
    run = committed_run(conn, run_id)
    original = run["replay_of"] or run_id
    parameters = run["manifest"]["parameters"]
    tables = run["manifest"]["rows"] | run["manifest"]["source_rows"]
    counts = {}
    warnings = []
    critical = []
    for row in conn.execute("""SELECT q.table_name, q.read_count, q.loaded, q.rejected, q.skipped,
        (SELECT count(*) FROM etl.quarantine b WHERE b.run_id=q.run_id AND b.table_name=q.table_name) AS quarantined
        FROM etl.quality q WHERE q.run_id=%s""", (original,)):
        name = row["table_name"]
        if name not in tables:
            raise RuntimeError("Unexpected table in ETL quality records.")
        relation = sql.Identifier(*destination(name).split("."))
        count = conn.execute(sql.SQL("SELECT count(*) AS n FROM {}").format(relation)).fetchone()["n"]
        counts[name] = dict(row) | {"current_rows": count}
        if row["read_count"] != tables[name] or row["quarantined"] != row["rejected"] or count < row["loaded"]:
            critical.append(f"{name}: inconsistent source, quarantine or loaded counts")
        if row["rejected"] or row["skipped"]:
            warnings.append(f"{name}: rejected={row['rejected']} skipped={row['skipped']}")
    if set(counts) != set(tables):
        critical.append("Missing ETL table summaries")
    # The active validated constraints enforce uniqueness, FK and row-level payment checks.
    # Use all committed manifest windows when a database contains incremental sources.
    window = conn.execute("""SELECT min((s.manifest->'parameters'->>'start')::date) AS start,
        max((s.manifest->'parameters'->>'end')::date) + 1 AS stop
        FROM etl.runs r JOIN etl.sources s ON s.fingerprint=r.source_id
        WHERE r.status='succeeded'""").fetchone()
    for name, query in CHECKS.items():
        if next(iter(conn.execute(query, window).fetchone().values())):
            critical.append(name)
    if latest["status"] not in ("succeeded", "replayed"):
        warnings.append(f"Latest ETL status: {latest['status']}")
    for warning in warnings:
        LOG.warning("%s", warning)
    if critical:
        raise RuntimeError("Critical data quality: " + ", ".join(critical))
    return {"run_id": run_id, "counts": counts, "warnings": warnings, "parameters": parameters}


def write_report(run_key, name, rows, output_format):
    directory = Path(os.getenv("PRODUCTPULSE_REPORT_DIR", "/opt/airflow/reports"))
    directory = directory / hashlib.sha256(run_key.encode()).hexdigest()[:24]
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / f"{name}.{output_format}"
    with NamedTemporaryFile(mode="w", encoding="utf-8", newline="", dir=directory, delete=False) as stream:
        temp = Path(stream.name)
        try:
            export(rows, stream, output_format)
            stream.close()
            temp.replace(target)
        finally:
            temp.unlink(missing_ok=True)
    LOG.info("Exported %s", target)
    return str(target)


def operate(args):
    operation = args.operation
    if operation in ("source", "manifest", "load"):
        path = source_path(Path(os.getenv("PRODUCTPULSE_DATA_ROOT", "/datasets")), args.source)
        if operation == "source":
            return {"source": args.source}
        if operation == "manifest":
            source = Source(path, args.input_format)
            source.verify_all()
            return {"fingerprint": source.fingerprint}
        result = run_etl(path, args.input_format, os.environ["DATABASE_URL"],
                         expected_fingerprint=args.fingerprint)
        return {key: result[key] for key in ("run_id", "status", "source_fingerprint", "totals")}
    with Analytics(os.environ["DATABASE_URL"]).snapshot() as conn:
        if operation == "quality":
            return quality(conn, args.run_id)
        readiness(conn)
        if operation == "ready":
            return {"ready": True}
        if operation == "committed":
            row = committed_run(conn, args.run_id)
            return {"status": row["status"], "fingerprint": row["source_id"]}
        if operation == "late":
            row = committed_run(conn, args.run_id)
            params = row["manifest"]["parameters"]
            scope = Scope(date.fromisoformat(params["start"]), date.fromisoformat(params["end"]))
            rows = REPORTS["late-impact"].run(conn, scope, **report_parameters(
                "late-impact", run_id=row["replay_of"] or args.run_id,
            ))
            return {"late_impact": write_report(args.key, "late-impact", rows, "json"), "periods": len(rows)}
        if not conn.execute("SELECT EXISTS (SELECT 1 FROM users) AS present").fetchone()["present"]:
            raise RuntimeError("Load analytical facts before building a report.")
        scope = Scope(date.fromisoformat(args.start), date.fromisoformat(args.end), currency=args.currency)
        return {name: write_report(args.key, name, REPORTS[name].run(
            conn, scope, **report_parameters(name)), args.output_format) for name in KEY_METRICS}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("source", "manifest", "ready", "load", "committed", "quality", "late", "report"))
    parser.add_argument("--source", default="small/clean")
    parser.add_argument("--input-format", choices=("csv", "parquet"), default="parquet")
    parser.add_argument("--run-id", type=int)
    parser.add_argument("--fingerprint")
    parser.add_argument("--key", default="manual")
    parser.add_argument("--start", default="2024-01-01")
    parser.add_argument("--end", default="2025-12-31")
    parser.add_argument("--currency", default="USD")
    parser.add_argument("--output-format", choices=("json", "csv"), default="json")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    print(json.dumps(operate(args)))


if __name__ == "__main__":
    main()
