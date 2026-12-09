, snapshot AS (
    SELECT DISTINCT ON (h.user_id) h.*
    FROM paid_history h CROSS JOIN bounds b
    WHERE h.effective_at < b.stop_day AND b.stop_day <= b.observed AND b.stop_day > b.covered_start
    ORDER BY h.user_id, h.effective_at DESC, h.source_sequence DESC
)
SELECT s.plan_version_id, p.code AS plan, s.plan_name, s.billing_months, s.currency,
       count(*) AS paid_subscriptions, sum(s.mrr) AS mrr
FROM snapshot s JOIN plans p ON p.id = s.plan_id
WHERE s.mrr > 0 AND (%(plan)s::text IS NULL OR p.code = %(plan)s)
GROUP BY s.plan_version_id, p.code, s.plan_name, s.billing_months, s.currency
ORDER BY p.code, s.billing_months, s.plan_version_id
