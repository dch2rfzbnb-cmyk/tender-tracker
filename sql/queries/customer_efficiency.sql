-- Рейтинг заказчиков по эффективности закупочных процедур.
-- Параметр :since — начало анализируемого периода.

WITH params AS (
    SELECT CAST(:since AS timestamptz) AS since
),
-- Реальные точки жизненного цикла из журнала аудита.
tender_cycle AS (
    SELECT
        h.tender_id,
        min(h.changed_at) FILTER (WHERE h.to_status = 'active')            AS activated_at,
        min(h.changed_at) FILTER (WHERE h.to_status IN ('won', 'lost'))    AS closed_at
    FROM tender_status_history h
    GROUP BY h.tender_id
),
-- Конкуренция и лучшая цена в разрезе лота (переиспользуем представление).
lot_stats AS (
    SELECT lot_id, tender_id, start_price, bidders,
           COALESCE(winning_amount, best_amount) AS final_amount
    FROM v_lot_competition
),
tender_stats AS (
    SELECT
        t.id,
        t.customer_company_id,
        t.status,
        sum(ls.start_price)                                        AS start_price,
        sum(ls.final_amount)                                       AS final_amount,
        avg(ls.bidders)::numeric                                   AS avg_bidders,
        count(*) FILTER (WHERE ls.bidders <= 1)                     AS single_bidder_lots,
        count(*)                                                    AS lots_total,
        EXTRACT(EPOCH FROM (tc.closed_at - tc.activated_at)) / 86400 AS cycle_days
    FROM tenders t
    JOIN lot_stats ls    ON ls.tender_id = t.id
    LEFT JOIN tender_cycle tc ON tc.tender_id = t.id
    CROSS JOIN params p
    WHERE t.published_at >= p.since
    GROUP BY t.id, t.customer_company_id, t.status, tc.closed_at, tc.activated_at
)
SELECT
    co.name                                                             AS customer,
    co.inn,
    count(*)                                                            AS tenders_total,
    count(*) FILTER (WHERE ts.status = 'won')                           AS tenders_won,
    round(100.0 * count(*) FILTER (WHERE ts.status = 'won')
          / nullif(count(*) FILTER (WHERE ts.status IN ('won', 'lost')), 0), 1)
                                                                        AS success_rate_pct,
    sum(ts.start_price)                                                 AS total_start_price,
    round(percentile_cont(0.5) WITHIN GROUP (ORDER BY ts.cycle_days)::numeric, 1)
                                                                        AS median_cycle_days,
    round(avg(ts.avg_bidders), 2)                                       AS avg_bidders_per_lot,
    round(100.0 * avg(1 - ts.final_amount / nullif(ts.start_price, 0)), 2)
                                                                        AS avg_price_drop_pct,
    round(100.0 * sum(ts.single_bidder_lots)::numeric
          / nullif(sum(ts.lots_total), 0), 1)                           AS single_bidder_lots_pct,
    rank() OVER (ORDER BY sum(ts.start_price) DESC)                     AS rank_by_volume
FROM tender_stats ts
JOIN companies co ON co.id = ts.customer_company_id
GROUP BY co.id, co.name, co.inn
ORDER BY rank_by_volume;
