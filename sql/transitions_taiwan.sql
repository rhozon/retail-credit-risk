-- Taiwan card book: counts of monthly moves between arrears buckets, April to September 2005.
-- Buckets: 0 current (repayment status -2, -1 or 0), 1 one or two months late, 2 three months or more.
WITH s AS (
    SELECT id, [pay_6, pay_5, pay_4, pay_3, pay_2, pay_0] AS p
    FROM read_parquet('{taiwan}')
),
m AS (SELECT id, p, unnest(range(1, 6)) AS k FROM s)
SELECT CASE WHEN p[k] >= 3 THEN 2 WHEN p[k] >= 1 THEN 1 ELSE 0 END AS from_state,
       CASE WHEN p[k + 1] >= 3 THEN 2 WHEN p[k + 1] >= 1 THEN 1 ELSE 0 END AS to_state,
       COUNT(*) AS n
FROM m
GROUP BY 1, 2
ORDER BY 1, 2;
