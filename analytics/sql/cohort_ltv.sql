, members AS MATERIALIZED (
    SELECT u.id, u.registered_at, date_trunc('month', u.reg_day)::date AS month,
           coalesce(c.code, 'unattributed') AS channel
    FROM cohort_users u CROSS JOIN bounds b LEFT JOIN acquisition_channels c ON c.id = u.acquisition_channel_id
    WHERE %(maturity_floor)s = 0 OR u.reg_day < b.observed - %(maturity_floor)s::integer
), normalized AS MATERIALIZED (
    SELECT m.id, m.registered_at, CASE WHEN %(ltv_group)s::text IN ('month','monthly_channel') THEN m.month END AS month,
           CASE WHEN %(ltv_group)s::text IN ('channel','monthly_channel') THEN m.channel ELSE 'all' END AS channel
    FROM members m
), groups AS (
    SELECT month, channel, count(*) AS registrations, max(registered_at) AS latest
    FROM normalized GROUP BY month, channel
), spend AS (
    SELECT CASE WHEN %(ltv_group)s::text IN ('month','monthly_channel') THEN date_trunc('month', s.spend_date)::date END AS month,
           CASE WHEN %(ltv_group)s::text IN ('channel','monthly_channel') THEN c.code ELSE 'all' END AS channel,
           sum(s.amount) AS marketing_spend
    FROM marketing_spend s JOIN acquisition_channels c ON c.id = s.acquisition_channel_id CROSS JOIN bounds b
    WHERE s.spend_date >= b.start_day AND s.spend_date < least(b.stop_day, b.observed)
      AND (%(maturity_floor)s = 0 OR s.spend_date < b.observed - %(maturity_floor)s::integer)
      AND s.recorded_at <= b.as_of AND s.currency = b.currency AND b.country IS NULL
      AND (b.channel IS NULL OR b.channel = c.code)
    GROUP BY 1, 2
), cohort_cash AS MATERIALIZED (
    SELECT m.month, m.channel, m.registered_at, c.*,
           floor(extract(epoch FROM c.occurred_at - m.registered_at) / 86400)::integer + 1 AS elapsed_day
    FROM cash_entries c JOIN normalized m ON m.id = c.user_id
    WHERE c.occurred_at < m.registered_at + greatest(365, %(horizon)s::integer) * interval '1 day'
), daily AS (
    SELECT month, channel, elapsed_day,
           sum(CASE WHEN kind = 'charge' THEN amount ELSE -amount END) AS net
    FROM cohort_cash GROUP BY month, channel, elapsed_day
), cumulative AS (
    SELECT d.*, sum(net) OVER (PARTITION BY month, channel ORDER BY elapsed_day) AS total
    FROM daily d
), payers AS (
    SELECT c.month, c.channel, count(DISTINCT c.user_id) AS qualifying
    FROM cohort_cash c LEFT JOIN (
        SELECT refund_of_id, sum(amount) AS total FROM cohort_cash
        WHERE kind = 'refund' AND elapsed_day <= %(horizon)s GROUP BY refund_of_id
    ) r ON r.refund_of_id = c.id
    WHERE c.kind = 'charge' AND c.elapsed_day <= %(horizon)s AND c.amount > coalesce(r.total, 0)
    GROUP BY c.month, c.channel
), horizons AS (
    SELECT unnest(CASE WHEN %(ltv_group)s::text = 'monthly_channel' THEN ARRAY[%(horizon)s::integer]
                      ELSE ARRAY[30,60,90,180,365] END) AS horizon_days
), eligible AS (
    SELECT g.*, b.currency, h.horizon_days, s.marketing_spend, coalesce(p.qualifying, 0) AS qualifying,
           b.complete_range AND g.latest + greatest(h.horizon_days, %(maturity_floor)s) * interval '1 day' <= b.observed AS mature
    FROM groups g CROSS JOIN bounds b CROSS JOIN horizons h
    LEFT JOIN spend s ON s.month IS NOT DISTINCT FROM g.month AND s.channel = g.channel
    LEFT JOIN payers p ON p.month IS NOT DISTINCT FROM g.month AND p.channel = g.channel
)
SELECT e.month, e.channel, e.currency, e.horizon_days, e.registrations, e.mature,
       CASE WHEN e.mature THEN coalesce(stat.net_cash, 0) END AS net_cash,
       CASE WHEN e.mature THEN coalesce(stat.net_cash, 0) / nullif(e.registrations, 0) END AS observed_ltv,
       CASE WHEN e.mature THEN e.marketing_spend END AS marketing_spend,
       CASE WHEN e.mature AND %(ltv_group)s::text = 'monthly_channel'
            THEN e.marketing_spend / nullif(e.qualifying, 0) END AS cac,
       CASE WHEN e.mature AND e.marketing_spend > 0 THEN stat.coverage_day END AS coverage_day,
       CASE WHEN NOT e.mature THEN 'incomplete'
            WHEN e.marketing_spend IS NULL THEN 'spend_unavailable'
            WHEN e.marketing_spend = 0 THEN 'no_cost'
            WHEN stat.coverage_day IS NULL THEN 'not_covered'
            ELSE 'covered' END AS coverage_status
FROM eligible e LEFT JOIN LATERAL (
    SELECT sum(d.net) AS net_cash,
           min(d.elapsed_day) FILTER (WHERE d.total >= e.marketing_spend) AS coverage_day
    FROM cumulative d WHERE d.month IS NOT DISTINCT FROM e.month AND d.channel = e.channel
      AND d.elapsed_day <= e.horizon_days
) stat ON true
ORDER BY e.month, e.channel, e.horizon_days
