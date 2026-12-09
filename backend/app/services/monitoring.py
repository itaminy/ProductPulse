from collections import Counter

from backend.app.exceptions.handlers import ApiError
from backend.app.schemas.responses import PageInfo


RUN_SELECT = """
SELECT r.id, r.status, r.started_at, r.finished_at, r.replay_of, s.input_format,
       r.timings AS timings_seconds, r.error IS NOT NULL AS has_error,
       coalesce(q.read_count, 0) AS read_count, coalesce(q.accepted, 0) AS accepted,
       coalesce(q.rejected, 0) AS rejected, coalesce(q.skipped, 0) AS skipped,
       coalesce(q.loaded, 0) AS loaded
FROM etl.runs r JOIN etl.sources s ON s.fingerprint = r.source_id
LEFT JOIN LATERAL (
    SELECT sum(read_count) AS read_count, sum(accepted) AS accepted, sum(rejected) AS rejected,
           sum(skipped) AS skipped, sum(loaded) AS loaded
    FROM etl.quality WHERE run_id = r.id
) q ON true
"""


def last_success(conn):
    return conn.execute("SELECT max(finished_at) AS at FROM etl.runs WHERE status = 'succeeded'").fetchone()["at"]


def pagination(filters, rows):
    return PageInfo(limit=filters.limit, offset=filters.offset, has_more=len(rows) > filters.limit)


def runs(conn, filters):
    rows = conn.execute(RUN_SELECT + """
        WHERE (%s::text IS NULL OR r.status = %s)
        ORDER BY r.id DESC LIMIT %s OFFSET %s
        """, (filters.status, filters.status, filters.limit + 1, filters.offset)).fetchall()
    return {"data": rows[:filters.limit], "filters": filters, "pagination": pagination(filters, rows),
            "last_successful_at": last_success(conn)}


def quality(conn, filters):
    if filters.run_id is None:
        run = conn.execute(RUN_SELECT + " WHERE r.status = 'succeeded' ORDER BY r.id DESC LIMIT 1").fetchone()
    else:
        run = conn.execute(RUN_SELECT + " WHERE r.id = %s", (filters.run_id,)).fetchone()
        if run is None:
            raise ApiError(404, "run_not_found", "ETL run was not found.")
    last = last_success(conn)
    if run is None:
        return {"data": None, "filters": filters, "pagination": pagination(filters, []),
                "last_successful_at": last}
    key = run["id"]
    tables = conn.execute("""SELECT table_name, read_count, accepted, rejected, skipped, loaded, codes
        FROM etl.quality WHERE run_id = %s ORDER BY table_name""", (key,)).fetchall()
    codes = Counter()
    for row in tables:
        codes.update(row["codes"])
    quarantine = conn.execute("""SELECT code, count(*) AS records
        FROM etl.quarantine WHERE run_id = %s GROUP BY code ORDER BY code""", (key,)).fetchall()
    affected = conn.execute("""SELECT grain, period_start, late_events
        FROM etl.affected_periods WHERE run_id = %s ORDER BY period_start, grain
        LIMIT %s OFFSET %s""", (key, filters.limit + 1, filters.offset)).fetchall()
    return {"data": {"run": run, "tables": tables, "errors_by_code": dict(codes), "quarantine": quarantine,
                     "affected_periods": affected[:filters.limit]},
            "filters": filters, "pagination": pagination(filters, affected), "last_successful_at": last}


def filter_options(conn):
    countries = conn.execute("""SELECT DISTINCT country FROM (
        SELECT DISTINCT ON (e.user_id) e.properties->>'country' AS country
        FROM events e JOIN users u ON u.id = e.user_id
        WHERE e.event_type = 'signup_completed' AND e.occurred_at >= u.registered_at
        ORDER BY e.user_id, e.occurred_at, e.external_id
    ) first_signup WHERE country ~ '^[A-Z]{2}$' ORDER BY country""").fetchall()
    channels = conn.execute("SELECT code, name FROM acquisition_channels ORDER BY code").fetchall()
    currencies = conn.execute("SELECT code FROM currencies ORDER BY code").fetchall()
    coverage = conn.execute("""SELECT min((s.manifest->'parameters'->>'start')::date) AS observed_from,
        max((s.manifest->'parameters'->>'end')::date) AS observed_through
        FROM etl.sources s JOIN etl.runs r ON r.source_id = s.fingerprint AND r.status = 'succeeded'""").fetchone()
    return {"countries": [row["country"] for row in countries], "acquisition_channels": channels,
            "currencies": [row["code"] for row in currencies], "grains": ["day", "week", "month"], **coverage}
