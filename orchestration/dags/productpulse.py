"""Airflow delegates all project imports to a separate Python environment."""
import json
import logging
import os
import subprocess
from datetime import datetime, timedelta, timezone

from airflow.sdk import Param, dag, get_current_context, task

LOG = logging.getLogger(__name__)
DEFAULT_ARGS = {"retries": 2, "retry_delay": timedelta(minutes=2), "execution_timeout": timedelta(hours=2)}
DAG_OPTIONS = {
    "start_date": datetime(2024, 1, 1, tzinfo=timezone.utc),
    "catchup": False,
    "max_active_runs": 1,
    "default_args": DEFAULT_ARGS,
    "tags": ["productpulse"],
}


def run(operation, *arguments):
    result = subprocess.run(
        ["/opt/productpulse/bin/python", "-m", "pipelines.orchestration", operation, *arguments],
        cwd="/opt/project", stdout=subprocess.PIPE, text=True, check=True, timeout=6600,
    )
    return json.loads(result.stdout)


def source_args():
    params = get_current_context()["params"]
    return ["--source", params["source"], "--input-format", params["format"]]


def key():
    context = get_current_context()
    return f"{context['dag'].dag_id}/{context['run_id']}"


@dag(dag_id="productpulse_ingestion", schedule=os.getenv("PRODUCTPULSE_INGEST_SCHEDULE") or None,
     params={"source": Param("small/clean", type="string", minLength=1, maxLength=180),
             "format": Param("parquet", enum=["csv", "parquet"])}, **DAG_OPTIONS)
def ingestion():
    @task
    def check_source():
        return run("source", *source_args())

    @task
    def verify_manifest():
        return run("manifest", *source_args())

    @task
    def check_migrations():
        return run("ready")

    @task
    def import_data(manifest):
        return run("load", *source_args(), "--fingerprint", manifest["fingerprint"])

    @task
    def verify_commit(result):
        committed = run("committed", "--run-id", str(result["run_id"]))
        if committed["fingerprint"] != result["source_fingerprint"]:
            raise RuntimeError("Committed run fingerprint differs from ETL result.")
        return result["run_id"]

    @task
    def check_quality(run_id):
        # Detailed output stays in task logs rather than XCom.
        report = run("quality", "--run-id", str(run_id))
        LOG.info("Checked %d tables, %d warnings", len(report["counts"]), len(report["warnings"]))
        return len(report["warnings"])

    @task
    def affected_periods(run_id):
        return run("late", "--run-id", str(run_id), "--key", key())

    @task
    def summarize(result, warnings, impact):
        LOG.info("Committed ETL %s | warnings=%s | late impact=%s", result, warnings, impact)

    source = check_source()
    manifest = verify_manifest()
    ready = check_migrations()
    source >> manifest >> ready
    result = import_data(manifest)
    ready >> result
    committed = verify_commit(result)
    warnings = check_quality(committed)
    impact = affected_periods(committed)
    warnings >> impact
    summarize(result, warnings, impact)


@dag(dag_id="productpulse_data_quality", schedule=os.getenv("PRODUCTPULSE_QUALITY_SCHEDULE") or None,
     **DAG_OPTIONS)
def data_quality():
    @task
    def check_database():
        run("ready")

    @task
    def audit_latest_run():
        LOG.info("Quality report: %s", run("quality"))

    check_database() >> audit_latest_run()


@dag(dag_id="productpulse_reporting", schedule=os.getenv("PRODUCTPULSE_REPORT_SCHEDULE") or None,
     params={"start": Param("2024-01-01", type="string", format="date"),
             "end": Param("2025-12-31", type="string", format="date"),
             "currency": Param("USD", type="string", pattern="^[A-Z]{3}$"),
             "format": Param("json", enum=["json", "csv"])}, **DAG_OPTIONS)
def reporting():
    @task
    def check_database():
        run("ready")

    @task
    def calculate_and_export():
        params = get_current_context()["params"]
        reports = run("report", "--key", key(), "--start", params["start"], "--end", params["end"],
                      "--currency", params["currency"], "--output-format", params["format"])
        LOG.info("Analytical exports: %s", reports)

    check_database() >> calculate_and_export()


ingestion()
data_quality()
reporting()
