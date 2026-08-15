-- Топ-N исполнителей по сумме выигранных тендеров за период.
-- Параметры (:period_start, :period_end, :top_n) — именованные bind-параметры:
-- файл исполняется и из psql (значения подставляет \set), и из приложения
-- через SQLAlchemy text(). Единственный экземпляр запроса на весь проект.

WITH params AS (
    SELECT CAST(:period_start AS timestamptz) AS period_start,
           CAST(:period_end AS timestamptz) AS period_end
),
won_tenders AS (
    SELECT t.id, t.winner_contractor_id, t.start_price
    FROM tenders t, params p
    WHERE t.status = 'won'
      AND t.closed_at >= p.period_start
      AND t.closed_at <  p.period_end
),
contract_amounts AS (
    SELECT
        w.winner_contractor_id                AS contractor_id,
        w.id                                  AS tender_id,
        sum(b.amount)                         AS contract_amount,
        sum(l.start_price)                    AS lots_start_price
    FROM won_tenders w
    JOIN lots l ON l.tender_id = w.id
    JOIN bids b ON b.lot_id = l.id AND b.status = 'winner'
    GROUP BY w.winner_contractor_id, w.id
),
ranked AS (
    SELECT
        co.id                                             AS company_id,
        co.inn,
        co.name,
        count(*)                                          AS won_tenders,
        sum(ca.contract_amount)                           AS total_contract_amount,
        round(avg(ca.contract_amount), 2)                 AS avg_contract_amount,
        round(100.0 * (1 - sum(ca.contract_amount)
                           / nullif(sum(ca.lots_start_price), 0)), 2) AS avg_discount_pct,
        rank() OVER (ORDER BY sum(ca.contract_amount) DESC)           AS rnk
    FROM contract_amounts ca
    JOIN contractors ct ON ct.id = ca.contractor_id
    JOIN companies   co ON co.id = ct.company_id
    GROUP BY co.id, co.inn, co.name
)
SELECT company_id, inn, name, won_tenders,
       total_contract_amount, avg_contract_amount, avg_discount_pct, rnk
FROM ranked
WHERE rnk <= :top_n
ORDER BY rnk, name;
