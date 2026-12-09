-- orders
, firsts AS (
  SELECT uid, day AS first_day, device, country, source, medium, campaign
  FROM facts WHERE uid IS NOT NULL
  QUALIFY ROW_NUMBER() OVER (PARTITION BY uid ORDER BY day, ts IS NULL, ts,
    device IS NULL, device, country IS NULL, country, source IS NULL, source,
    medium IS NULL, medium, campaign IS NULL, campaign) = 1
),
engagement AS (
  SELECT f.uid, COUNT(DISTINCT f.day) AS active_days,
    COUNT(DISTINCT f.sid) AS sessions,
    LOGICAL_OR(f.day = DATE_ADD(u.first_day, INTERVAL 7 DAY)) AS returned_d7
  FROM facts f JOIN firsts u USING (uid)
  GROUP BY f.uid
),
commerce AS (
  SELECT uid, COUNT(*) AS orders, COUNT(amount_usd) AS priced_orders, SUM(amount_usd) AS revenue_usd
  FROM orders GROUP BY uid
)
SELECT d.dimension, d.label, COUNT(*) AS users, SUM(e.sessions) AS sessions,
  COUNTIF(c.orders > 0) AS buyers, SUM(COALESCE(c.orders, 0)) AS orders,
  SUM(COALESCE(c.priced_orders, 0)) AS priced_orders,
  IF(COUNTIF(c.orders > 0) = 0, 0, SUM(c.revenue_usd)) AS revenue_usd,
  SAFE_DIVIDE(SUM(c.revenue_usd), SUM(c.priced_orders)) AS aov_usd,
  SAFE_DIVIDE(COUNTIF(c.orders > 0), COUNT(*)) AS purchase_conversion,
  COUNTIF(u.first_day <= DATE '2021-01-24') AS mature_d7_users,
  COUNTIF(u.first_day <= DATE '2021-01-24' AND e.returned_d7) AS retained_d7_users,
  SAFE_DIVIDE(COUNTIF(u.first_day <= DATE '2021-01-24' AND e.returned_d7),
    COUNTIF(u.first_day <= DATE '2021-01-24')) AS retention_d7
FROM firsts u JOIN engagement e USING (uid) LEFT JOIN commerce c USING (uid)
CROSS JOIN UNNEST(ARRAY<STRUCT<dimension STRING, label STRING>>[
  ('first_user_channel', TO_JSON_STRING(STRUCT(u.source, u.medium))),
  ('first_user_campaign', u.campaign), ('first_device', u.device), ('first_country', u.country),
  ('active_days', CASE WHEN e.active_days = 1 THEN '1' WHEN e.active_days <= 4 THEN '2–4' ELSE '5+' END),
  ('purchases', CASE COALESCE(c.orders, 0) WHEN 0 THEN 'None' WHEN 1 THEN 'One' ELSE 'Repeat' END)
]) AS d
GROUP BY d.dimension, d.label
ORDER BY dimension, users DESC, label
