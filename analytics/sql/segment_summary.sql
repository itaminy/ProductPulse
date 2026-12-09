SELECT behavior, count(*) AS users, count(*) / nullif(sum(count(*)) OVER (), 0) AS share,
       count(*) FILTER (WHERE paying) AS paying_users,
       count(inactive_next_30) AS followup_users,
       CASE WHEN count(inactive_next_30) > 0 THEN count(*) FILTER (WHERE inactive_next_30) END AS no_activity_next_30,
       count(*) FILTER (WHERE inactive_next_30)::numeric / nullif(count(inactive_next_30), 0) AS no_activity_rate_30
FROM segments GROUP BY behavior ORDER BY behavior
