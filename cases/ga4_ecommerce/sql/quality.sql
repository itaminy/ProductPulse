-- events
, fingerprints AS (
  SELECT COUNT(*) AS n
  FROM events
  WHERE uid IS NOT NULL AND ts IS NOT NULL
  GROUP BY suffix, uid, sid, ts, name, bundle, transaction_id
),
transaction_audit AS (
  SELECT transaction_id, COUNT(*) AS n, COUNT(DISTINCT uid) AS owners,
    COUNT(DISTINCT amount_usd) AS amounts
  FROM events
  WHERE name = 'purchase' AND transaction_id IS NOT NULL
  GROUP BY transaction_id
)
SELECT COUNT(*) AS events, COUNT(DISTINCT uid) AS users, COUNT(DISTINCT login_id) AS login_ids,
  COUNT(DISTINCT IF(uid IS NOT NULL AND sid IS NOT NULL, TO_JSON_STRING(STRUCT(uid, sid)), NULL)) AS sessions,
  COUNT(DISTINCT suffix) AS populated_tables, MIN(day) AS first_day, MAX(day) AS last_day,
  COUNT(DISTINCT day) AS observed_days,
  TIMESTAMP_MICROS(MIN(ts)) AS first_utc, TIMESTAMP_MICROS(MAX(ts)) AS last_utc,
  COUNTIF(day IS NULL OR FORMAT_DATE('%Y%m%d', day) != suffix) AS date_mismatches,
  COUNTIF(ts IS NULL) AS missing_timestamp, COUNTIF(uid IS NULL) AS missing_user,
  COUNTIF(uid IS NULL OR sid IS NULL) AS unusable_session_key,
  COUNTIF(sid_keys > 1) AS repeated_session_key, COUNTIF(sid_values > 1) AS conflicting_session_key,
  COUNTIF(device IS NULL) AS missing_device, COUNTIF(country IS NULL) AS missing_country,
  COUNTIF(source IS NULL OR medium IS NULL) AS missing_first_user_attribution,
  COUNTIF(session_source IS NULL AND session_medium IS NULL AND session_campaign IS NULL)
    AS events_without_session_attribution_params,
  COUNTIF(name = 'purchase') AS purchase_events,
  COUNTIF(name = 'purchase' AND transaction_id IS NULL) AS missing_transaction,
  COUNTIF(name = 'purchase' AND currency IS NULL) AS missing_currency,
  COUNTIF(name = 'purchase' AND local_amount IS NULL) AS missing_local_revenue,
  COUNTIF(name = 'purchase' AND amount_usd IS NULL) AS missing_usd_revenue,
  COUNTIF(name = 'purchase' AND (amount_usd < 0 OR local_amount < 0)) AS negative_purchase,
  COUNTIF(name = 'purchase' AND COALESCE(ARRAY_LENGTH(items), 0) = 0) AS purchase_without_items,
  (SELECT COALESCE(SUM(n - 1), 0) FROM fingerprints) AS event_signature_collisions,
  (SELECT COUNTIF(n > 1) FROM transaction_audit) AS repeated_transaction_ids,
  (SELECT COUNTIF(owners != 1) FROM transaction_audit) AS transaction_owner_anomalies,
  (SELECT COUNTIF(amounts > 1) FROM transaction_audit) AS transaction_amount_conflicts
FROM events
