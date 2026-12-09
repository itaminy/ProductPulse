, affected AS (
    SELECT a.period_start AS day, sum(a.late_events)::bigint AS events
    FROM etl.affected_periods a JOIN etl.runs r ON r.id = a.run_id CROSS JOIN bounds b
    WHERE a.grain = 'day' AND r.status = 'succeeded'
      AND a.period_start >= b.start_day AND a.period_start < b.stop_day
      AND (%(run_id)s::bigint IS NULL OR a.run_id = %(run_id)s::bigint)
    GROUP BY a.period_start
), cohort_impact AS (
    -- ETL stores day-level lineage. Include all qualifying users on the day conservatively.
    SELECT d.day, array_agg(DISTINCT u.reg_day ORDER BY u.reg_day) AS cohort_days,
           array_agg(DISTINCT date_trunc('week', u.reg_day)::date
                     ORDER BY date_trunc('week', u.reg_day)::date) AS cohort_weeks,
           array_agg(DISTINCT date_trunc('month', u.reg_day)::date
                     ORDER BY date_trunc('month', u.reg_day)::date) AS cohort_months
    FROM affected d JOIN events e ON e.occurred_at >= d.day AND e.occurred_at < d.day + 1
    JOIN population u ON u.id = e.user_id CROSS JOIN bounds b
    WHERE e.recorded_at <= b.as_of AND e.occurred_at < b.observed AND e.occurred_at >= u.registered_at
    GROUP BY d.day
)
SELECT a.day AS event_day, a.events AS logged_late_events,
       a.day + 6 AS wau_through, a.day + 29 AS mau_through,
       a.day - ceil(%(window_hours)s::numeric / 24)::integer AS funnel_entrance_from,
       a.day AS funnel_entrance_through,
       coalesce(c.cohort_days, ARRAY[]::date[]) AS cohort_days,
       coalesce(c.cohort_weeks, ARRAY[]::date[]) AS cohort_weeks,
       coalesce(c.cohort_months, ARRAY[]::date[]) AS cohort_months
FROM affected a LEFT JOIN cohort_impact c USING (day)
ORDER BY a.day
