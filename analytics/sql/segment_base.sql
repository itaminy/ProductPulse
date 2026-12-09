, user_activity AS (
    SELECT u.id AS user_id, b.stop_day - u.reg_day - 1 AS age_days,
           b.stop_day - max(a.day) FILTER (WHERE a.day < b.stop_day) - 1 AS days_since_activity,
           count(*) FILTER (WHERE a.day >= b.stop_day - 30 AND a.day < b.stop_day) AS active_days_30,
           CASE WHEN b.stop_day + 30 <= b.observed THEN
                count(*) FILTER (WHERE a.day >= b.stop_day AND a.day < b.stop_day + 30) = 0 END AS inactive_next_30
    FROM population u CROSS JOIN bounds b LEFT JOIN active_days a ON a.user_id = u.id
    WHERE u.reg_day < b.stop_day AND b.stop_day <= b.observed
    GROUP BY u.id, u.reg_day, b.stop_day, b.observed
), segment_paid AS (
    SELECT DISTINCT ON (h.user_id) h.user_id, h.paid
    FROM paid_history h CROSS JOIN bounds b WHERE h.effective_at < b.stop_day
    ORDER BY h.user_id, h.effective_at DESC, h.source_sequence DESC
), segments AS (
    SELECT u.user_id,
           CASE WHEN u.age_days < 7 THEN 'New Users'
                WHEN u.days_since_activity < 7 AND u.active_days_30 >= 8 THEN 'Power Users'
                WHEN u.days_since_activity < 7 THEN 'Active Users'
                WHEN coalesce(u.days_since_activity, u.age_days) < 14 THEN 'At Risk'
                WHEN coalesce(u.days_since_activity, u.age_days) < 30 THEN 'Dormant Users'
                ELSE 'Churned Users' END AS behavior,
           coalesce(p.paid, false) AS paying, u.age_days, u.days_since_activity,
           u.active_days_30, u.inactive_next_30
    FROM user_activity u LEFT JOIN segment_paid p USING (user_id)
)
