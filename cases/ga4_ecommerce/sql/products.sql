-- orders
, lines AS (
  SELECT transaction_id, observed(item.item_id) AS item_id, observed(item.item_name) AS item_name,
    observed(item.item_category) AS category, item.quantity,
    SAFE_CAST(item.item_revenue_in_usd AS NUMERIC) AS amount
  FROM orders
  CROSS JOIN UNNEST(items) AS item
)
SELECT IF(GROUPING(item_id) = 1, 'category', 'item') AS grain,
  category, item_id, item_name, COUNT(DISTINCT transaction_id) AS orders,
  COUNT(*) AS item_rows, SUM(quantity) AS quantity,
  COUNTIF(amount >= 0) AS priced_item_rows, SUM(IF(amount >= 0, amount, NULL)) AS item_revenue_usd
FROM lines
GROUP BY GROUPING SETS ((category, item_id, item_name), (category))
ORDER BY grain, item_revenue_usd DESC, category, item_id, item_name
