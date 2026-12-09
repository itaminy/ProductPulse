-- events
SELECT d.dimension, d.label, COUNT(*) AS events,
  COUNT(DISTINCT e.uid) AS users,
  COUNT(DISTINCT IF(e.uid IS NOT NULL AND e.sid IS NOT NULL, TO_JSON_STRING(STRUCT(e.uid, e.sid)), NULL))
    AS sessions
FROM events AS e
CROSS JOIN UNNEST(ARRAY<STRUCT<dimension STRING, label STRING>>[
  ('event', e.name),
  ('device', e.device), ('country', e.country), ('first_user_source', e.source),
  ('first_user_medium', e.medium), ('first_user_campaign', e.campaign),
  ('observed_session_source', e.session_source), ('observed_session_medium', e.session_medium),
  ('observed_session_campaign', e.session_campaign)
]) AS d
GROUP BY d.dimension, d.label
UNION ALL
SELECT 'purchase_currency', e.currency, COUNT(*), COUNT(DISTINCT e.uid),
  COUNT(DISTINCT IF(e.uid IS NOT NULL AND e.sid IS NOT NULL, TO_JSON_STRING(STRUCT(e.uid, e.sid)), NULL))
FROM events AS e
WHERE e.name = 'purchase'
GROUP BY e.currency
ORDER BY dimension, events DESC, label
