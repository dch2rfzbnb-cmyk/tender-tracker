-- =====================================================================
--  Демонстрационные данные.
--
--  Детерминированы: setseed() фиксирует генератор, поэтому один и тот же
--  прогон даёт одинаковый датасет — планы EXPLAIN сравнимы между запусками.
--  Данные подобраны так, чтобы аналитические запросы возвращали
--  непустой и осмысленный результат.
-- =====================================================================

--  Объём датасета настраивается:
--      psql -f sql/02_seed.sql                    -- 300 тендеров (демо)
--      psql -v tenders=50000 -f sql/02_seed.sql   -- объём, на котором
--                                                    планировщик реально
--                                                    выбирает индексы
\if :{?tenders}
\else
    \set tenders 300
\endif

SELECT setseed(0.4242);

-- ---------------------------------------------------------------------
-- Компании. Число масштабируется вместе с числом тендеров, чтобы на
-- больших объёмах селективность заказчика оставалась реалистичной.
-- При :tenders = 300 получается ровно 12 заказчиков и 28 исполнителей.
-- ---------------------------------------------------------------------
INSERT INTO companies (inn, kpp, name, region_code, is_customer)
SELECT
    lpad((7700000000 + g)::text, 10, '0'),
    lpad((770100000 + g)::text, 9, '0'),
    (ARRAY['ГБУ', 'ООО', 'АО', 'МУП', 'ФГУП'])[1 + (g % 5)]
        || ' «'
        || (ARRAY['Стройсервис', 'ИнфоТех', 'МедСнаб', 'ТрансЛогистик', 'ЭнергоМонтаж',
                  'АльфаПроект', 'ГеоДата', 'СпецРемонт', 'ЦифроваяСреда', 'ПромОборудование',
                  'СервисПлюс', 'РегионСтрой'])[1 + (g % 12)]
        || '-' || g || '»',
    1 + (g % 89),
    g <= GREATEST(12, :tenders / 500)
FROM generate_series(1, GREATEST(40, :tenders / 100)) AS g;

-- ---------------------------------------------------------------------
-- Исполнители
-- ---------------------------------------------------------------------
INSERT INTO contractors (company_id, rating, specialization, is_smb, in_rnp)
SELECT
    c.id,
    round((2.0 + random() * 3.0)::numeric, 2),
    (ARRAY['СМР', 'Поставка оборудования', 'ИТ-услуги', 'Проектирование',
           'Клининг', 'Транспортные услуги'])[1 + (c.id % 6)],
    c.id % 3 = 0,
    c.id % 17 = 0
FROM companies c
WHERE NOT c.is_customer;

-- ---------------------------------------------------------------------
-- Тендеры: :tenders штук за последние ~13 месяцев.
-- Инварианты (closed_at и winner только у терминальных статусов)
-- соблюдаются на уровне генерации, а проверяются CHECK-ами схемы.
-- ---------------------------------------------------------------------
INSERT INTO tenders (external_id, customer_company_id, title, description, status,
                     start_price, published_at, bids_close_at, closed_at,
                     winner_contractor_id, created_at)
SELECT
    '0173200001' || lpad(g::text, 7, '0'),
    cust.a[1 + (g % array_length(cust.a, 1))],
    (ARRAY['Капитальный ремонт кровли', 'Поставка серверного оборудования',
           'Разработка информационной системы', 'Услуги по уборке помещений',
           'Благоустройство территории', 'Поставка медицинских расходных материалов',
           'Техническое обслуживание автопарка', 'Проектные работы'])[1 + (g % 8)]
        || ' (лот № ' || g || ')',
    'Закупка проводится в соответствии с 44-ФЗ. Сгенерировано для демонстрации.',
    s.status,
    round((450000 + random() * 24000000)::numeric, 2),
    CASE WHEN s.status = 'draft' THEN NULL ELSE s.published END,
    CASE WHEN s.status = 'draft' THEN NULL ELSE s.published + interval '21 days' END,
    CASE WHEN s.status IN ('won', 'lost') THEN s.closed END,
    CASE WHEN s.status = 'won'
         THEN cont.a[1 + ((g * 11) % array_length(cont.a, 1))] END,
    COALESCE(s.published, now()) - interval '5 days'
FROM generate_series(1, :tenders) AS g
CROSS JOIN LATERAL (
    SELECT
        -- смеситель (g/12 + 5g) расцепляет статус и заказчика: иначе
        -- периоды 8 и 12 совпадают и у части заказчиков не окажется
        -- ни одного выигранного тендера
        (ARRAY['draft', 'active', 'won', 'lost', 'won', 'lost', 'won', 'active'
              ])[1 + ((g / 12 + g * 5) % 8)]::tender_status        AS status,
        date_trunc('hour', now() - ((g % 390) || ' days')::interval
                              - (random() * 12 || ' hours')::interval) AS published,
        LEAST(
            now() - interval '2 hours',
            date_trunc('hour', now() - ((g % 390) || ' days')::interval
                                  + ((25 + (g % 40)) || ' days')::interval)
        )                                                          AS closed
) AS s
CROSS JOIN (SELECT array_agg(id ORDER BY id) AS a FROM companies WHERE is_customer) AS cust
CROSS JOIN (SELECT array_agg(id ORDER BY id) AS a FROM contractors) AS cont;

-- ---------------------------------------------------------------------
-- Лоты: 1–3 на тендер, суммарная НМЦ разбивается между ними
-- ---------------------------------------------------------------------
INSERT INTO lots (tender_id, lot_number, title, okpd2_code, quantity, start_price, delivery_deadline)
SELECT
    t.id,
    n,
    'Лот ' || n || ': ' || left(t.title, 40),
    (ARRAY['41.20.40', '26.20.14', '62.01.29', '81.21.10',
           '43.99.90', '32.50.13'])[1 + ((t.id + n) % 6)],
    1 + ((t.id + n) % 25),
    round((t.start_price / (1 + (t.id % 3)))::numeric, 2),
    (COALESCE(t.published_at, now()) + interval '120 days')::date
FROM tenders t
CROSS JOIN LATERAL generate_series(1, 1 + (t.id % 3)) AS n;

-- ---------------------------------------------------------------------
-- Ставки победителей (только у выигранных тендеров)
-- ---------------------------------------------------------------------
INSERT INTO bids (lot_id, contractor_id, amount, status, comment, submitted_at)
SELECT
    l.id,
    t.winner_contractor_id,
    round((l.start_price * (0.70 + random() * 0.15))::numeric, 2),
    'winner',
    'Признан победителем по итогам рассмотрения заявок',
    t.published_at + interval '2 days'
FROM lots l
JOIN tenders t ON t.id = l.tender_id
WHERE t.status = 'won';

-- ---------------------------------------------------------------------
-- Ставки прочих участников
-- ---------------------------------------------------------------------
INSERT INTO bids (lot_id, contractor_id, amount, status, submitted_at)
SELECT
    l.id,
    cont.a[1 + ((l.id * 7 + s) % array_length(cont.a, 1))],
    round((l.start_price * (0.86 + random() * 0.13))::numeric, 2),
    (CASE WHEN s % 5 = 0 THEN 'rejected'
          WHEN s % 7 = 0 THEN 'withdrawn'
          ELSE 'submitted' END)::bid_status,
    t.published_at + (s || ' days')::interval
FROM lots l
JOIN tenders t ON t.id = l.tender_id
CROSS JOIN LATERAL generate_series(1, (l.id % 5)) AS s
CROSS JOIN (SELECT array_agg(id ORDER BY id) AS a FROM contractors) AS cont
WHERE t.status <> 'draft'
  AND cont.a[1 + ((l.id * 7 + s) % array_length(cont.a, 1))]
      IS DISTINCT FROM t.winner_contractor_id;

-- ---------------------------------------------------------------------
-- История статусов: создание -> публикация -> терминальный статус
-- ---------------------------------------------------------------------
INSERT INTO tender_status_history (tender_id, from_status, to_status, changed_by, reason, changed_at)
SELECT t.id, NULL, 'draft', 'seed@tender-tracker', 'Тендер заведён в систему', t.created_at
FROM tenders t;

INSERT INTO tender_status_history (tender_id, from_status, to_status, changed_by, reason, changed_at)
SELECT t.id, 'draft', 'active',
       (ARRAY['ivanov@customer.gov', 'petrova@customer.gov', 'sidorov@customer.gov'])[1 + (t.id % 3)],
       'Извещение опубликовано в ЕИС',
       t.published_at
FROM tenders t
WHERE t.status <> 'draft';

INSERT INTO tender_status_history (tender_id, from_status, to_status, changed_by, reason, changed_at)
SELECT t.id, 'active', t.status,
       (ARRAY['ivanov@customer.gov', 'petrova@customer.gov', 'komissiya@customer.gov'])[1 + (t.id % 3)],
       CASE WHEN t.status = 'won'
            THEN 'Определён победитель, контракт заключён'
            ELSE 'Победитель не определён / контракт заключён с иным участником' END,
       t.closed_at
FROM tenders t
WHERE t.status IN ('won', 'lost');

ANALYZE;
