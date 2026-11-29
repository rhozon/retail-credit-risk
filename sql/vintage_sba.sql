-- Vintage curves of SBA 7(a) term loans: cumulative share charged off, and cumulative loss over the
-- original amount, by fiscal year of approval and months on book. A vintage enters an age only with the
-- loans observable to that age (approved at least that many months before the file's as-of date).
WITH loans AS (
    SELECT fy, gross, co_amount,
           CASE WHEN status = 'CHGOFF' AND co_date IS NOT NULL THEN date_diff('month', approval, co_date) END AS m_co,
           date_diff('month', approval, "asof") AS m_obs
    FROM read_parquet('{sba}')
    WHERE revolver = 0 AND term >= 12 AND gross >= 5000
),
grid AS (SELECT unnest(range(6, 241, 6)) AS mob)
SELECT fy,
       mob,
       COUNT(*) AS n_seen,
       AVG(CASE WHEN m_co <= mob THEN 1.0 ELSE 0.0 END) AS cum_co_count,
       SUM(CASE WHEN m_co <= mob THEN co_amount ELSE 0 END) / SUM(gross) AS cum_loss_rate
FROM loans CROSS JOIN grid
WHERE m_obs >= mob
GROUP BY fy, mob
ORDER BY fy, mob;
