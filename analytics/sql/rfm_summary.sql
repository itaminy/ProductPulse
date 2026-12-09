SELECT segment, r_score, f_score, m_score, count(*) AS users, sum(monetary) AS monetary,
       CASE grouping(segment, r_score, f_score, m_score)
           WHEN 7 THEN 'segment' WHEN 9 THEN 'heatmap' WHEN 11 THEN 'recency'
           WHEN 13 THEN 'frequency' WHEN 14 THEN 'monetary' ELSE 'score' END AS grain,
       sum(monetary) / nullif(sum(sum(monetary)) OVER (PARTITION BY grouping(segment, r_score, f_score, m_score)), 0) AS cash_share,
       avg(frequency) AS average_frequency, avg(monetary) AS average_monetary
FROM scored_rfm
WHERE %(rfm_segment)s::text IS NULL OR segment = %(rfm_segment)s
GROUP BY GROUPING SETS ((segment), (segment, r_score, f_score, m_score),
    (r_score, f_score), (r_score), (f_score), (m_score))
ORDER BY grain, segment, r_score, f_score, m_score
