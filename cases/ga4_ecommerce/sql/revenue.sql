-- orders
, buyers AS (
  SELECT uid, COUNT(*) AS order_count, COUNT(amount_usd) AS priced_order_count FROM orders GROUP BY uid
),
periods AS (
  SELECT day, 'day' AS grain FROM UNNEST(GENERATE_DATE_ARRAY(DATE '2020-11-01', DATE '2021-01-31')) AS day
  UNION ALL SELECT NULL, 'window'
),
audience AS (
  SELECT day, IF(GROUPING(day) = 1, 'window', 'day') AS grain, COUNT(DISTINCT uid) AS users
  FROM facts
  GROUP BY GROUPING SETS ((day), ())
),
totals AS (
  SELECT day, IF(GROUPING(day) = 1, 'window', 'day') AS grain,
    COUNT(*) AS orders, COUNT(DISTINCT uid) AS buyers,
    COUNT(amount_usd) AS priced_orders, SUM(amount_usd) AS revenue_usd
  FROM orders
  GROUP BY GROUPING SETS ((day), ())
)
SELECT p.grain, p.day, COALESCE(a.users, 0) AS users, COALESCE(t.orders, 0) AS orders,
  COALESCE(t.buyers, 0) AS buyers, COALESCE(t.priced_orders, 0) AS priced_orders,
  IF(COALESCE(t.orders, 0) = 0, 0, t.revenue_usd) AS revenue_usd,
  SAFE_DIVIDE(t.revenue_usd, t.priced_orders) AS aov_usd,
  SAFE_DIVIDE(IF(COALESCE(t.orders, 0) = 0, 0, t.revenue_usd), a.users) AS revenue_per_user_usd,
  SAFE_DIVIDE(t.revenue_usd, t.buyers) AS revenue_per_buyer_usd,
  SAFE_DIVIDE(COALESCE(t.buyers, 0), a.users) AS purchase_conversion,
  IF(p.grain = 'window', (SELECT COUNTIF(order_count = priced_order_count) FROM buyers), NULL)
    AS complete_usd_buyers,
  IF(p.grain = 'window', (SELECT COUNTIF(order_count >= 2) FROM buyers), NULL) AS repeat_buyers,
  IF(p.grain = 'window',
     SAFE_DIVIDE((SELECT COUNTIF(order_count >= 2) FROM buyers), t.buyers), NULL) AS repeat_buyer_rate
FROM periods p
LEFT JOIN audience a ON p.grain = a.grain AND p.day IS NOT DISTINCT FROM a.day
LEFT JOIN totals t ON p.grain = t.grain AND p.day IS NOT DISTINCT FROM t.day
ORDER BY p.grain, p.day
