, paid_at_close AS (
    SELECT DISTINCT ON (h.user_id) h.user_id, h.paid, h.mrr
    FROM paid_history h CROSS JOIN bounds b WHERE h.effective_at < b.stop_day
    ORDER BY h.user_id, h.effective_at DESC, h.source_sequence DESC
), recurring AS (
    SELECT count(*) FILTER (WHERE paid) AS paying, coalesce(sum(mrr), 0) AS mrr
    FROM paid_at_close
)
SELECT b.coverage_start, b.observed, b.complete_range AS complete,
       (SELECT count(*) FROM population u WHERE u.reg_day < b.stop_day) AS users,
       r.paying, r.mrr, r.mrr * 12 AS arr
FROM bounds b CROSS JOIN recurring r
