, active AS (
    SELECT count(DISTINCT user_id) AS users FROM active_days a CROSS JOIN bounds b
    WHERE a.day >= b.start_day AND a.day < b.stop_day
), failed AS (
    SELECT count(*) AS attempts
    FROM events e JOIN population u ON u.id = e.user_id CROSS JOIN bounds b
    WHERE e.event_type = 'payment_failed' AND e.recorded_at <= b.as_of
      AND e.occurred_at >= greatest(u.registered_at, b.start_day)
      AND e.occurred_at < least(b.stop_day, b.observed)
), succeeded AS (
    SELECT count(*) AS attempts
    FROM payments p JOIN subscriptions s ON s.id = p.subscription_id
    JOIN population u ON u.id = s.user_id CROSS JOIN bounds b
    WHERE p.kind = 'charge' AND p.recorded_at <= b.as_of AND s.recorded_at <= b.as_of
      AND p.occurred_at >= greatest(u.registered_at, b.start_day)
      AND p.occurred_at < least(b.stop_day, b.observed)
)
SELECT b.complete_range AS complete, b.currency,
       CASE WHEN b.complete_range THEN c.gross END AS gross_cash,
       CASE WHEN b.complete_range THEN c.refunds END AS refunds,
       CASE WHEN b.complete_range THEN c.gross - c.refunds END AS net_cash,
       CASE WHEN b.complete_range THEN a.users END AS active_users,
       CASE WHEN b.complete_range THEN c.payers END AS paying_users,
       CASE WHEN b.complete_range THEN (c.gross - c.refunds) / nullif(a.users, 0) END AS arpu,
       CASE WHEN b.complete_range THEN (c.gross - c.refunds) / nullif(c.payers, 0) END AS arppu,
       CASE WHEN b.complete_range THEN c.refunds / nullif(c.gross, 0) END AS refund_rate,
       CASE WHEN b.complete_range THEN f.attempts END AS failed_attempts_all_currencies,
       CASE WHEN b.complete_range THEN s.attempts END AS successful_attempts_all_currencies,
       CASE WHEN b.complete_range THEN f.attempts::numeric / nullif(f.attempts + s.attempts, 0) END AS payment_failure_rate
FROM bounds b CROSS JOIN cash c CROSS JOIN active a CROSS JOIN failed f CROSS JOIN succeeded s
