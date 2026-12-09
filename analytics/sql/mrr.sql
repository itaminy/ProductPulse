, periods AS (
    SELECT greatest(g::date, b.covered_start) AS period_start,
           least((g + ('1 ' || b.grain)::interval)::date, b.stop_day, b.observed) AS period_end
    FROM bounds b CROSS JOIN LATERAL generate_series(
        date_trunc(b.grain, b.covered_start), least(b.stop_day, b.observed) - 1, ('1 ' || b.grain)::interval
    ) g
    WHERE b.covered_start < least(b.stop_day, b.observed)
), transitions AS MATERIALIZED (
    SELECT h.*,
           lag(mrr, 1, 0::numeric) OVER w AS before_mrr,
           count(*) FILTER (WHERE mrr > 0) OVER (w ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING) AS prior_paid
    FROM paid_history h
    WINDOW w AS (PARTITION BY user_id ORDER BY effective_at, source_sequence)
), opening AS (
    SELECT coalesce(sum(mrr), 0) AS total
    FROM (
        SELECT DISTINCT ON (t.user_id) t.mrr
        FROM transitions t CROSS JOIN bounds b WHERE t.effective_at < b.covered_start
        ORDER BY t.user_id, t.effective_at DESC, t.source_sequence DESC
    ) old
), movements AS (
    SELECT p.period_start, p.period_end,
           coalesce(sum(t.mrr) FILTER (WHERE t.before_mrr = 0 AND t.mrr > 0 AND t.prior_paid = 0), 0) AS new_mrr,
           coalesce(sum(t.mrr - t.before_mrr) FILTER (WHERE t.before_mrr > 0 AND t.mrr > t.before_mrr), 0) AS expansion_mrr,
           coalesce(sum(t.mrr - t.before_mrr) FILTER (WHERE t.mrr > 0 AND t.mrr < t.before_mrr), 0) AS contraction_mrr,
           coalesce(sum(-t.before_mrr) FILTER (WHERE t.before_mrr > 0 AND t.mrr = 0), 0) AS churned_mrr,
           coalesce(sum(t.mrr) FILTER (WHERE t.before_mrr = 0 AND t.mrr > 0 AND t.prior_paid > 0), 0) AS reactivation_mrr
    FROM periods p LEFT JOIN transitions t ON t.effective_at >= p.period_start AND t.effective_at < p.period_end
    GROUP BY p.period_start, p.period_end
), snapshot_dates AS (
    SELECT period_start AS boundary FROM periods UNION SELECT period_end FROM periods
), snapshots AS MATERIALIZED (
    SELECT d.boundary, latest.*
    FROM snapshot_dates d CROSS JOIN LATERAL (
        SELECT DISTINCT ON (h.user_id) h.user_id, h.mrr
        FROM paid_history h WHERE h.effective_at < d.boundary
        ORDER BY h.user_id, h.effective_at DESC, h.source_sequence DESC
    ) latest WHERE latest.mrr > 0
), observed_closing AS (
    SELECT p.period_start, coalesce(sum(s.mrr), 0) AS closing_mrr, count(s.user_id) AS paid_subscriptions
    FROM periods p LEFT JOIN snapshots s ON s.boundary = p.period_end
    GROUP BY p.period_start
), base_retention AS (
    SELECT p.period_start, sum(initial.mrr) AS base_mrr,
           sum(least(initial.mrr, coalesce(final.mrr, 0))) AS retained_mrr,
           sum(coalesce(final.mrr, 0)) AS final_base_mrr
    FROM periods p
    LEFT JOIN snapshots initial ON initial.boundary = p.period_start
    LEFT JOIN snapshots final ON final.boundary = p.period_end AND final.user_id = initial.user_id
    GROUP BY p.period_start
), component_delta AS (
    SELECT m.*, m.new_mrr + m.expansion_mrr + m.contraction_mrr + m.churned_mrr + m.reactivation_mrr AS delta
    FROM movements m
), reconciled AS (
    SELECT d.*, o.total + coalesce(sum(d.delta) OVER (
        ORDER BY d.period_start ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
    ), 0) AS opening_mrr
    FROM component_delta d CROSS JOIN opening o
)
SELECT r.period_start, r.period_end AS period_end_exclusive, b.currency, r.opening_mrr,
       r.new_mrr, r.expansion_mrr, r.contraction_mrr, r.churned_mrr, r.reactivation_mrr,
       c.closing_mrr, c.closing_mrr * 12 AS arr, r.opening_mrr + r.delta = c.closing_mrr AS reconciled,
       c.paid_subscriptions, r.delta AS net_mrr_change,
       k.retained_mrr / nullif(k.base_mrr, 0) AS grr,
       k.final_base_mrr / nullif(k.base_mrr, 0) AS nrr
FROM reconciled r JOIN observed_closing c USING (period_start) JOIN base_retention k USING (period_start) CROSS JOIN bounds b
ORDER BY r.period_start
