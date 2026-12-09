, purchases AS (
  SELECT transaction_id, uid, sid, ts, day, amount_usd, items,
    COUNT(DISTINCT uid) OVER (PARTITION BY transaction_id) AS owners,
    COUNT(DISTINCT amount_usd) OVER (PARTITION BY transaction_id) AS amounts,
    MAX(amount_usd) OVER (PARTITION BY transaction_id) AS known_amount,
    COUNTIF(amount_usd < 0) OVER (PARTITION BY transaction_id) AS negatives
  FROM facts
  WHERE name = 'purchase' AND transaction_id IS NOT NULL
),
orders AS (
  SELECT transaction_id, uid, sid, day,
    IF(amounts = 1 AND negatives = 0, known_amount, NULL) AS amount_usd, items
  FROM purchases
  WHERE owners = 1 AND uid IS NOT NULL
  QUALIFY ROW_NUMBER() OVER (
    PARTITION BY transaction_id
    ORDER BY ts IS NULL, ts, amount_usd IS NULL, day, sid IS NULL, sid, TO_JSON_STRING(items)
  ) = 1
)
