, calendar AS (
    SELECT g::date AS day,
           g::date < b.observed AND (b.coverage_start IS NULL OR g::date >= b.coverage_start) AS complete,
           g::date < b.observed AND (b.coverage_start IS NULL OR g::date - 6 >= b.coverage_start) AS wau_complete,
           g::date < b.observed AND (b.coverage_start IS NULL OR g::date - 29 >= b.coverage_start) AS mau_complete
    FROM bounds b CROSS JOIN LATERAL generate_series(b.start_day, b.stop_day - 1, '1 day') g
), active_sequence AS (
    SELECT user_id, day, lag(day) OVER w AS previous_day, lead(day) OVER w AS next_day
    FROM active_days
    WINDOW w AS (PARTITION BY user_id ORDER BY day)
), daily AS (
    SELECT day, count(*) AS dau, count(*) FILTER (WHERE previous_day IS NOT NULL) AS returning_users
    FROM active_sequence GROUP BY day
), changes AS (
    -- Merge each per-user coverage island through its two endpoints.
    SELECT x.point, x.width, sum(x.delta) AS delta
    FROM active_sequence a CROSS JOIN LATERAL (VALUES
        (CASE WHEN a.previous_day IS NULL OR a.day - a.previous_day > 7 THEN a.day END, 7, 1),
        (CASE WHEN a.next_day IS NULL OR a.next_day - a.day > 7 THEN a.day + 7 END, 7, -1),
        (CASE WHEN a.previous_day IS NULL OR a.day - a.previous_day > 30 THEN a.day END, 30, 1),
        (CASE WHEN a.next_day IS NULL OR a.next_day - a.day > 30 THEN a.day + 30 END, 30, -1)
    ) x(point, width, delta)
    WHERE x.point IS NOT NULL
    GROUP BY x.point, x.width
), rolling_calendar AS (
    SELECT g::date AS day,
           sum(coalesce(w.delta, 0)) OVER (ORDER BY g)::bigint AS wau,
           sum(coalesce(m.delta, 0)) OVER (ORDER BY g)::bigint AS mau
    FROM bounds b
    CROSS JOIN LATERAL generate_series(least(b.start_day, coalesce((SELECT min(day) FROM active_days), b.start_day)),
                                       b.stop_day - 1, '1 day') g
    LEFT JOIN changes w ON w.point = g::date AND w.width = 7
    LEFT JOIN changes m ON m.point = g::date AND m.width = 30
), registrations AS (
    SELECT reg_day, count(*) AS users FROM cohort_users GROUP BY reg_day
), daily_sessions AS (
    SELECT s.started_at::date AS day, count(*) AS sessions, count(DISTINCT s.user_id) AS users,
           avg(extract(epoch FROM s.ended_at - s.started_at))
               FILTER (WHERE s.ended_at < b.observed) AS mean_seconds,
           (percentile_cont(0.5) WITHIN GROUP (ORDER BY extract(epoch FROM s.ended_at - s.started_at))
               FILTER (WHERE s.ended_at < b.observed))::numeric AS median_seconds
    FROM sessions s JOIN population u ON u.id = s.user_id CROSS JOIN bounds b
    WHERE s.started_at >= greatest(u.registered_at, b.start_day)
      AND s.started_at < least(b.stop_day, b.observed) AND s.recorded_at <= b.as_of
    GROUP BY s.started_at::date
), daily_events AS (
    SELECT e.occurred_at::date AS day, count(*) AS events, count(DISTINCT e.user_id) AS users
    FROM events e JOIN population u ON u.id = e.user_id CROSS JOIN bounds b
    WHERE e.occurred_at >= greatest(u.registered_at, b.start_day)
      AND e.occurred_at < least(b.stop_day, b.observed) AND e.recorded_at <= b.as_of
    GROUP BY e.occurred_at::date
)
SELECT c.day, c.complete, c.wau_complete, c.mau_complete,
       CASE WHEN c.complete THEN coalesce(d.dau, 0) END AS dau,
       CASE WHEN c.wau_complete THEN r.wau END AS wau,
       CASE WHEN c.mau_complete THEN r.mau END AS mau,
       CASE WHEN c.mau_complete THEN coalesce(d.dau, 0)::numeric / nullif(r.mau, 0) END AS dau_mau,
       CASE WHEN c.mau_complete THEN r.wau::numeric / nullif(r.mau, 0) END AS wau_mau,
       CASE WHEN c.complete THEN coalesce(n.users, 0) END AS new_users,
       CASE WHEN c.complete THEN coalesce(d.returning_users, 0) END AS returning_users,
       CASE WHEN c.complete THEN coalesce(s.sessions, 0) END AS sessions,
       CASE WHEN c.complete THEN s.mean_seconds END AS mean_session_seconds,
       CASE WHEN c.complete THEN s.median_seconds END AS median_session_seconds,
       CASE WHEN c.complete THEN s.sessions::numeric / nullif(s.users, 0) END AS sessions_per_user,
       CASE WHEN c.complete THEN e.events::numeric / nullif(e.users, 0) END AS events_per_user
FROM calendar c
JOIN rolling_calendar r USING (day)
LEFT JOIN daily d USING (day)
LEFT JOIN registrations n ON n.reg_day = c.day
LEFT JOIN daily_sessions s USING (day)
LEFT JOIN daily_events e USING (day)
ORDER BY c.day
