SELECT * FROM segments
WHERE %(behavior)s::text IS NULL OR behavior = %(behavior)s
ORDER BY user_id
