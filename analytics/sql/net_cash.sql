SELECT CASE WHEN b.complete_range THEN c.gross - c.refunds END AS net_cash
FROM bounds b CROSS JOIN cash c
