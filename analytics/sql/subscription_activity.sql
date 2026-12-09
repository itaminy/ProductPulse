, changes AS (
    SELECT h.*, lag(mrr, 1, 0::numeric) OVER w AS before_mrr,
           lag(plan_id) OVER w AS before_plan,
           lag(paid, 1, false) OVER w AS before_paid,
           lead(effective_at) OVER w AS next_change,
           count(*) FILTER (WHERE paid) OVER (w ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING) AS prior
    FROM paid_history h WINDOW w AS (PARTITION BY user_id ORDER BY effective_at, source_sequence)
), transitions AS (
    SELECT t.*, date_trunc('month', effective_at)::date AS month,
           CASE
               WHEN NOT before_paid AND mrr > 0 THEN CASE WHEN prior = 0 THEN 'new' ELSE 'reactivated' END
               WHEN before_mrr > 0 AND NOT paid THEN 'ended'
               WHEN before_mrr > 0 AND mrr > 0 AND before_plan <> plan_id AND mrr > before_mrr THEN 'upgrade'
               WHEN before_mrr > 0 AND mrr > 0 AND before_plan <> plan_id AND mrr < before_mrr THEN 'downgrade'
               WHEN before_mrr > 0 AND mrr > 0 AND before_plan <> plan_id THEN 'lateral'
           END AS movement
    FROM changes t CROSS JOIN bounds b
    WHERE effective_at >= b.start_day AND effective_at < least(b.stop_day, b.observed)
), renewals AS (
    SELECT date_trunc('month', c.occurred_at)::date AS month, count(*) AS events,
           count(DISTINCT c.user_id) AS users
    FROM cash_entries c CROSS JOIN bounds b
    JOIN changes state ON state.user_id = c.user_id AND state.mrr > 0
      AND state.effective_at < c.occurred_at AND (state.next_change IS NULL OR c.occurred_at <= state.next_change)
    WHERE c.kind = 'charge' AND c.occurred_at >= b.start_day AND c.occurred_at < b.stop_day
    GROUP BY 1
)
SELECT t.month, t.movement, f.code::text AS from_plan, d.code::text AS to_plan,
       count(*) AS events, count(DISTINCT t.user_id) AS users, grouping(f.code, d.code) = 0 AS plan_detail
FROM transitions t LEFT JOIN plans f ON f.id = t.before_plan LEFT JOIN plans d ON d.id = t.plan_id
WHERE t.movement IS NOT NULL
GROUP BY GROUPING SETS ((t.month, t.movement, f.code, d.code), (t.month, t.movement))
UNION ALL SELECT month, 'renewal', NULL, NULL, events, users, false FROM renewals
ORDER BY month, movement, from_plan, to_plan
