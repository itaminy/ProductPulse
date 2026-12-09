, inputs AS MATERIALIZED (
    SELECT u.*, coalesce(c.code, 'unattributed') AS code,
           u.registered_at + make_interval(days => b.horizon) AS deadline,
           EXISTS (
               SELECT 1 FROM events e
               WHERE e.user_id = u.id AND e.event_type = 'project_created'
                 AND e.occurred_at >= u.registered_at
                 AND e.occurred_at < least(u.registered_at + interval '7 days', b.observed::timestamptz)
                 AND e.recorded_at <= b.as_of
           ) AS activated
    FROM cohort_users u CROSS JOIN bounds b LEFT JOIN acquisition_channels c ON c.id = u.acquisition_channel_id
), cohort_cash AS MATERIALIZED (
    SELECT p.user_id, p.id, p.kind, p.amount, p.refund_of_id
    FROM cash_entries p JOIN inputs u ON u.id = p.user_id
    WHERE p.occurred_at < u.deadline
), refunds AS (
    SELECT refund_of_id, sum(amount) AS total FROM cohort_cash WHERE kind = 'refund' GROUP BY refund_of_id
), user_cash AS (
    SELECT p.user_id, bool_or(p.kind = 'charge') AS paid,
           bool_or(p.kind = 'charge' AND p.amount > coalesce(r.total, 0)) AS qualifying,
           sum(CASE WHEN p.kind = 'charge' THEN p.amount ELSE -p.amount END) AS net,
           sum(p.amount) FILTER (WHERE p.kind = 'charge') AS gross
    FROM cohort_cash p LEFT JOIN refunds r ON r.refund_of_id = p.id GROUP BY p.user_id
), retention AS (
    SELECT u.id, bool_or(a.day = u.reg_day + 7) AS d7, bool_or(a.day = u.reg_day + 30) AS d30
    FROM inputs u JOIN active_days a ON a.user_id = u.id AND a.day IN (u.reg_day + 7, u.reg_day + 30)
    GROUP BY u.id
), members AS (
    SELECT CASE WHEN %(pooled)s::boolean THEN 'all' ELSE u.code END AS channel, u.*, c.paid, c.qualifying,
           c.net, c.gross, r.d7, r.d30
    FROM inputs u LEFT JOIN user_cash c ON c.user_id = u.id LEFT JOIN retention r ON r.id = u.id
), grouped AS (
    SELECT channel, count(*) AS registrations, count(*) FILTER (WHERE activated) AS activated,
           count(*) FILTER (WHERE paid) AS paid, count(*) FILTER (WHERE qualifying) AS qualifying,
           count(*) FILTER (WHERE d7) AS d7, count(*) FILTER (WHERE d30) AS d30,
           coalesce(sum(net), 0) AS net, coalesce(sum(gross), 0) AS gross,
           max(registered_at) AS latest, max(reg_day) AS latest_day,
           max(deadline) AS deadline
    FROM members GROUP BY channel
), marketing AS (
    SELECT CASE WHEN %(pooled)s::boolean THEN 'all' ELSE c.code END AS channel, sum(s.amount) AS spend
    FROM marketing_spend s JOIN acquisition_channels c ON c.id = s.acquisition_channel_id CROSS JOIN bounds b
    WHERE s.spend_date >= b.start_day AND s.spend_date < least(b.stop_day, b.observed)
      AND s.recorded_at <= b.as_of AND s.currency = b.currency AND b.country IS NULL
      AND (b.channel IS NULL OR c.code = b.channel)
    GROUP BY 1
), channels AS (
    SELECT 'all'::text AS channel WHERE %(pooled)s::boolean
    UNION
    SELECT c.code FROM acquisition_channels c CROSS JOIN bounds b
    WHERE NOT %(pooled)s::boolean AND (b.channel IS NULL OR c.code = b.channel)
    UNION
    SELECT channel FROM grouped
), results AS (
    SELECT d.channel, b.currency, b.horizon, coalesce(g.registrations, 0) AS registrations,
           b.complete_range AS complete,
           b.complete_range AND coalesce(g.deadline <= b.observed, true) AS mature,
           b.complete_range AND g.latest + interval '7 days' <= b.observed AS mature_activation,
           b.complete_range AND g.latest_day + 8 <= b.observed AS mature_d7,
           b.complete_range AND g.latest_day + 31 <= b.observed AS mature_d30,
           g.activated, coalesce(g.paid, 0) AS paid, coalesce(g.qualifying, 0) AS qualifying,
           g.d7, g.d30, coalesce(g.net, 0) AS net, coalesce(g.gross, 0) AS gross, m.spend
    FROM channels d CROSS JOIN bounds b
    LEFT JOIN grouped g ON g.channel = d.channel LEFT JOIN marketing m ON m.channel = d.channel
), rates AS (
    SELECT r.*, CASE WHEN mature THEN spend / nullif(qualifying, 0) END AS cac,
           CASE WHEN mature THEN net / nullif(registrations, 0) END AS ltv
    FROM results r
)
SELECT channel, currency, horizon AS horizon_days, registrations,
       CASE WHEN complete THEN registrations / nullif(sum(registrations) OVER (), 0) END AS registration_share,
       CASE WHEN mature_activation THEN activated::numeric / nullif(registrations, 0) END AS activation_d7,
       CASE WHEN mature THEN paid::numeric / nullif(registrations, 0) END AS paid_conversion,
       CASE WHEN mature_d7 THEN d7::numeric / nullif(registrations, 0) END AS retention_d7,
       CASE WHEN mature_d30 THEN d30::numeric / nullif(registrations, 0) END AS retention_d30,
       mature, CASE WHEN mature THEN paid END AS paid_users,
       CASE WHEN mature THEN qualifying END AS qualifying_payers,
       CASE WHEN complete THEN spend END AS marketing_spend,
       CASE WHEN complete THEN spend / nullif(registrations, 0) END AS cost_per_registration,
       cac, ltv AS observed_ltv,
       CASE WHEN mature AND qualifying > 0 THEN net / nullif(spend, 0) END AS ltv_cac,
       CASE WHEN mature THEN gross END AS gross_cash,
       CASE WHEN mature THEN net END AS net_cash
FROM rates ORDER BY channel
