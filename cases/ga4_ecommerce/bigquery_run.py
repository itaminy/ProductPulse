"""Dry-run and export GA4 aggregates from the billing-disabled ProductPulse Sandbox."""

import argparse
import csv
import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .analysis import REPORTS, SOURCE, render

PROJECT = "productpulse-516712"
LOCATION = "US"
MIB = 1024**2
SANDBOX_LIMIT = 10**12


def report_hash(name):
    return hashlib.sha256(render(name).encode()).hexdigest()


def cap_bytes(name, estimate):
    if estimate < 0:
        raise ValueError(f"{name}: negative scan estimate")
    # Allow for per-table minimum billing and rounding on the wildcard scans.
    overhead = 16 * MIB if name == "inventory" else 1024 * MIB
    with_margin = estimate + (estimate + 9) // 10 + overhead
    return ((with_margin + MIB - 1) // MIB) * MIB


def budget(plan, remaining_bytes):
    if plan["project"] != PROJECT or plan["location"] != LOCATION or plan["source"] != SOURCE:
        raise ValueError("The plan belongs to a different project, location, or source.")
    reports = plan["reports"]
    if set(reports) != set(REPORTS):
        raise ValueError("The plan must include successful dry runs for all 12 reports.")
    caps = {}
    for name in REPORTS:
        item = reports[name]
        if item["sql_sha256"] != report_hash(name):
            raise ValueError(f"{name}: SQL has changed; repeat the dry run.")
        expected_cap = cap_bytes(name, item["estimated_bytes"])
        if item["maximum_bytes_billed"] != expected_cap:
            raise ValueError(f"{name}: the byte cap differs from the dry-run plan.")
        caps[name] = expected_cap
    if remaining_bytes < sum(caps.values()):
        raise ValueError("The sum of per-job caps exceeds the verified remaining Sandbox allowance.")
    return caps


def project_usage(client, query_type, now):
    """Conservative project-local usage from the Jobs API, without a query job."""
    since = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0) - timedelta(days=1)
    used = 0
    queries = 0
    for summary in client.list_jobs(all_users=True, min_creation_time=since):
        if not isinstance(summary, query_type):
            continue
        job = client.get_job(summary.job_id, location=summary.location or LOCATION)
        if job.state != "DONE":
            raise ValueError("A query is still active; check usage again after it completes.")
        if job.total_bytes_billed is None and not job.error_result and not job.cache_hit:
            raise ValueError("A completed query has no billing statistics; verify quota manually.")
        used += job.total_bytes_billed or 0
        queries += 1
    return {"project": PROJECT, "included_from_utc": since.isoformat(), "completed_queries": queries,
            "billed_bytes": used, "project_only_remaining_bytes": max(0, SANDBOX_LIMIT - used)}


def dry_run(client, config_type, output):
    reports = {}
    failures = []
    for name in REPORTS:
        try:
            job = client.query(render(name), job_config=config_type(dry_run=True, use_query_cache=False),
                               job_retry=None)
            estimate = job.total_bytes_processed
            if estimate is None:
                raise ValueError("BigQuery did not report a scan estimate.")
            cap = cap_bytes(name, estimate)
            reports[name] = {"estimated_bytes": estimate, "maximum_bytes_billed": cap,
                             "sql_sha256": report_hash(name)}
            print(f"{name}: estimated {estimate:,} bytes, cap {cap:,} bytes", flush=True)
        except Exception as error:
            failures.append(name)
            print(f"{name}: dry run failed: {error}", flush=True)
    if failures:
        raise SystemExit("Dry run incomplete: " + ", ".join(failures))
    plan = {
        "project": PROJECT, "location": LOCATION, "source": SOURCE, "reports": reports,
        "estimated_bytes": sum(item["estimated_bytes"] for item in reports.values()),
        "sum_of_caps": sum(item["maximum_bytes_billed"] for item in reports.values()),
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
    print(f"Total estimate: {plan['estimated_bytes']:,} bytes; sum of caps: {plan['sum_of_caps']:,} bytes")


def export(client, config_type, plan, remaining_bytes, directory):
    caps = budget(plan, remaining_bytes)
    directory.mkdir(parents=True, exist_ok=True)
    if any((directory / f"{name}.csv").exists() for name in REPORTS):
        raise ValueError("This output directory already contains exports. Choose an empty run directory.")
    journal = directory / "jobs.jsonl"
    with journal.open("x", encoding="utf-8") as log:
        for name, cap in caps.items():
            job = client.query(render(name), job_config=config_type(maximum_bytes_billed=cap), job_retry=None)
            record = {"report": name, "job_id": job.job_id, "project": PROJECT, "location": LOCATION,
                      "maximum_bytes_billed": cap}
            log.write(json.dumps(record | {"state": "submitted"}) + "\n")
            log.flush()
            rows = job.result(job_retry=None)
            target = directory / f"{name}.csv"
            temporary = target.with_suffix(".csv.tmp")
            with temporary.open("x", newline="", encoding="utf-8") as stream:
                writer = csv.writer(stream)
                writer.writerow(field.name for field in rows.schema)
                writer.writerows(row.values() for row in rows)
            temporary.replace(target)
            log.write(json.dumps(record | {"state": "exported", "rows": rows.total_rows,
                                          "bytes_processed": job.total_bytes_processed,
                                          "bytes_billed": job.total_bytes_billed}) + "\n")
            log.flush()
            print(f"{name}: {rows.total_rows:,} rows -> {target}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("usage", help="Read completed query job statistics for this project.")
    estimate = commands.add_parser("dry-run")
    estimate.add_argument("plan", type=Path)
    run = commands.add_parser("export")
    run.add_argument("plan", type=Path)
    run.add_argument("output", type=Path)
    run.add_argument("--remaining-bytes", type=int, required=True,
                     help="Remaining allowance verified in the billing-disabled Sandbox before submission.")
    args = parser.parse_args()
    if args.command == "export":
        plan = json.loads(args.plan.read_text(encoding="utf-8"))
        budget(plan, args.remaining_bytes)

    import google.auth
    from google.cloud import bigquery
    from google.oauth2.credentials import Credentials

    credentials, _ = google.auth.default(
        quota_project_id=PROJECT, scopes=["https://www.googleapis.com/auth/cloud-platform"],
    )
    if not isinstance(credentials, Credentials):
        raise SystemExit("Use local Application Default Credentials from your Google user account.")
    with bigquery.Client(project=PROJECT, location=LOCATION, credentials=credentials) as client:
        if args.command == "usage":
            print(json.dumps(project_usage(client, bigquery.QueryJob, datetime.now(timezone.utc)), indent=2))
        elif args.command == "dry-run":
            dry_run(client, bigquery.QueryJobConfig, args.plan)
        else:
            export(client, bigquery.QueryJobConfig, plan, args.remaining_bytes, args.output)


if __name__ == "__main__":
    main()
