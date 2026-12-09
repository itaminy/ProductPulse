, periods AS (
    SELECT greatest(bucket::date, b.start_day) AS start_day,
           least((bucket + ('1 ' || %(trend_grain)s::text)::interval)::date, b.stop_day) AS stop_day,
           b.coverage_start, b.observed, b.currency
    FROM bounds b
    CROSS JOIN LATERAL generate_series(date_trunc(%(trend_grain)s, b.start_day::timestamp),
                                      (b.stop_day - 1)::timestamp, ('1 ' || %(trend_grain)s::text)::interval) bucket
)
SELECT p.start_day AS start_date, p.stop_day - 1 AS end_date, result.*
FROM periods p CROSS JOIN LATERAL (
    WITH bounds AS (
        SELECT p.*, p.start_day >= coalesce(p.coverage_start, p.start_day) AND p.stop_day <= p.observed
                    AS complete_range
    )
