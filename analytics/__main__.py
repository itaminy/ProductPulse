import argparse
import os
import sys
from datetime import date, datetime, time, timezone
from pathlib import Path

from analytics.core import Analytics, Scope
from analytics.funnels import FUNNELS
from analytics.reports import REPORTS, export, report_parameters


def snapshot_time(value):
    if len(value) == 10:
        return datetime.combine(date.fromisoformat(value), time.min, timezone.utc)
    return datetime.fromisoformat(value)


def main():
    parser = argparse.ArgumentParser(description="Calculate ProductPulse analytics from PostgreSQL.")
    parser.add_argument("--metric", choices=REPORTS, required=True)
    parser.add_argument("--start", type=date.fromisoformat, required=True)
    parser.add_argument("--end", type=date.fromisoformat, required=True)
    parser.add_argument("--as-of", type=snapshot_time)
    parser.add_argument("--observed-through", type=date.fromisoformat)
    parser.add_argument("--observed-from", type=date.fromisoformat)
    parser.add_argument("--channel")
    parser.add_argument("--country")
    parser.add_argument("--currency", default="USD")
    parser.add_argument("--grain", choices=("day", "week", "month"), default="month")
    parser.add_argument("--horizon", type=int, default=90)
    parser.add_argument("--funnel", choices=FUNNELS, default="onboarding")
    parser.add_argument("--funnel-mode", choices=("strict", "independent"), default="strict")
    parser.add_argument("--window-hours", type=int, default=168)
    parser.add_argument("--matrix", choices=("classic", "week", "month"), default="classic")
    parser.add_argument("--split", choices=("none", "channel", "country", "onboarding"), default="none")
    parser.add_argument("--run-id", type=int)
    parser.add_argument("--format", choices=("json", "csv"), default="json")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--explain", action="store_true", help="Return the PostgreSQL execution plan as JSON.")
    args = parser.parse_args()
    url = os.environ.get("DATABASE_URL")
    if not url:
        parser.error("Set DATABASE_URL.")
    if args.explain and args.format != "json":
        parser.error("EXPLAIN requires JSON.")
    try:
        scope = Scope(args.start, args.end, args.as_of, args.observed_through, args.channel,
                      args.country, args.currency, args.grain, args.horizon, args.observed_from)
        parameters = report_parameters(
            args.metric, funnel=args.funnel, mode=args.funnel_mode, window_hours=args.window_hours,
            matrix=args.matrix, split=args.split, run_id=args.run_id,
        )
        database = Analytics(url)
    except ValueError as error:
        parser.error(str(error))
    report = REPORTS[args.metric]
    with database.snapshot() as connection:
        result = (report.explain(connection, scope, **parameters) if args.explain
                  else report.run(connection, scope, **parameters))
    if args.output:
        with args.output.open("w", encoding="utf-8", newline="") as stream:
            export(result, stream, args.format)
    else:
        export(result, sys.stdout, args.format)


if __name__ == "__main__":
    main()
