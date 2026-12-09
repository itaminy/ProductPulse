, horizons AS (
    SELECT days AS period FROM parameters CROSS JOIN unnest(%(retention_days)s::integer[]) h(days)
    WHERE matrix = 'classic'
    UNION ALL
    SELECT g FROM parameters CROSS JOIN LATERAL generate_series(0, CASE WHEN matrix = 'week' THEN 12 ELSE 6 END) g
    WHERE matrix <> 'classic'
), observed_activity AS (
    SELECT DISTINCT u.cohort, u.segment, u.id,
           CASE p.matrix
               WHEN 'classic' THEN d.day - u.reg_day
               WHEN 'week' THEN (d.day - u.cohort) / 7
               ELSE (extract(year FROM d.day)::int - extract(year FROM u.cohort)::int) * 12
                    + extract(month FROM d.day)::int - extract(month FROM u.cohort)::int
           END AS period
    FROM members u JOIN active_days d ON d.user_id = u.id CROSS JOIN parameters p
), returned AS (
    SELECT cohort, segment, period, count(*) AS users FROM observed_activity GROUP BY cohort, segment, period
), cells AS (
    SELECT s.*, h.period, CASE WHEN p.matrix = 'classic' THEN 'day' ELSE p.matrix END AS period_unit,
           CASE p.matrix
             WHEN 'classic' THEN s.last_registration + h.period + 1 <= b.observed
             WHEN 'week' THEN s.cohort + (h.period + 1) * 7 <= b.observed
             ELSE s.cohort + make_interval(months => h.period + 1) <= b.observed
           END AS mature
    FROM cohort_sizes s CROSS JOIN horizons h CROSS JOIN bounds b CROSS JOIN parameters p
)
SELECT c.cohort, c.segment, c.period, c.period_unit, c.size AS cohort_size, c.cohort_complete,
       c.mature AND c.cohort_complete AS mature,
       CASE WHEN c.mature AND c.cohort_complete THEN coalesce(r.users, 0) END AS returned_users,
       CASE WHEN c.mature AND c.cohort_complete THEN coalesce(r.users, 0)::numeric / c.size END AS retention
FROM cells c LEFT JOIN returned r USING (cohort, segment, period)
WHERE %(selected_period)s::integer IS NULL OR c.period = %(selected_period)s::integer
ORDER BY c.cohort, c.segment, c.period
