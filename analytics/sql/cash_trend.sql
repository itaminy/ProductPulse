, periods AS (
    SELECT greatest(month::date, b.start_day) AS start_date,
           least((month + interval '1 month')::date, b.stop_day) AS stop_date,
           month::date AS month
    FROM bounds b CROSS JOIN LATERAL generate_series(date_trunc('month', b.start_day),
        b.stop_day - 1, interval '1 month') month
), cash AS (
    SELECT date_trunc('month', c.occurred_at)::date AS month,
           sum(c.amount) FILTER (WHERE c.kind = 'charge') AS gross,
           sum(c.amount) FILTER (WHERE c.kind = 'refund') AS refunds
    FROM cash_entries c CROSS JOIN bounds b
    WHERE c.occurred_at >= b.start_day AND c.occurred_at < b.stop_day
    GROUP BY 1
), refunds AS (
    SELECT r.refund_of_id, date_trunc('month', r.occurred_at)::date AS month,
           r.occurred_at, r.id, p.amount,
           sum(r.amount) OVER (PARTITION BY r.refund_of_id ORDER BY r.occurred_at, r.id) AS cumulative
    FROM cash_entries r JOIN payments p ON p.id = r.refund_of_id CROSS JOIN bounds b
    WHERE r.kind = 'refund' AND r.occurred_at < b.stop_day
), classified AS (
    SELECT DISTINCT ON (month, refund_of_id) month, cumulative >= amount AS full_refund
    FROM refunds CROSS JOIN bounds b WHERE occurred_at >= b.start_day
    ORDER BY month, refund_of_id, occurred_at DESC, id DESC
), refund_counts AS (
    SELECT month, count(*) FILTER (WHERE full_refund) AS full_refunds,
           count(*) FILTER (WHERE NOT full_refund) AS partial_refunds FROM classified GROUP BY month
), attempts AS (
    SELECT date_trunc('month', p.occurred_at)::date AS month, count(*) AS succeeded, 0::bigint AS failed
    FROM payments p JOIN subscriptions s ON s.id = p.subscription_id
    JOIN population u ON u.id = s.user_id CROSS JOIN bounds b
    WHERE p.kind = 'charge' AND p.recorded_at <= b.as_of AND s.recorded_at <= b.as_of
      AND p.occurred_at >= greatest(u.registered_at, b.start_day) AND p.occurred_at < least(b.stop_day, b.observed)
    GROUP BY 1
    UNION ALL
    SELECT date_trunc('month', e.occurred_at)::date, 0::bigint, count(*)
    FROM events e JOIN population u ON u.id = e.user_id CROSS JOIN bounds b
    WHERE e.event_type = 'payment_failed' AND e.recorded_at <= b.as_of
      AND e.occurred_at >= greatest(u.registered_at, b.start_day) AND e.occurred_at < least(b.stop_day, b.observed)
    GROUP BY 1
), grouped_attempts AS (
    SELECT month, sum(succeeded)::bigint AS succeeded, sum(failed)::bigint AS failed FROM attempts GROUP BY month
), monthly AS (
    SELECT p.*, b.currency, p.start_date >= b.covered_start AND p.stop_date <= b.observed AS complete
    FROM periods p CROSS JOIN bounds b
)
SELECT p.start_date, p.stop_date - 1 AS end_date, p.currency, p.complete,
       CASE WHEN complete THEN coalesce(c.gross, 0) END AS gross_cash,
       CASE WHEN complete THEN coalesce(c.refunds, 0) END AS refunds,
       CASE WHEN complete THEN coalesce(c.gross, 0) - coalesce(c.refunds, 0) END AS net_cash,
       CASE WHEN complete THEN coalesce(f.full_refunds, 0) END AS full_refunds,
       CASE WHEN complete THEN coalesce(f.partial_refunds, 0) END AS partial_refunds,
       CASE WHEN complete THEN coalesce(a.succeeded, 0) END AS successful_attempts_all_currencies,
       CASE WHEN complete THEN coalesce(a.failed, 0) END AS failed_attempts_all_currencies
FROM monthly p LEFT JOIN cash c USING (month)
LEFT JOIN refund_counts f USING (month) LEFT JOIN grouped_attempts a USING (month)
ORDER BY p.start_date
