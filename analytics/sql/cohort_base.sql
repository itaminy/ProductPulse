, parameters AS (
    SELECT %(matrix)s::text AS matrix, %(cohort_segment)s::text AS split
), members AS MATERIALIZED (
    SELECT u.id, u.reg_day,
           date_trunc(CASE WHEN p.matrix = 'classic' THEN b.grain ELSE p.matrix END, u.reg_day)::date AS cohort,
           CASE p.split
             WHEN 'channel' THEN coalesce(c.code, 'unattributed')
             WHEN 'country' THEN coalesce((
                 SELECT coalesce(nullif(e.properties->>'country', ''), 'unknown')
                 FROM events e WHERE e.user_id = u.id AND e.event_type = 'signup_completed'
                   AND e.occurred_at >= u.registered_at AND e.occurred_at < b.observed AND e.recorded_at <= b.as_of
                 ORDER BY e.occurred_at, e.external_id LIMIT 1
             ), 'unknown')
             WHEN 'onboarding' THEN CASE WHEN EXISTS (
                 SELECT 1 FROM events e WHERE e.user_id = u.id AND e.event_type = 'onboarding_completed'
                   AND e.occurred_at >= u.registered_at AND e.occurred_at < u.reg_day + 1
                   AND e.recorded_at <= b.as_of
             ) THEN 'onboarded_d0' ELSE 'not_onboarded_d0' END
             ELSE 'all' END AS segment
    FROM cohort_users u CROSS JOIN bounds b CROSS JOIN parameters p
    LEFT JOIN acquisition_channels c ON c.id = u.acquisition_channel_id
), sizes AS (
    SELECT cohort, segment, count(*) AS size, max(reg_day) AS last_registration
    FROM members GROUP BY cohort, segment
)
, cohort_sizes AS (
    SELECT s.*,
           s.cohort >= greatest(b.start_day, b.coverage_start) AND s.cohort + CASE
             (CASE WHEN p.matrix = 'classic' THEN b.grain ELSE p.matrix END)
             WHEN 'day' THEN interval '1 day' WHEN 'week' THEN interval '1 week' ELSE interval '1 month'
           END <= least(b.stop_day, b.observed) AS cohort_complete
    FROM sizes s CROSS JOIN bounds b CROSS JOIN parameters p
)
