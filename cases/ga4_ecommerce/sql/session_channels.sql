-- orders
, sessions AS (
  SELECT uid, sid, session_source, session_medium, session_campaign
  FROM facts
  WHERE uid IS NOT NULL AND sid IS NOT NULL
  QUALIFY ROW_NUMBER() OVER (PARTITION BY uid, sid ORDER BY
    (session_source IS NULL AND session_medium IS NULL AND session_campaign IS NULL),
    ts IS NULL, ts, session_source, session_medium, session_campaign) = 1
),
session_orders AS (
  SELECT uid, sid, COUNT(*) AS orders, COUNT(amount_usd) AS priced_orders,
    SUM(amount_usd) AS revenue_usd
  FROM orders
  WHERE sid IS NOT NULL
  GROUP BY uid, sid
)
SELECT session_source, session_medium, session_campaign,
  COUNT(DISTINCT uid) AS users, COUNT(*) AS sessions, COUNTIF(orders > 0) AS buying_sessions,
  SUM(COALESCE(orders, 0)) AS orders, SUM(COALESCE(priced_orders, 0)) AS priced_orders,
  IF(COUNTIF(orders > 0) = 0, 0, SUM(revenue_usd)) AS revenue_usd,
  SAFE_DIVIDE(SUM(revenue_usd), SUM(priced_orders)) AS aov_usd,
  SAFE_DIVIDE(COUNTIF(orders > 0), COUNT(*)) AS session_conversion
FROM sessions LEFT JOIN session_orders USING (uid, sid)
GROUP BY session_source, session_medium, session_campaign
ORDER BY sessions DESC, session_source, session_medium, session_campaign
