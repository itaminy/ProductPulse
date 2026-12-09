"""Verify loaded facts against Parquet manifests and report PostgreSQL storage."""

import argparse
import json
import os
from pathlib import Path

from psycopg import sql

from analytics import Analytics
from pipelines.extract import Source
from pipelines.staging import destination


CHECKS = {
    "invalid_events": """SELECT count(*) FROM events e JOIN users u ON u.id=e.user_id
        WHERE e.occurred_at<u.registered_at OR e.occurred_at < %(start)s OR e.occurred_at >= %(stop)s""",
    "invalid_plan_versions": """SELECT count(*) FROM subscription_events h JOIN plan_versions v ON v.id=h.plan_version_id
        WHERE h.effective_at < v.effective_at""",
    "over_refunded_charges": """SELECT count(*) FROM (SELECT charge.id FROM payments charge
        JOIN payments refund ON refund.refund_of_id=charge.id GROUP BY charge.id HAVING sum(refund.amount)>charge.amount) q""",
    "invalid_experiment_assignments": """SELECT count(*) FROM experiment_assignments a JOIN users u ON u.id=a.user_id
        JOIN experiments e ON e.id=a.experiment_id
        WHERE a.assigned_at<greatest(e.started_at,u.registered_at) OR a.assigned_at>=e.ended_at""",
    "unvalidated_constraints": """SELECT count(*) FROM pg_constraint c JOIN pg_namespace n ON n.oid=c.connamespace
        WHERE n.nspname IN ('public','etl') AND NOT c.convalidated""",
}


def audit(conn, primary, repeat=None):
    source = Source(primary, "parquet")
    expected = source.manifest["rows"] | source.manifest["source_rows"]
    counts = {}
    for table, declared in expected.items():
        source.verify(table)
        identifier = sql.Identifier(*destination(table).split("."))
        actual = conn.execute(sql.SQL("SELECT count(*) AS rows FROM {}").format(identifier)).fetchone()["rows"]
        counts[table] = {"manifest_rows": declared, "database_rows": actual, "match": declared == actual}
    storage = conn.execute("""SELECT schemaname AS schema, relname AS name,
        pg_table_size(relid) AS table_bytes, pg_indexes_size(relid) AS index_bytes,
        pg_total_relation_size(relid) AS total_bytes FROM pg_stat_user_tables
        ORDER BY pg_total_relation_size(relid) DESC""").fetchall()
    params = source.manifest["parameters"]
    from datetime import date, timedelta

    window = {"start": date.fromisoformat(params["start"]), "stop": date.fromisoformat(params["end"]) + timedelta(days=1)}
    checks = {name: next(iter(conn.execute(query, window).fetchone().values())) for name, query in CHECKS.items()}
    database = conn.execute("""SELECT pg_database_size(current_database()) AS bytes, temp_files, temp_bytes
        FROM pg_stat_database WHERE datname=current_database()""").fetchone()
    repeated = None
    if repeat is not None:
        other = Source(repeat, "parquet")
        for table in expected:
            other.verify(table)
        repeated = source.fingerprint == other.fingerprint
    return {"fingerprint": source.fingerprint, "reproducible": repeated, "counts": counts,
            "checks": checks, "storage": storage, "database": database}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--path", type=Path, required=True)
    parser.add_argument("--repeat", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    with Analytics(os.environ["DATABASE_URL"]).snapshot() as conn:
        result = audit(conn, args.path, args.repeat)
    args.output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    if any(result["checks"].values()) or not all(row["match"] for row in result["counts"].values()) or result["reproducible"] is False:
        raise SystemExit("Dataset audit detected a mismatch.")


if __name__ == "__main__":
    main()
