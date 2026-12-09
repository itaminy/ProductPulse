-- events
, by_user_day AS (
  SELECT day, uid, MIN(day) OVER (PARTITION BY uid) AS first_day
  FROM facts
  WHERE uid IS NOT NULL
  GROUP BY day, uid
),
rolling AS (
  SELECT report_day AS day, COUNT(DISTINCT IF(day = report_day, uid, NULL)) AS dau,
    COUNT(DISTINCT IF(day >= DATE_SUB(report_day, INTERVAL 6 DAY), uid, NULL)) AS wau,
    COUNT(DISTINCT uid) AS mau,
    COUNTIF(day = report_day AND first_day = day) AS first_observed_users
  FROM by_user_day
  CROSS JOIN UNNEST(GENERATE_DATE_ARRAY(day, LEAST(DATE '2021-01-31', DATE_ADD(day, INTERVAL 29 DAY)))) AS report_day
  GROUP BY report_day
),
traffic AS (
  SELECT day, COUNT(*) AS events, COUNTIF(uid IS NOT NULL) AS identified_events,
    COUNTIF(uid IS NOT NULL AND sid IS NOT NULL) AS session_events,
    COUNT(DISTINCT IF(uid IS NOT NULL AND sid IS NOT NULL, TO_JSON_STRING(STRUCT(uid, sid)), NULL)) AS sessions
  FROM facts
  GROUP BY day
)
SELECT day, COALESCE(dau, 0) AS dau,
  IF(day >= DATE '2020-11-07', COALESCE(wau, 0), NULL) AS wau,
  IF(day >= DATE '2020-11-30', COALESCE(mau, 0), NULL) AS mau,
  IF(day >= DATE '2020-11-30', SAFE_DIVIDE(COALESCE(dau, 0), mau), NULL) AS stickiness,
  COALESCE(first_observed_users, 0) AS first_observed_users,
  COALESCE(dau - first_observed_users, 0) AS returning_users,
  COALESCE(events, 0) AS events, COALESCE(sessions, 0) AS sessions,
  SAFE_DIVIDE(identified_events, dau) AS events_per_user,
  SAFE_DIVIDE(session_events, sessions) AS events_per_session
FROM UNNEST(GENERATE_DATE_ARRAY(DATE '2020-11-01', DATE '2021-01-31')) AS day
LEFT JOIN rolling USING (day)
LEFT JOIN traffic USING (day)
ORDER BY day
