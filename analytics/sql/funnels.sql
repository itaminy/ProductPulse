, spec AS (
    SELECT %(steps)s::text[] AS steps, %(funnel_mode)s::text AS mode,
           make_interval(hours => %(window_hours)s::integer) AS window
), charge_actions AS (
    SELECT s.user_id, p.occurred_at, p.provider, p.external_id,
           row_number() OVER (PARTITION BY s.user_id ORDER BY p.occurred_at, p.provider, p.external_id) AS number
    FROM payments p JOIN subscriptions s ON s.id = p.subscription_id
    JOIN population u ON u.id = s.user_id CROSS JOIN bounds b CROSS JOIN spec f
    WHERE 'successful_payment' = ANY(f.steps) AND p.kind = 'charge'
      AND p.occurred_at >= u.registered_at AND p.occurred_at < b.observed
      AND p.recorded_at <= b.as_of AND s.recorded_at <= b.as_of
), actions AS (
    SELECT u.id AS user_id, u.registered_at AS at, 'registration'::text AS kind,
           0 AS source_order, ''::text AS tie
    FROM cohort_users u CROSS JOIN spec f WHERE 'registration' = ANY(f.steps)
    UNION ALL
    SELECT e.user_id, e.occurred_at, e.event_type, 1, e.external_id::text
    FROM events e JOIN population u ON u.id = e.user_id CROSS JOIN bounds b CROSS JOIN spec f
    WHERE e.event_type = ANY(f.steps)
      AND e.occurred_at >= greatest(u.registered_at, b.start_day)
      AND e.occurred_at < least(b.observed::timestamptz, b.stop_day + f.window)
      AND e.recorded_at <= b.as_of
    UNION ALL
    SELECT p.user_id, p.occurred_at, 'successful_payment', 2, p.provider || ':' || p.external_id
    FROM charge_actions p CROSS JOIN bounds b CROSS JOIN spec f
    WHERE p.occurred_at >= b.start_day
      AND p.occurred_at < least(b.observed::timestamptz, b.stop_day + f.window)
      AND (NOT %(first_payment_only)s::boolean OR p.number = 1)
), streams AS MATERIALIZED (
    SELECT user_id, array_agg(at ORDER BY at, source_order, tie) AS times,
           array_agg(kind ORDER BY at, source_order, tie) AS kinds
    FROM actions GROUP BY user_id
), entrances AS MATERIALIZED (
    SELECT s.*, first_step.position,
           s.times[first_step.position] + f.window <= b.observed AS mature,
           s.times[first_step.position] + f.window AS deadline
    FROM streams s CROSS JOIN bounds b CROSS JOIN spec f
    CROSS JOIN LATERAL (
        SELECT min(i) AS position FROM generate_subscripts(s.kinds, 1) i
        WHERE s.kinds[i] = f.steps[1] AND s.times[i] >= b.start_day AND s.times[i] < b.stop_day
    ) first_step
    WHERE first_step.position IS NOT NULL
), chain AS (
    SELECT e.user_id, e.position, 1 AS step FROM entrances e CROSS JOIN spec f
    WHERE e.mature AND f.mode = 'strict'
    UNION ALL
    SELECT c.user_id, next_step.position, c.step + 1
    FROM chain c JOIN entrances e USING (user_id) CROSS JOIN spec f
    CROSS JOIN LATERAL (
        SELECT min(i) AS position FROM generate_subscripts(e.kinds, 1) i
        WHERE i > c.position AND e.kinds[i] = f.steps[c.step + 1] AND e.times[i] < e.deadline
    ) next_step
    WHERE c.step < cardinality(f.steps) AND next_step.position IS NOT NULL
), matches AS MATERIALIZED (
    SELECT c.user_id, c.step, e.times[c.position] AS at
    FROM chain c JOIN entrances e USING (user_id)
    UNION ALL
    SELECT e.user_id, j, e.times[found.position]
    FROM entrances e CROSS JOIN spec f CROSS JOIN LATERAL generate_subscripts(f.steps, 1) j
    CROSS JOIN LATERAL (
        SELECT min(i) AS position FROM generate_subscripts(e.kinds, 1) i
        WHERE (j = 1 AND i = e.position)
           OR (j > 1 AND i > e.position AND e.kinds[i] = f.steps[j] AND e.times[i] < e.deadline)
    ) found
    WHERE e.mature AND f.mode = 'independent' AND found.position IS NOT NULL
), denominators AS (
    SELECT count(*) AS entrants, count(*) FILTER (WHERE mature) AS mature FROM entrances
), counts AS (
    SELECT m.step, count(*) AS users, count(p.user_id) AS overlap,
           avg(extract(epoch FROM m.at - p.at)) FILTER (WHERE m.at >= p.at) AS mean_seconds,
           (percentile_cont(.5) WITHIN GROUP (ORDER BY extract(epoch FROM m.at - p.at))
              FILTER (WHERE m.at >= p.at))::numeric AS median_seconds
    FROM matches m LEFT JOIN matches p ON p.user_id = m.user_id AND p.step = m.step - 1
    GROUP BY m.step
)
SELECT j AS step, f.steps[j] AS stage, coalesce(c.users, 0) AS users,
       d.entrants, d.entrants - d.mature AS censored_entrants, b.complete_range AS entrance_period_complete,
       coalesce(c.overlap, 0)::numeric / nullif(p.users, 0) AS adjacent_conversion,
       coalesce(c.users, 0)::numeric / nullif(d.mature, 0) AS overall_conversion,
       CASE WHEN j > 1 THEN coalesce(p.users, 0) - coalesce(c.overlap, 0) END AS lost_users,
       1 - coalesce(c.overlap, 0)::numeric / nullif(p.users, 0) AS loss_rate,
       c.mean_seconds AS mean_transition_seconds, c.median_seconds AS median_transition_seconds
FROM spec f CROSS JOIN denominators d CROSS JOIN bounds b CROSS JOIN LATERAL generate_subscripts(f.steps, 1) j
LEFT JOIN counts c ON c.step = j
LEFT JOIN counts p ON p.step = j - 1
ORDER BY j
