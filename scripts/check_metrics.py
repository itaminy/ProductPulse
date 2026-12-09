"""Record the same reference metrics on both dataset scales."""

import argparse
import json
import os
from dataclasses import replace
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

from analytics import Analytics, Scope
from analytics.acquisition import CHANNELS
from analytics.activity import ACTIVITY
from analytics.experiments import analyze
from analytics.finance import CASH
from analytics.overview import POPULATION_SNAPSHOT
from analytics.reports import encode


def controls(conn):
    scope = Scope(date(2024, 1, 1), date(2025, 12, 31), datetime(2026, 1, 1, tzinfo=timezone.utc))
    activity = ACTIVITY.run(conn, replace(scope, start=scope.end))[0]
    cash = CASH.run(conn, scope)[0]
    snapshot = POPULATION_SNAPSHOT.run(conn, scope)[0]
    channels = {row["channel"]: row["ltv_cac"] for row in CHANNELS.run(conn, replace(scope, end=date(2025, 9, 30)), pooled=False)}
    experiments = analyze(conn, as_of=scope.as_of.date())
    return {
        **{key: activity[key] for key in ("dau", "wau", "mau")},
        **{key: snapshot[key] for key in ("users", "mrr", "arr", "paying")},
        **{key: cash[key] for key in ("gross_cash", "refunds", "net_cash")},
        "referral_ltv_cac": channels["referral"], "organic_search_ltv_cac": channels["organic_search"],
        "completed_experiments": sum(row["status"] == "completed" for row in experiments),
        "mature_assignments": sum(arm["mature"] for row in experiments for arm in row["variants"]),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--verify-medium", action="store_true")
    args = parser.parse_args()
    with Analytics(os.environ["DATABASE_URL"]).snapshot() as conn:
        actual = controls(conn)
    args.output.write_text(json.dumps(actual, default=encode, indent=2), encoding="utf-8")
    if args.verify_medium:
        expected = {"dau": 174, "wau": 721, "mau": 1388, "mrr": 16317, "arr": 195804, "paying": 882,
                    "gross_cash": Decimal("231569.00"), "refunds": Decimal("5335.05"), "net_cash": Decimal("226233.95"),
                    "completed_experiments": 11, "mature_assignments": 31708}
        mismatches = [key for key, value in expected.items() if actual[key] != value]
        for key, ratio in (("referral_ltv_cac", "4.74"), ("organic_search_ltv_cac", "4.73")):
            if round(actual[key], 2) != Decimal(ratio):
                mismatches.append(key)
        if mismatches:
            raise SystemExit("Reference metrics differ: " + ", ".join(mismatches))


if __name__ == "__main__":
    main()
