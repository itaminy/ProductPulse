, rfm AS (
    SELECT c.user_id, b.currency,
           b.stop_day - max(c.occurred_at::date) FILTER (WHERE c.kind = 'charge') - 1 AS recency_days,
           count(*) FILTER (WHERE c.kind = 'charge') AS frequency,
           sum(CASE WHEN c.kind = 'charge' THEN c.amount ELSE -c.amount END) AS monetary
    FROM cash_entries c CROSS JOIN bounds b
    WHERE c.occurred_at < b.stop_day AND b.stop_day <= b.observed
    GROUP BY c.user_id, b.currency, b.stop_day
    HAVING count(*) FILTER (WHERE c.kind = 'charge') > 0
), scores AS (
SELECT *,
       CASE WHEN recency_days <= 30 THEN 3 WHEN recency_days <= 90 THEN 2 ELSE 1 END AS r_score,
       CASE WHEN frequency >= 5 THEN 3 WHEN frequency >= 2 THEN 2 ELSE 1 END AS f_score,
       CASE WHEN monetary >= 100 THEN 3 WHEN monetary >= 20 THEN 2 ELSE 1 END AS m_score
FROM rfm
), scored_rfm AS (
    SELECT *, CASE
        WHEN r_score = 3 AND f_score = 3 AND m_score >= 2 THEN 'Champions'
        WHEN r_score >= 2 AND f_score = 3 THEN 'Loyal Customers'
        WHEN r_score = 3 AND f_score = 1 THEN 'New Customers'
        WHEN r_score >= 2 THEN 'Potential Loyalists'
        WHEN f_score >= 2 THEN 'At Risk'
        ELSE 'Lost Customers'
    END AS segment
    FROM scores
)
