WITH RECURSIVE
settings AS (
    SELECT %(start)s::date AS start_day, %(stop)s::date AS stop_day,
           %(as_of)s::timestamptz AS as_of, %(observed_stop)s::date AS observed_stop,
           %(channel)s::text AS channel, %(country)s::text AS country,
           %(currency)s::text AS currency, %(grain)s::text AS grain, %(observed_from)s::date AS observed_from,
           %(horizon)s::integer AS horizon
),
coverage AS (
    SELECT min((src.manifest->'parameters'->>'start')::date) AS day_from,
           max((src.manifest->'parameters'->>'end')::date + 1) AS day_to
    FROM etl.sources src
    JOIN etl.runs r ON r.source_id = src.fingerprint AND r.status = 'succeeded'
),
data_bounds AS (
    SELECT s.*, coalesce(s.observed_from, c.day_from) AS coverage_start,
           least(s.as_of::date, coalesce(s.observed_stop, c.day_to, s.as_of::date)) AS observed
    FROM settings s CROSS JOIN coverage c
),
bounds AS (
    SELECT b.*, greatest(b.start_day, b.coverage_start) AS covered_start,
           b.start_day >= coalesce(b.coverage_start, b.start_day) AND b.stop_day <= b.observed AS complete_range
    FROM data_bounds b
),
population AS MATERIALIZED (
    SELECT u.id, u.registered_at, u.registered_at::date AS reg_day, u.acquisition_channel_id
    FROM users u CROSS JOIN bounds b
    LEFT JOIN acquisition_channels c ON c.id = u.acquisition_channel_id
    WHERE u.recorded_at <= b.as_of AND u.registered_at < b.observed
      AND (%(channel)s::text IS NULL OR c.code = %(channel)s::text)
      AND (%(country)s::text IS NULL OR %(country)s::text = (
          SELECT e.properties->>'country' FROM events e
          WHERE e.user_id = u.id AND e.event_type = 'signup_completed'
            AND e.occurred_at >= u.registered_at AND e.occurred_at < b.observed
            AND e.recorded_at <= b.as_of
          ORDER BY e.occurred_at, e.external_id LIMIT 1
      ))
),
active_days AS MATERIALIZED (
    SELECT DISTINCT e.user_id, e.occurred_at::date AS day
    FROM events e
    JOIN event_types t ON t.code = e.event_type AND t.counts_as_activity
    JOIN population u ON u.id = e.user_id
    CROSS JOIN bounds b
    WHERE e.occurred_at >= u.registered_at AND e.occurred_at < b.observed
      AND e.recorded_at <= b.as_of
),
cohort_users AS (
    SELECT u.* FROM population u CROSS JOIN bounds b
    WHERE u.reg_day >= b.start_day AND u.reg_day < b.stop_day
),
paid_history AS MATERIALIZED (
    SELECT s.user_id, h.effective_at, h.source_sequence, h.status, p.id AS plan_version_id,
           p.plan_id, p.name AS plan_name, p.billing_months,
           p.currency, COALESCE(h.status = 'active' AND p.price > 0, false) AS paid,
           CASE WHEN h.status = 'active' AND p.currency = b.currency
             THEN round(p.price / p.billing_months, 12) ELSE 0::numeric END AS mrr
    FROM subscription_events h
    JOIN subscriptions s ON s.id = h.subscription_id
    JOIN population u ON u.id = s.user_id
    LEFT JOIN plan_versions p ON p.id = h.plan_version_id
    CROSS JOIN bounds b
    WHERE h.recorded_at <= b.as_of AND s.recorded_at <= b.as_of
      AND h.effective_at >= u.registered_at AND h.effective_at < b.observed
      AND (p.id IS NULL OR p.recorded_at <= b.as_of)
),
cash_entries AS MATERIALIZED (
    SELECT p.*, s.user_id
    FROM payments p
    JOIN subscriptions s ON s.id = p.subscription_id
    JOIN population u ON u.id = s.user_id
    CROSS JOIN bounds b
    WHERE p.recorded_at <= b.as_of AND s.recorded_at <= b.as_of
      AND p.occurred_at >= u.registered_at AND p.occurred_at < b.observed
      AND p.currency = b.currency
      AND (p.kind = 'charge' OR EXISTS (
          SELECT 1 FROM payments original
          WHERE original.id = p.refund_of_id AND original.recorded_at <= b.as_of
      ))
)
