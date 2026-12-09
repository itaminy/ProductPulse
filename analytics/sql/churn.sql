, activity_summary AS (
    SELECT a.user_id, max(a.day) FILTER (WHERE a.day < b.start_day) AS last_start,
           max(a.day) AS last_end
    FROM active_days a CROSS JOIN bounds b
    WHERE a.day < b.stop_day
    GROUP BY a.user_id
), behavior AS (
    SELECT count(*) FILTER (WHERE u.reg_day <= b.start_day - 30
                               AND d.last_start >= b.start_day - 30) AS user_base,
           count(*) FILTER (WHERE u.reg_day <= b.start_day - 30 AND d.last_start >= b.start_day - 30
                               AND d.last_end < b.stop_day - 30) AS churned,
           count(*) FILTER (WHERE d.last_start < b.start_day - 30
                               AND d.last_end >= greatest(b.start_day, b.stop_day - 30)) AS reactivated
    FROM activity_summary d JOIN population u ON u.id = d.user_id CROSS JOIN bounds b
), opening AS (
    SELECT DISTINCT ON (h.user_id) h.user_id, h.paid, h.mrr
    FROM paid_history h CROSS JOIN bounds b WHERE h.effective_at < b.start_day
    ORDER BY h.user_id, h.effective_at DESC, h.source_sequence DESC
), closing AS (
    SELECT DISTINCT ON (h.user_id) h.user_id, h.paid, h.mrr
    FROM paid_history h CROSS JOIN bounds b WHERE h.effective_at < b.stop_day
    ORDER BY h.user_id, h.effective_at DESC, h.source_sequence DESC
), paid_base AS (
    SELECT count(*) FILTER (WHERE o.paid) AS users,
           count(*) FILTER (WHERE o.paid AND NOT coalesce(c.paid, false)) AS churned,
           coalesce(sum(o.mrr), 0) AS opening_mrr,
           coalesce(sum(greatest(o.mrr - coalesce(c.mrr, 0), 0)), 0) AS lost_mrr
    FROM opening o LEFT JOIN closing c USING (user_id)
), transitions AS (
    SELECT h.*,
           lag(paid, 1, false) OVER w AS was_paid,
           count(*) FILTER (WHERE paid) OVER (w ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING) AS prior_paid
    FROM paid_history h
    WINDOW w AS (PARTITION BY user_id ORDER BY effective_at, source_sequence)
), movements AS (
    SELECT count(*) FILTER (WHERE was_paid AND NOT paid) AS ends,
           count(DISTINCT user_id) FILTER (WHERE was_paid AND status = 'ended') AS cancellations,
           count(DISTINCT user_id) FILTER (WHERE NOT was_paid AND paid AND prior_paid > 0) AS reactivated
    FROM transitions t CROSS JOIN bounds b
    WHERE t.effective_at >= b.start_day AND t.effective_at < b.stop_day
)
SELECT b.complete_range AS complete, coverage.behavior_complete, 30 AS inactivity_days,
       CASE WHEN coverage.behavior_complete THEN a.user_base END AS user_base,
       CASE WHEN coverage.behavior_complete THEN a.churned END AS churned_users,
       CASE WHEN coverage.behavior_complete THEN a.churned::numeric / nullif(a.user_base, 0) END AS user_churn_rate,
       CASE WHEN coverage.behavior_complete THEN a.reactivated END AS reactivated_users,
       CASE WHEN b.complete_range THEN p.users END AS paid_base,
       CASE WHEN b.complete_range THEN p.churned END AS churned_subscribers,
       CASE WHEN b.complete_range THEN p.churned::numeric / nullif(p.users, 0) END AS subscription_churn_rate,
       CASE WHEN b.complete_range THEN m.cancellations END AS cancelled_subscriptions,
       CASE WHEN b.complete_range THEN m.ends END AS paid_access_ends,
       CASE WHEN b.complete_range THEN m.reactivated END AS reactivated_subscribers,
       NULL::bigint AS scheduled_cancellations, b.currency,
       CASE WHEN b.complete_range THEN p.opening_mrr END AS opening_mrr,
       CASE WHEN b.complete_range THEN p.lost_mrr END AS lost_base_mrr,
       CASE WHEN b.complete_range THEN p.lost_mrr / nullif(p.opening_mrr, 0) END AS revenue_churn_rate
FROM bounds b CROSS JOIN behavior a CROSS JOIN paid_base p CROSS JOIN movements m
CROSS JOIN LATERAL (
    SELECT b.complete_range AND b.start_day - 30 >= coalesce(b.coverage_start, b.start_day - 30) AS behavior_complete
) coverage
