-- orders
SELECT amount_usd, COUNT(*) AS orders
FROM orders
WHERE amount_usd IS NOT NULL
GROUP BY amount_usd
ORDER BY amount_usd
