-- events
, active AS (
  SELECT DISTINCT uid, day FROM facts WHERE uid IS NOT NULL
),
users AS (
  SELECT uid, MIN(day) AS first_day FROM active GROUP BY uid
),
cohorts AS (
  SELECT grain, cohort, horizon, COUNT(*) AS cohort_users, COUNTIF(a.uid IS NOT NULL) AS returned,
    CASE grain WHEN 'day' THEN cohort ELSE DATE_ADD(cohort, INTERVAL 6 DAY) END AS enrollment_end
  FROM users u
  CROSS JOIN UNNEST([STRUCT('day' AS grain, first_day AS cohort),
    ('week', DATE_TRUNC(first_day, WEEK(MONDAY)))])
  CROSS JOIN UNNEST([1, 7, 14, 30]) AS horizon
  LEFT JOIN active a ON a.uid = u.uid AND a.day = DATE_ADD(u.first_day, INTERVAL horizon DAY)
  GROUP BY grain, cohort, horizon
)
SELECT grain, cohort, horizon, cohort_users,
  cohort < DATE '2020-11-01' OR enrollment_end > DATE '2021-01-31' AS partial_enrollment,
  DATE_ADD(enrollment_end, INTERVAL horizon DAY) <= DATE '2021-01-31' AS mature,
  IF(DATE_ADD(enrollment_end, INTERVAL horizon DAY) <= DATE '2021-01-31', returned, NULL) AS retained,
  IF(DATE_ADD(enrollment_end, INTERVAL horizon DAY) <= DATE '2021-01-31',
     SAFE_DIVIDE(returned, cohort_users), NULL) AS retention
FROM cohorts
ORDER BY grain, cohort, horizon
