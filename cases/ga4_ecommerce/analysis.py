"""Render GoogleSQL and check locally downloaded aggregate exports."""

import argparse
import csv
import hashlib
import json
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SQL = ROOT / "sql"
SOURCE = "bigquery-public-data.ga4_obfuscated_sample_ecommerce.events_*"
START, END = date(2020, 11, 1), date(2021, 1, 31)
REPORTS = (
    "inventory", "quality", "distribution", "activity", "funnel", "retention", "revenue",
    "products", "segments", "session_channels", "buyer_segments", "order_values",
)


def render(report):
    if report not in REPORTS:
        raise ValueError(f"Unknown report: {report}")
    query = (SQL / f"{report}.sql").read_text(encoding="utf-8")
    marker, _, body = query.partition("\n")
    if marker in {"-- events", "-- orders"}:
        facts = (SQL / "_events.sql").read_text(encoding="utf-8")
        orders = (SQL / "_orders.sql").read_text(encoding="utf-8") if marker == "-- orders" else ""
        return f"{facts}\n{orders}\n{body.strip()};\n"
    return query.strip() + ";\n"


def calendar(start=START, end=END):
    return tuple(start + timedelta(days=offset) for offset in range((end - start).days + 1))


def read_export(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def required(condition, reason):
    if not condition:
        raise ValueError(reason)


def reconcile(exports):
    """Compare separately aggregated exports before charting or interpretation."""
    inventory = {row["table_name"] for row in exports["inventory"]}
    required({f"events_{day:%Y%m%d}" for day in calendar()} <= inventory, "Missing source tables")
    quality, = exports["quality"]
    required(
        (quality["first_day"], quality["last_day"], int(quality["observed_days"]), int(quality["date_mismatches"]))
        == (START.isoformat(), END.isoformat(), len(calendar()), 0),
        "Unexpected property-date coverage; investigate before treating missing days as zeros",
    )
    activity = exports["activity"]
    required([row["day"] for row in activity] == [str(day) for day in calendar()], "Invalid activity calendar")
    required(sum(int(row["events"]) for row in activity) == int(quality["events"]), "Event reconciliation failed")
    required(sum(int(row["first_observed_users"]) for row in activity) == int(quality["users"]),
             "User reconciliation failed")
    distribution = {row["label"]: int(row["events"]) for row in exports["distribution"] if row["dimension"] == "event"}
    stages = ("view_item", "add_to_cart", "begin_checkout", "purchase")
    required(all(distribution.get(stage, 0) > 0 for stage in stages), "A funnel stage is absent from the source")
    overall = sorted((row for row in exports["funnel"] if row["dimension"] == "all"),
                     key=lambda row: int(row["stage_order"]))
    stage_counts = [int(row["sessions"]) for row in overall]
    required(tuple(row["stage"] for row in overall) == stages and stage_counts == sorted(stage_counts, reverse=True),
             "Invalid sequential funnel")
    for row in exports["retention"]:
        mature = row["mature"].lower() == "true"
        size = int(row["cohort_users"])
        if not mature:
            required(not row["retained"] and not row["retention"], "Immature cohort published a rate or count")
            continue
        retained = int(row["retained"])
        required(0 <= retained <= size and size > 0, "Invalid mature cohort counts")
        expected = Decimal(retained) / size
        required(abs(expected - Decimal(row["retention"])) <= Decimal("0.000000001"),
                 "Retention does not reconcile to cohort counts")
    window, = (row for row in exports["revenue"] if row["grain"] == "window")
    daily = [row for row in exports["revenue"] if row["grain"] == "day"]
    required([row["day"] for row in daily] == [str(day) for day in calendar()], "Invalid revenue calendar")
    for metric in ("orders", "priced_orders"):
        required(sum(int(row[metric]) for row in daily) == int(window[metric]), f"Daily {metric} do not reconcile")
    order_values = exports["order_values"]
    priced = sum(int(row["orders"]) for row in order_values)
    required(priced == int(window["priced_orders"]), "Priced order counts do not reconcile")
    if priced:
        revenue = sum(Decimal(row["amount_usd"]) * int(row["orders"]) for row in order_values)
        required(revenue == Decimal(window["revenue_usd"]), "Covered USD revenue does not reconcile")
        expected_aov = revenue / priced
        required(abs(expected_aov - Decimal(window["aov_usd"])) <= Decimal("0.000000001"),
                 "AOV does not reconcile to covered USD revenue")
    return {"quality": quality, "revenue": window, "funnel_sessions": stage_counts}


def load_run(directory):
    directory = Path(directory)
    paths = {name: directory / f"{name}.csv" for name in REPORTS}
    missing = [path.name for path in paths.values() if not path.is_file()]
    if missing:
        raise FileNotFoundError("Missing BigQuery aggregate exports: " + ", ".join(missing))
    return {name: read_export(path) for name, path in paths.items()}


def file_hash(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    command = parser.add_subparsers(dest="command", required=True)
    render_parser = command.add_parser("render")
    render_parser.add_argument("output", type=Path)
    verify = command.add_parser("verify")
    verify.add_argument("directory", type=Path)
    args = parser.parse_args()
    if args.command == "render":
        args.output.mkdir(parents=True, exist_ok=True)
        for name in REPORTS:
            (args.output / f"{name}.sql").write_text(render(name), encoding="utf-8")
    else:
        results = reconcile(load_run(args.directory))
        hashes = {
            name: {
                "sql_sha256": hashlib.sha256(render(name).encode()).hexdigest(),
                "export_sha256": file_hash(args.directory / f"{name}.csv"),
            }
            for name in REPORTS
        }
        print(json.dumps({
            "source": SOURCE, "location": "US", "window": [str(START), str(END)],
            "results": results, "hashes": hashes,
        }, indent=2))


if __name__ == "__main__":
    main()
