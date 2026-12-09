-- events
, steps AS (
  SELECT uid, sid, day, ts, name, device, source, medium
  FROM facts
  WHERE uid IS NOT NULL AND sid IS NOT NULL AND ts IS NOT NULL
    AND name IN ('view_item', 'add_to_cart', 'begin_checkout', 'purchase')
),
entries AS (
  SELECT uid, sid, ts AS entry_ts, IF(COUNT(DISTINCT device) = 1, MAX(device), NULL) AS device,
    IF(COUNT(DISTINCT TO_JSON_STRING(STRUCT(source, medium))) = 1,
       ANY_VALUE(STRUCT(source, medium)),
       STRUCT(CAST(NULL AS STRING) AS source, CAST(NULL AS STRING) AS medium)) AS channel
  FROM steps
  WHERE name = 'view_item'
  GROUP BY uid, sid, ts
  HAVING MAX(day) < DATE '2021-01-31'
  QUALIFY ts = MIN(ts) OVER (PARTITION BY uid, sid)
),
sequences AS (
  SELECT e.uid, e.sid, e.device, e.channel.source AS source, e.channel.medium AS medium,
    ARRAY_AGG(IF(s.name = 'add_to_cart', s.ts, NULL) IGNORE NULLS) AS carts,
    ARRAY_AGG(IF(s.name = 'begin_checkout', s.ts, NULL) IGNORE NULLS) AS checkouts,
    ARRAY_AGG(IF(s.name = 'purchase', s.ts, NULL) IGNORE NULLS) AS purchases
  FROM entries e
  LEFT JOIN steps s ON e.uid = s.uid AND e.sid = s.sid AND s.ts > e.entry_ts
    AND s.ts <= e.entry_ts + 1800000000
  GROUP BY e.uid, e.sid, e.device, e.channel.source, e.channel.medium
),
cart AS (
  SELECT device, source, medium, checkouts, purchases, (SELECT MIN(ts) FROM UNNEST(carts) AS ts) AS cart_ts
  FROM sequences
),
checkout AS (
  SELECT device, source, medium, purchases, cart_ts,
    (SELECT MIN(ts) FROM UNNEST(checkouts) AS ts WHERE ts > cart_ts) AS checkout_ts
  FROM cart
),
completed AS (
  SELECT device, source, medium, cart_ts IS NOT NULL AS added, checkout_ts IS NOT NULL AS started,
    EXISTS(SELECT 1 FROM UNNEST(purchases) AS ts WHERE ts > checkout_ts) AS purchased
  FROM checkout
),
counts AS (
  SELECT 'all' AS dimension, 'All sessions' AS label,
    [COUNT(*), COUNTIF(added), COUNTIF(started), COUNTIF(purchased)] AS stages
  FROM completed
  UNION ALL
  SELECT d.dimension, d.label, [COUNT(*), COUNTIF(c.added), COUNTIF(c.started), COUNTIF(c.purchased)] AS stages
  FROM completed AS c
  CROSS JOIN UNNEST(ARRAY<STRUCT<dimension STRING, label STRING>>[
    ('device', c.device),
    ('first_user_channel', TO_JSON_STRING(STRUCT(c.source, c.medium)))]) AS d
  GROUP BY d.dimension, d.label
)
SELECT dimension, label, position + 1 AS stage_order, stage, stages[OFFSET(position)] AS sessions,
  SAFE_DIVIDE(stages[OFFSET(position)], stages[SAFE_OFFSET(position - 1)]) AS step_conversion,
  SAFE_DIVIDE(stages[OFFSET(position)], stages[OFFSET(0)]) AS overall_conversion,
  stages[SAFE_OFFSET(position - 1)] - stages[OFFSET(position)] AS lost_sessions,
  SAFE_DIVIDE(stages[SAFE_OFFSET(position - 1)] - stages[OFFSET(position)],
    stages[SAFE_OFFSET(position - 1)]) AS relative_loss
FROM counts
CROSS JOIN UNNEST(['view_item', 'add_to_cart', 'begin_checkout', 'purchase']) AS stage WITH OFFSET AS position
ORDER BY dimension, label, stage_order
