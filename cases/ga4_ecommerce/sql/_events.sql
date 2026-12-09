CREATE TEMP FUNCTION observed(value STRING) AS (
  IF(LOWER(TRIM(value)) IN ('', '<other>', '(not set)', 'null'), NULL, TRIM(value))
);

WITH source AS (
  SELECT
    _TABLE_SUFFIX AS suffix, SAFE.PARSE_DATE('%Y%m%d', event_date) AS day,
    event_timestamp AS ts, event_name AS name, event_bundle_sequence_id AS bundle,
    observed(user_pseudo_id) AS uid, observed(user_id) AS login_id,
    observed(device.category) AS device, observed(geo.country) AS country,
    observed(traffic_source.source) AS source, observed(traffic_source.medium) AS medium,
    observed(traffic_source.name) AS campaign,
    observed(ecommerce.transaction_id) AS transaction_id,
    SAFE_CAST(ecommerce.purchase_revenue_in_usd AS NUMERIC) AS amount_usd,
    SAFE_CAST(ecommerce.purchase_revenue AS NUMERIC) AS local_amount,
    items,
    (SELECT AS STRUCT
      COUNTIF(key = 'ga_session_id') AS sid_keys,
      COUNT(DISTINCT IF(key = 'ga_session_id', value.int_value, NULL)) AS sid_values,
      MAX(IF(key = 'ga_session_id', value.int_value, NULL)) AS sid,
      IF(COUNT(DISTINCT IF(key = 'currency', observed(value.string_value), NULL)) = 1,
         MAX(IF(key = 'currency', observed(value.string_value), NULL)), NULL) AS currency,
      IF(COUNT(DISTINCT IF(key = 'source', observed(value.string_value), NULL)) = 1,
         MAX(IF(key = 'source', observed(value.string_value), NULL)), NULL) AS session_source,
      IF(COUNT(DISTINCT IF(key = 'medium', observed(value.string_value), NULL)) = 1,
         MAX(IF(key = 'medium', observed(value.string_value), NULL)), NULL) AS session_medium,
      IF(COUNT(DISTINCT IF(key = 'campaign', observed(value.string_value), NULL)) = 1,
         MAX(IF(key = 'campaign', observed(value.string_value), NULL)), NULL) AS session_campaign
      FROM UNNEST(event_params)) AS params
  FROM `bigquery-public-data.ga4_obfuscated_sample_ecommerce.events_*`
  WHERE _TABLE_SUFFIX BETWEEN '20201101' AND '20210131'
),
events AS (
  SELECT
    suffix, day, ts, name, bundle, uid, login_id, device, country, raw.source AS source, medium, campaign,
    transaction_id, amount_usd, local_amount, items,
    IF(params.sid_values = 1 AND params.sid > 0, params.sid, NULL) AS sid,
    params.sid_keys, params.sid_values, params.currency,
    params.session_source, params.session_medium, params.session_campaign
  FROM source AS raw
),
facts AS (
  SELECT
    day, ts, name, uid, sid, device, country, source, medium, campaign,
    transaction_id, amount_usd, items, session_source, session_medium, session_campaign
  FROM events
  WHERE day BETWEEN DATE '2020-11-01' AND DATE '2021-01-31'
)
