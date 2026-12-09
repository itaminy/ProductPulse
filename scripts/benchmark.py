"""Project-local generation, ETL, SQL and HTTP benchmarks. Never load-test a remote host."""

import argparse
import hashlib
import json
import os
import platform
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from pathlib import Path
from statistics import median
from time import perf_counter
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import ProxyHandler, build_opener

from scripts.resource_probe import peak_rss_bytes


ROOT = "/api/v1/"
PERIOD = {"start_date": "2024-01-01", "end_date": "2025-12-31", "as_of_date": "2026-01-01"}
SNAPSHOT = {key: value for key, value in PERIOD.items() if key != "start_date"}
COHORT = PERIOD | {"end_date": "2025-09-30"}
HTTP = {name: PERIOD for name in ("overview", "activity", "activity/weekdays", "funnels", "cohorts", "retention",
    "retention/summary", "churn", "churn/trend", "revenue", "mrr", "cash-trend", "subscription-activity", "plan-mix")}
HTTP.update({name: SNAPSHOT for name in ("segments", "segments/summary", "rfm", "rfm-summary")})
HTTP.update({name: COHORT for name in ("acquisition", "cohort-ltv")})
HTTP.update({"experiments": {}, "experiments/onboarding_redesign": {}, "experiments/onboarding_redesign/quality": {},
    "experiments/onboarding_redesign/trend": {}, "experiments/sample-size": {"baseline": .1, "mde": .02},
    "experiments/onboarding_redesign/export": {"format": "json"},
    "export": PERIOD | {"report": "activity", "format": "json"}, "data-quality": {}, "etl/runs": {}, "filters": {}})


def db_url():
    return os.environ["DATABASE_URL"]


def datasets(args):
    if args.kind == "generate":
        from synthetic.__main__ import generate
        from synthetic.config import Config, END, SEED, START
        return generate(Config(size=args.dataset, start=START, end=END, seed=SEED), args.path,
                        formats=("parquet",), mode="clean")
    from pipelines.__main__ import run_etl
    return run_etl(args.path, "parquet", db_url(), batch_size=args.batch_size)


def sql(args):
    from analytics import Analytics, Scope
    from analytics.dashboards import CHURN_TREND, RETENTION_SUMMARY, WEEKDAY_ACTIVITY
    from analytics.reports import REPORTS, encode, report_parameters
    from analytics.experiments import analyze
    from backend.app.schemas.filters import OverviewFilters
    from backend.app.services.overview import overview
    root = Scope(date(2024, 1, 1), date(2025, 12, 31), datetime(2026, 1, 1, tzinfo=timezone.utc))
    queries = {name: REPORTS[name] for name in ("activity", "funnel", "cohorts", "retention", "churn", "segments",
        "segment-summary", "cash", "mrr", "channels", "cohort-ltv", "rfm", "cash-trend", "rfm-summary")}
    queries.update({"weekday": WEEKDAY_ACTIVITY, "churn-trend": CHURN_TREND, "retention-summary": RETENTION_SUMMARY})
    result = {}
    with Analytics(db_url()).snapshot() as conn:
        database = conn.execute("SELECT version() AS version, pg_database_size(current_database()) AS bytes").fetchone()
        conn.execute("SELECT set_config('statement_timeout', %s, true)", (str(args.timeout * 1000),))
        if args.work_mem_mb:
            conn.execute("SELECT set_config('work_mem', %s, true)", (f"{args.work_mem_mb}MB",))
        database.update(conn.execute("""SELECT current_setting('work_mem') AS work_mem,
            current_setting('max_parallel_workers_per_gather') AS parallel_workers,
            temp_files, temp_bytes FROM pg_stat_database WHERE datname=current_database()""").fetchone())
        result["database"] = database
        for name, query in queries.items():
            scope = Scope(root.start, date(2025, 9, 30), root.as_of) if name in ("channels", "cohort-ltv") else root
            params = report_parameters("retention" if name == "retention-summary" else name)
            if name == "churn-trend":
                params["trend_grain"] = "month"
            if args.only and name not in args.only:
                continue
            try:
                with conn.transaction():
                    plan = query.explain(conn, scope, **params)
                    result[name] = {"execution_ms": plan["Execution Time"], "plan": plan}
                    if args.verify:
                        rows = query.run(conn, scope, **params)
                        raw = json.dumps(rows, sort_keys=True, default=encode).encode()
                        result[name].update(rows=len(rows), sha256=hashlib.sha256(raw).hexdigest())
            except Exception as error:
                result[name] = {"error": type(error).__name__}
        if not args.only or {"overview", "experiments"}.intersection(args.only):
            class RecordedQueries:
                def __init__(self):
                    self.statements = []

                def execute(self, statement, *params):
                    self.statements.append((statement, params))
                    return conn.execute(statement, *params)

            for name, callback in (("overview", lambda reader: overview(reader, OverviewFilters(**PERIOD))),
                                   ("experiments", analyze)):
                if args.only and name not in args.only:
                    continue
                reader = RecordedQueries()
                try:
                    with conn.transaction():
                        begin = perf_counter()
                        value = callback(reader)
                        result[name] = {"execution_ms": (perf_counter() - begin) * 1000,
                                        "rows": len(value) if name == "experiments" else 1, "component_plans": []}
                except Exception as error:
                    result[name] = {"error": type(error).__name__}
                    continue
                for statement, params in reader.statements:
                    try:
                        with conn.transaction():
                            plan = conn.execute("EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + statement, *params).fetchone()["QUERY PLAN"][0]
                            result[name]["component_plans"].append(plan)
                    except Exception as error:
                        result[name]["component_plans"].append({"error": type(error).__name__})
    return result


def percentile(values, q):
    return values[min(len(values) - 1, int((len(values) - 1) * q + .5))]


def http(args):
    base = urlsplit(args.base)
    if base.scheme != "http" or base.hostname not in ("127.0.0.1", "::1") or base.username or base.path not in ("", "/"):
        raise ValueError("Use an HTTP loopback address with an explicit port.")
    if base.port is None:
        raise ValueError("An explicit local port is required.")
    from urllib.request import HTTPRedirectHandler

    class NoRedirect(HTTPRedirectHandler):
        def redirect_request(self, *_args, **_kwargs):
            return None

    def request(name):
        begin = perf_counter()
        try:
            opener = build_opener(ProxyHandler({}), NoRedirect())
            with opener.open(args.base.rstrip("/") + ROOT + name + "?" + urlencode(HTTP[name]), timeout=args.timeout) as res:
                return {"route": name, "status": res.status, "bytes": len(res.read()), "ms": (perf_counter() - begin)*1000}
        except (HTTPError, URLError, TimeoutError, OSError) as error:
            return {"route": name, "status": getattr(error, "code", 0), "bytes": 0, "ms": (perf_counter()-begin)*1000}

    names = args.only or list(HTTP)
    if not args.load:
        return {name: [request(name) for _ in range(args.repetitions)] for name in names}
    result = {}
    # Each client issues its own serial sequence, with no external network calls.
    for clients in args.clients:
        start = perf_counter()
        def client(index):
            return [request(names[(index + i) % len(names)]) for i in range(args.repetitions)]
        with ThreadPoolExecutor(max_workers=clients) as pool:
            requests = [row for rows in pool.map(client, range(clients)) for row in rows]
        elapsed = perf_counter()-start
        times = sorted(row["ms"] for row in requests)
        result[clients] = {"seconds": elapsed, "requests": len(times), "rps": len(times)/elapsed,
                           "p50_ms": median(times), "p95_ms": percentile(times, .95), "p99_ms": percentile(times, .99),
                           "errors": sum(row["status"] != 200 for row in requests), "samples": requests}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=("generate", "etl", "sql", "http"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--path", type=Path)
    parser.add_argument("--dataset", choices=("small", "medium", "full"), default="medium")
    parser.add_argument("--batch-size", type=int, default=8192)
    parser.add_argument("--base", default="http://127.0.0.1:58000")
    parser.add_argument("--load", action="store_true")
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--repetitions", type=int, default=2)
    parser.add_argument("--timeout", type=int, default=45)
    parser.add_argument("--only", nargs="+")
    parser.add_argument("--clients", nargs="+", type=int, default=(1, 5, 10, 20))
    parser.add_argument("--work-mem-mb", type=int)
    args = parser.parse_args()
    if args.repetitions < 1 or args.timeout < 1 or (args.kind in ("generate", "etl") and args.path is None):
        parser.error("Positive timeout and repetitions required. Generation and ETL require --path.")
    if any(not 1 <= count <= 20 for count in args.clients) or (
        args.work_mem_mb is not None and not 1 <= args.work_mem_mb <= 128
    ):
        parser.error("Use 1–20 clients and 1–128 MiB work_mem for local benchmarks.")
    begin = perf_counter()
    result = ({"sql": sql, "http": http}.get(args.kind, datasets))(args)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps({"kind": args.kind, "platform": platform.system(), "python": platform.python_version(),
        "logical_cpus": os.cpu_count(), "dataset": args.dataset, "elapsed_seconds": perf_counter()-begin,
        "peak_rss_bytes": peak_rss_bytes(), "results": result}, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
