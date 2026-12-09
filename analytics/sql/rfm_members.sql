SELECT * FROM scored_rfm
WHERE %(rfm_segment)s::text IS NULL OR segment = %(rfm_segment)s
ORDER BY user_id
