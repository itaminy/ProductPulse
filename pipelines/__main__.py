"""Standalone entry point. Components can also be imported by an orchestrator."""

import argparse
import json
import logging
import os
from time import perf_counter

import psycopg
from sqlalchemy import make_url

from pipelines.extract import Source
from pipelines.load import load, persist_quality, quarantine_rows
from pipelines.monitoring import acquire, begin, finish
from pipelines.staging import stage
from pipelines.validation import validate
from synthetic.export import TABLE_SCHEMAS


LOG = logging.getLogger(__name__)
ORDER = [table for table in TABLE_SCHEMAS if table != "payments"] + ["payments", "signup_attempts"]


def run_etl(path, file_format, database_url, *, batch_size=8192, isolated_demo=False,
            expected_fingerprint=None):
    if batch_size < 1:
        raise ValueError("Batch size must be positive.")
    url = make_url(database_url)
    if url.drivername != "postgresql+psycopg":
        raise ValueError("A postgresql+psycopg URL is required.")
    start = perf_counter()
    timings = dict.fromkeys(("extract", "staging", "transform", "validation", "load",
                             "quarantine", "monitoring"), 0.0)
    source = Source(path, file_format)
    if expected_fingerprint is not None and source.fingerprint != expected_fingerprint:
        raise ValueError("Source changed after verification.")
    timings["extract"] += perf_counter() - start
    report = {}
    with psycopg.connect(url.set(drivername="postgresql").render_as_string(hide_password=False),
                         autocommit=True, options="-c timezone=UTC") as conn:
        acquire(conn)
        if isolated_demo:
            existing = conn.execute(
                "SELECT source_id FROM etl.runs WHERE status='succeeded'"
            ).fetchall()
            has_users = conn.execute("SELECT EXISTS (SELECT 1 FROM public.users)").fetchone()[0]
            if (existing and {row[0] for row in existing} != {source.fingerprint}) or (has_users and not existing):
                raise ValueError("Use a separate Compose project and database for this demo dataset.")
        run, previous = begin(conn, source)
        status = "replayed" if previous is not None else "succeeded"
        try:
            # Check the files even when their manifest claims to be a replay.
            began = perf_counter()
            source.verify_all()
            timings["extract"] += perf_counter() - began
            with conn.transaction():
                if previous is None:
                    for name in ORDER:
                        read = stage(conn, run, source, name, batch_size, timings)
                        began = perf_counter()
                        if name == "payments":
                            conn.execute("LOCK TABLE public.payments IN SHARE ROW EXCLUSIVE MODE")
                        validate(conn, source, name)
                        timings["validation"] += perf_counter() - began
                        began = perf_counter()
                        loaded = load(conn, run, source, name)
                        timings["load"] += perf_counter() - began
                        began = perf_counter()
                        quarantine_rows(conn, run, source, name)
                        timings["quarantine"] += perf_counter() - began
                        began = perf_counter()
                        report[name] = persist_quality(conn, run, name, read, loaded)
                        conn.execute("DROP TABLE incoming")
                        timings["monitoring"] += perf_counter() - began
                        LOG.info("%s: %s", name, report[name])
                    began = perf_counter()
                    source.verify_all()
                    timings["extract"] += perf_counter() - began
                timings["total"] = perf_counter() - start
                finish(conn, run, status, timings, replay_of=previous)
        except (Exception, KeyboardInterrupt) as error:
            timings["total"] = perf_counter() - start
            if not conn.closed:
                interrupted = isinstance(error, KeyboardInterrupt)
                finish(conn, run, "interrupted" if interrupted else "failed", timings,
                       error="Import interrupted by operator." if interrupted else type(error).__name__)
            raise
    return {"run_id": run, "status": status, "replay_of": previous,
            "source_fingerprint": source.fingerprint, "timings_seconds": {
                key: round(value, 6) for key, value in timings.items()
            }, "wall_seconds": round(perf_counter() - start, 6),
            "totals": {key: sum(counts[key] for counts in report.values())
                       for key in ("read", "accepted", "rejected", "skipped", "loaded")},
            "tables": report}


def main():
    parser = argparse.ArgumentParser(description="Load a ProductPulse dataset into PostgreSQL.")
    parser.add_argument("--source", required=True, help="Path to the Clean or Dirty directory.")
    parser.add_argument("--format", choices=("csv", "parquet"), default="parquet")
    parser.add_argument("--batch-size", type=int, default=8192)
    args = parser.parse_args()
    url = os.environ.get("DATABASE_URL")
    if not url:
        parser.error("Set DATABASE_URL.")
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    print(json.dumps(run_etl(args.source, args.format, url, batch_size=args.batch_size), indent=2))


if __name__ == "__main__":
    main()
