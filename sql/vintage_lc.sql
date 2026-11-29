-- Lending Club: bad rate by quarter of issue and FICO band (every loan in the file has a final status).
SELECT CAST(date_trunc('quarter', issue) AS TIMESTAMP) AS quarter,
       CASE WHEN fico_n < 680 THEN 'below 680'
            WHEN fico_n < 720 THEN '680-719'
            WHEN fico_n < 760 THEN '720-759'
            ELSE '760 and above' END AS fico_band,
       COUNT(*) AS n,
       AVG("default") AS bad_rate
FROM read_parquet('{lc}')
GROUP BY 1, 2
ORDER BY 1, 2;
