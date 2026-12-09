WITH protocol AS (
    SELECT * FROM jsonb_to_recordset(%(protocol)s::jsonb)
        AS p(code text, horizon integer, primary_metric text, event_code text, signup boolean)
), coverage AS (
    SELECT least(%(as_of)s::timestamptz, coalesce(
        max((s.manifest->'parameters'->>'end')::date + 1)::timestamptz, %(as_of)s)) AS observed
    FROM etl.sources s JOIN etl.runs r ON r.source_id = s.fingerprint AND r.status = 'succeeded'
), assigned AS MATERIALIZED (
    SELECT e.code, a.variant_code AS variant, a.user_id, a.assigned_at, p.horizon,
           p.primary_metric, p.event_code, false AS signup, null::boolean AS completed,
           a.assigned_at < greatest(e.started_at, u.registered_at)
               OR a.assigned_at >= coalesce(e.ended_at, 'infinity') AS invalid,
           false AS link_mismatch
    FROM protocol p JOIN experiments e USING (code)
    JOIN experiment_assignments a ON a.experiment_id = e.id
    JOIN users u ON u.id = a.user_id
    WHERE NOT p.signup AND a.assigned_at < %(as_of)s AND a.recorded_at <= %(as_of)s AND u.recorded_at <= %(as_of)s
    UNION ALL
    SELECT e.code, t.variant_code, t.user_id, t.occurred_at, p.horizon, p.primary_metric, null, true, t.completed,
           t.occurred_at < e.started_at OR t.occurred_at >= coalesce(e.ended_at, 'infinity'),
           t.completed AND NOT EXISTS (
               SELECT 1 FROM experiment_assignments a
               WHERE (a.experiment_id, a.user_id, a.variant_code, a.assigned_at) =
                     (e.id, t.user_id, t.variant_code, t.occurred_at) AND a.recorded_at <= %(as_of)s)
    FROM protocol p JOIN experiments e USING (code)
    JOIN etl.signup_attempts t ON t.experiment_id = e.id
    WHERE p.signup AND t.occurred_at < %(as_of)s
), windows AS (
    SELECT a.*, a.assigned_at + make_interval(days => a.horizon) AS deadline, c.observed,
           a.assigned_at + make_interval(days => a.horizon) <= c.observed AND NOT a.invalid AS mature
    FROM assigned a CROSS JOIN coverage c
)
SELECT w.code, w.variant, w.assigned_at, w.invalid, w.link_mismatch, w.mature, w.observed,
       CASE WHEN w.signup THEN w.completed::int WHEN w.primary_metric = 'payment' THEN cash.paid
            ELSE ev.target END AS primary_value,
       ev.activated, ev.retained, ev.tasks, session.visits, session.duration_seconds,
       cash.first_paid, cash.revenue, ev.payment_failure,
       CASE WHEN w.event_code IS NOT NULL THEN EXISTS (
           SELECT 1 FROM events e WHERE e.user_id = w.user_id AND e.event_type = w.event_code
             AND e.occurred_at < w.assigned_at AND e.recorded_at <= %(as_of)s) ELSE false END AS pre_assignment,
       EXISTS (SELECT 1 FROM experiment_assignments o JOIN experiments e ON e.id = o.experiment_id
           WHERE o.user_id = w.user_id AND e.code <> w.code AND o.assigned_at < w.observed
             AND o.recorded_at <= %(as_of)s) AS overlaps
FROM windows w
LEFT JOIN LATERAL (
    SELECT (count(*) FILTER (WHERE e.event_type = w.event_code) > 0)::int AS target,
           (count(*) FILTER (WHERE e.event_type = 'project_created') > 0)::int AS activated,
           (count(*) FILTER (WHERE t.counts_as_activity AND w.horizon >= 2
            AND e.occurred_at >= w.deadline - interval '1 day') > 0)::int AS retained,
           count(*) FILTER (WHERE e.event_type = 'task_created') AS tasks,
           (count(*) FILTER (WHERE e.event_type = 'payment_failed') > 0)::int AS payment_failure
    FROM events e JOIN event_types t ON t.code = e.event_type
    WHERE w.mature AND NOT w.signup AND e.user_id = w.user_id
      AND (%(detailed)s OR e.event_type = w.event_code)
      AND e.occurred_at >= w.assigned_at AND e.occurred_at < w.deadline AND e.recorded_at <= %(as_of)s
) ev ON w.mature AND NOT w.signup
LEFT JOIN LATERAL (
    SELECT count(*) AS visits,
           avg(extract(epoch FROM least(s.ended_at, w.deadline) - s.started_at)) AS duration_seconds
    FROM sessions s WHERE w.mature AND NOT w.signup AND %(detailed)s AND s.user_id = w.user_id
      AND s.started_at >= w.assigned_at AND s.started_at < w.deadline AND s.recorded_at <= %(as_of)s
) session ON w.mature AND NOT w.signup
LEFT JOIN LATERAL (
    SELECT (count(*) FILTER (WHERE p.kind = 'charge') > 0)::int AS paid,
           ((count(*) FILTER (WHERE p.kind = 'charge') > 0) AND NOT EXISTS (
               SELECT 1 FROM payments old WHERE old.subscription_id = s.id AND old.kind = 'charge'
                 AND old.occurred_at < w.assigned_at AND old.recorded_at <= %(as_of)s))::int AS first_paid,
           coalesce(sum(CASE WHEN p.kind = 'charge' THEN p.amount ELSE -p.amount END)
                    FILTER (WHERE p.currency = 'USD'), 0) AS revenue
    FROM subscriptions s LEFT JOIN payments p ON p.subscription_id = s.id
        AND p.occurred_at >= w.assigned_at AND p.occurred_at < w.deadline AND p.recorded_at <= %(as_of)s
        AND (p.refund_of_id IS NULL OR EXISTS (
            SELECT 1 FROM payments original WHERE original.id = p.refund_of_id AND original.recorded_at <= %(as_of)s))
    WHERE w.mature AND NOT w.signup AND (w.primary_metric = 'payment' OR %(detailed)s)
      AND s.user_id = w.user_id AND s.recorded_at <= %(as_of)s
    GROUP BY s.id
) cash ON w.mature AND NOT w.signup
