, observed_days AS (
    SELECT day::date
    FROM bounds b
    CROSS JOIN LATERAL generate_series(b.covered_start, least(b.observed, b.stop_day) - 1, interval '1 day') day
), daily AS (
    SELECT extract(isodow FROM d.day)::integer AS weekday, count(a.user_id) AS dau
    FROM observed_days d LEFT JOIN active_days a ON a.day = d.day
    GROUP BY d.day
)
SELECT w.weekday, count(d.dau)::integer AS observed_days, avg(d.dau) AS mean_dau
FROM generate_series(1, 7) w(weekday)
LEFT JOIN daily d USING (weekday)
GROUP BY w.weekday ORDER BY w.weekday
