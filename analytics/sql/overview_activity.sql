, snapshot AS (
    SELECT count(DISTINCT e.user_id) FILTER (WHERE e.occurred_at >= b.stop_day - 1) AS dau,
           count(DISTINCT e.user_id) FILTER (WHERE e.occurred_at >= b.stop_day - 7) AS wau,
           count(DISTINCT e.user_id) AS mau
    FROM bounds b JOIN events e ON e.occurred_at >= b.stop_day - 30
        AND e.occurred_at < least(b.stop_day, b.observed) AND e.recorded_at <= b.as_of
    JOIN population u ON u.id = e.user_id AND e.occurred_at >= u.registered_at
    JOIN event_types t ON t.code = e.event_type AND t.counts_as_activity
)
SELECT CASE WHEN b.stop_day <= b.observed AND b.stop_day - 1 >= coalesce(b.coverage_start, b.stop_day - 1)
            THEN s.dau END AS dau,
       CASE WHEN b.stop_day <= b.observed AND b.stop_day - 7 >= coalesce(b.coverage_start, b.stop_day - 7)
            THEN s.wau END AS wau,
       CASE WHEN b.stop_day <= b.observed AND b.stop_day - 30 >= coalesce(b.coverage_start, b.stop_day - 30)
            THEN s.mau END AS mau,
       CASE WHEN b.stop_day <= b.observed AND b.stop_day - 30 >= coalesce(b.coverage_start, b.stop_day - 30)
            THEN s.dau::numeric / nullif(s.mau, 0) END AS dau_mau,
       CASE WHEN b.complete_range THEN (SELECT count(*) FROM cohort_users) END AS new_users
FROM bounds b CROSS JOIN snapshot s
