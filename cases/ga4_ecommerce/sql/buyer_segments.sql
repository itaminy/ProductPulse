-- orders
, customers AS (
  SELECT uid, DATE_DIFF(DATE '2021-01-31', MAX(day), DAY) AS recency_days,
    COUNT(*) AS frequency, SUM(amount_usd) AS monetary_usd
  FROM orders GROUP BY uid
  HAVING COUNT(*) = COUNT(amount_usd)
),
eligible AS (
  SELECT COUNT(*) AS covered_buyers
  FROM customers
  HAVING COUNT(*) >= 30 AND SAFE_DIVIDE(COUNT(*), (SELECT COUNT(DISTINCT uid) FROM orders)) >= 0.8
),
ranked AS (
  SELECT recency_days, frequency, monetary_usd,
    CAST(CEIL(3 * CUME_DIST() OVER (ORDER BY recency_days DESC)) AS INT64) AS r,
    CAST(CEIL(3 * CUME_DIST() OVER (ORDER BY frequency)) AS INT64) AS f,
    CAST(CEIL(3 * CUME_DIST() OVER (ORDER BY monetary_usd)) AS INT64) AS m
  FROM customers CROSS JOIN eligible
)
SELECT r, f, m, COUNT(*) AS buyers, AVG(recency_days) AS mean_recency_days,
  AVG(frequency) AS mean_orders, SUM(monetary_usd) AS revenue_usd
FROM ranked
GROUP BY r, f, m
ORDER BY buyers DESC, r, f, m
