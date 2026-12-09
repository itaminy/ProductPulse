, cash AS (
    SELECT coalesce(sum(c.amount) FILTER (WHERE c.kind = 'charge'), 0) AS gross,
           coalesce(sum(c.amount) FILTER (WHERE c.kind = 'refund'), 0) AS refunds,
           count(DISTINCT c.user_id) FILTER (WHERE c.kind = 'charge') AS payers
    FROM cash_entries c CROSS JOIN bounds b
    WHERE c.occurred_at >= b.start_day AND c.occurred_at < b.stop_day
)
