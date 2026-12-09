, comparable AS (
    SELECT cohort, period FROM retention_cells GROUP BY cohort, period HAVING bool_and(mature)
)
SELECT r.segment, r.period,
       count(c.cohort)::integer AS eligible_cohorts,
       coalesce(sum(r.cohort_size) FILTER (WHERE c.cohort IS NOT NULL), 0)::bigint AS cohort_size,
       (sum(r.returned_users) FILTER (WHERE c.cohort IS NOT NULL))::bigint AS returned_users,
       sum(r.returned_users) FILTER (WHERE c.cohort IS NOT NULL)
         / nullif(sum(r.cohort_size) FILTER (WHERE c.cohort IS NOT NULL), 0) AS retention
FROM retention_cells r LEFT JOIN comparable c USING (cohort, period)
GROUP BY r.segment, r.period ORDER BY r.segment, r.period
