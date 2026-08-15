-- =====================================================================
--  Тендерная площадка — схема БД (PostgreSQL 16+)
--
--  Единственный источник правды для структуры БД.
--  Базовая миграция Alembic (migrations/versions/0001_baseline.py)
--  выполняет ровно этот файл, поэтому схема и код не могут разъехаться.
--
--  Соглашения:
--    * идентификаторы          — BIGINT GENERATED ALWAYS AS IDENTITY
--    * деньги                  — NUMERIC(18, 2), никогда не float
--    * время                   — TIMESTAMPTZ, все метки в UTC
--    * инварианты              — CHECK на уровне БД, а не только в коде
--    * имена ограничений       — заданы явно, чтобы миграции были читаемы
-- =====================================================================

CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- ---------------------------------------------------------------------
-- Перечисления
-- ---------------------------------------------------------------------

-- Жизненный цикл тендера (ТЗ: Черновик, Активен, Выигран, Проигран).
CREATE TYPE tender_status AS ENUM ('draft', 'active', 'won', 'lost');

-- Жизненный цикл ставки.
CREATE TYPE bid_status AS ENUM ('submitted', 'withdrawn', 'rejected', 'winner');


-- ---------------------------------------------------------------------
-- Служебное: автообновление updated_at
-- ---------------------------------------------------------------------

CREATE OR REPLACE FUNCTION set_updated_at() RETURNS trigger AS $$
BEGIN
    NEW.updated_at := now();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;


-- ---------------------------------------------------------------------
-- 1. Компании — справочник юридических лиц.
--
--    Намеренно единый справочник для заказчиков и поставщиков: в реальных
--    госзакупках одно и то же юрлицо выступает и заказчиком, и участником.
--    Дублировать его в двух таблицах — прямой путь к рассинхрону ИНН.
-- ---------------------------------------------------------------------

CREATE TABLE companies (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    inn           VARCHAR(12)  NOT NULL,
    kpp           VARCHAR(9),
    name          TEXT         NOT NULL,
    region_code   SMALLINT,
    is_customer   BOOLEAN      NOT NULL DEFAULT FALSE,
    created_at    TIMESTAMPTZ  NOT NULL DEFAULT now(),
    updated_at    TIMESTAMPTZ  NOT NULL DEFAULT now(),

    CONSTRAINT uq_companies_inn      UNIQUE (inn),
    -- ИНН: 10 знаков у юрлица, 12 — у ИП.
    CONSTRAINT ck_companies_inn      CHECK (inn ~ '^([0-9]{10}|[0-9]{12})$'),
    CONSTRAINT ck_companies_kpp      CHECK (kpp IS NULL OR kpp ~ '^[0-9]{9}$'),
    CONSTRAINT ck_companies_name     CHECK (length(btrim(name)) > 0),
    CONSTRAINT ck_companies_region   CHECK (region_code IS NULL OR region_code BETWEEN 1 AND 99)
);

CREATE TRIGGER trg_companies_updated_at
    BEFORE UPDATE ON companies
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

-- Поиск заказчика по части наименования — типовой сценарий UI.
-- Триграммный GIN обслуживает ILIKE '%...%', который btree не умеет.
CREATE INDEX ix_companies_name_trgm ON companies USING gin (name gin_trgm_ops);

-- Список заказчиков — небольшое подмножество таблицы, отсюда частичный индекс.
CREATE INDEX ix_companies_customers ON companies (id) WHERE is_customer;


-- ---------------------------------------------------------------------
-- 2. Исполнители — профиль компании в роли поставщика.
--
--    Отдельная таблица, а не флаг в companies: у роли поставщика есть
--    собственные атрибуты (рейтинг, СМП, РНП), которые к заказчику
--    неприменимы. Связь 1:1 с companies закреплена UNIQUE (company_id).
-- ---------------------------------------------------------------------

CREATE TABLE contractors (
    id             BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    company_id     BIGINT       NOT NULL,
    rating         NUMERIC(3, 2),
    specialization TEXT,
    is_smb         BOOLEAN      NOT NULL DEFAULT FALSE,  -- субъект малого предпринимательства
    in_rnp         BOOLEAN      NOT NULL DEFAULT FALSE,  -- реестр недобросовестных поставщиков
    created_at     TIMESTAMPTZ  NOT NULL DEFAULT now(),
    updated_at     TIMESTAMPTZ  NOT NULL DEFAULT now(),

    CONSTRAINT fk_contractors_company
        FOREIGN KEY (company_id) REFERENCES companies (id) ON DELETE CASCADE,
    CONSTRAINT uq_contractors_company UNIQUE (company_id),
    CONSTRAINT ck_contractors_rating  CHECK (rating IS NULL OR rating BETWEEN 0 AND 5)
);

CREATE TRIGGER trg_contractors_updated_at
    BEFORE UPDATE ON contractors
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

-- Подбор добросовестных исполнителей по рейтингу — частичный индекс
-- отсекает компании из РНП прямо на уровне доступа к данным.
CREATE INDEX ix_contractors_rating ON contractors (rating DESC) WHERE NOT in_rnp;


-- ---------------------------------------------------------------------
-- 3. Тендеры.
--
--    status — денормализованный «текущий статус». Полная история лежит
--    в tender_status_history; здесь она кэширована ради того, чтобы
--    фильтр «покажи активные» не превращался в оконный запрос по истории.
--    Согласованность двух представлений обеспечивает сервисный слой,
--    работающий в одной транзакции.
-- ---------------------------------------------------------------------

CREATE TABLE tenders (
    id                   BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    external_id          VARCHAR(64),                    -- номер извещения в ЕИС
    customer_company_id  BIGINT         NOT NULL,
    title                TEXT           NOT NULL,
    description          TEXT,
    status               tender_status  NOT NULL DEFAULT 'draft',
    start_price          NUMERIC(18, 2) NOT NULL,
    currency             CHAR(3)        NOT NULL DEFAULT 'RUB',
    published_at         TIMESTAMPTZ,
    bids_close_at        TIMESTAMPTZ,
    closed_at            TIMESTAMPTZ,                    -- переход в терминальный статус
    winner_contractor_id BIGINT,
    created_at           TIMESTAMPTZ    NOT NULL DEFAULT now(),
    updated_at           TIMESTAMPTZ    NOT NULL DEFAULT now(),

    CONSTRAINT fk_tenders_customer
        FOREIGN KEY (customer_company_id) REFERENCES companies (id) ON DELETE RESTRICT,
    CONSTRAINT fk_tenders_winner
        FOREIGN KEY (winner_contractor_id) REFERENCES contractors (id) ON DELETE RESTRICT,

    CONSTRAINT uq_tenders_external_id UNIQUE (external_id),
    CONSTRAINT ck_tenders_title       CHECK (length(btrim(title)) > 0),
    CONSTRAINT ck_tenders_price       CHECK (start_price > 0),
    CONSTRAINT ck_tenders_currency    CHECK (currency ~ '^[A-Z]{3}$'),
    CONSTRAINT ck_tenders_window      CHECK (bids_close_at IS NULL
                                             OR published_at IS NULL
                                             OR bids_close_at > published_at),

    -- Терминальный статус и closed_at существуют только вместе.
    CONSTRAINT ck_tenders_closed_at   CHECK ((status IN ('won', 'lost')) = (closed_at IS NOT NULL)),
    -- Победитель есть тогда и только тогда, когда тендер выигран.
    CONSTRAINT ck_tenders_winner      CHECK ((status = 'won') = (winner_contractor_id IS NOT NULL))
);

CREATE TRIGGER trg_tenders_updated_at
    BEFORE UPDATE ON tenders
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

-- Лента тендеров заказчика, свежие сверху.
CREATE INDEX ix_tenders_customer_published
    ON tenders (customer_company_id, published_at DESC NULLS LAST);

-- «Что сейчас торгуется» — самый горячий запрос сервиса. Активных тендеров
-- в разы меньше, чем закрытых, поэтому индекс частичный: он меньше,
-- дольше живёт в shared_buffers и не растёт вместе с архивом.
CREATE INDEX ix_tenders_active_close ON tenders (bids_close_at) WHERE status = 'active';

-- Покрывающий индекс под аналитику «выигранное за период»: планировщик
-- берёт сумму и победителя из INCLUDE, не заглядывая в heap (Index Only Scan).
CREATE INDEX ix_tenders_won_closed
    ON tenders (closed_at DESC) INCLUDE (winner_contractor_id, start_price)
    WHERE status = 'won';

CREATE INDEX ix_tenders_winner ON tenders (winner_contractor_id)
    WHERE winner_contractor_id IS NOT NULL;

-- Полнотекстовый поиск по названию тендера.
-- Без этого индекса ILIKE '%...%' вырождается в seq scan по всей таблице.
-- pg_trgm уже загружен в начале файла.
CREATE INDEX ix_tenders_title_trgm ON tenders USING gin (title gin_trgm_ops);


-- ---------------------------------------------------------------------
-- 4. Лоты — предмет закупки внутри тендера.
-- ---------------------------------------------------------------------

CREATE TABLE lots (
    id                BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tender_id         BIGINT         NOT NULL,
    lot_number        INTEGER        NOT NULL,
    title             TEXT           NOT NULL,
    okpd2_code        VARCHAR(20),
    quantity          NUMERIC(14, 3) NOT NULL DEFAULT 1,
    start_price       NUMERIC(18, 2) NOT NULL,
    delivery_deadline DATE,
    created_at        TIMESTAMPTZ    NOT NULL DEFAULT now(),

    CONSTRAINT fk_lots_tender
        FOREIGN KEY (tender_id) REFERENCES tenders (id) ON DELETE CASCADE,
    CONSTRAINT uq_lots_number    UNIQUE (tender_id, lot_number),
    CONSTRAINT ck_lots_number    CHECK (lot_number > 0),
    CONSTRAINT ck_lots_price     CHECK (start_price > 0),
    CONSTRAINT ck_lots_quantity  CHECK (quantity > 0)
);

-- FK-индекс: без него DELETE тендера уходит в seq scan по лотам,
-- а JOIN lots ON tender_id — в hash join по всей таблице.
CREATE INDEX ix_lots_tender ON lots (tender_id);
CREATE INDEX ix_lots_okpd2  ON lots (okpd2_code) WHERE okpd2_code IS NOT NULL;


-- ---------------------------------------------------------------------
-- 5. Ставки.
--
--    Одна компания может подавать несколько ставок по одному лоту
--    (переторжка), поэтому UNIQUE (lot_id, contractor_id) не ставим.
--    Зато частичный уникальный индекс гарантирует, что победитель
--    у лота ровно один — это инвариант, который нельзя доверять коду.
-- ---------------------------------------------------------------------

CREATE TABLE bids (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    lot_id        BIGINT         NOT NULL,
    contractor_id BIGINT         NOT NULL,
    amount        NUMERIC(18, 2) NOT NULL,
    status        bid_status     NOT NULL DEFAULT 'submitted',
    comment       TEXT,
    submitted_at  TIMESTAMPTZ    NOT NULL DEFAULT now(),

    CONSTRAINT fk_bids_lot
        FOREIGN KEY (lot_id) REFERENCES lots (id) ON DELETE CASCADE,
    CONSTRAINT fk_bids_contractor
        FOREIGN KEY (contractor_id) REFERENCES contractors (id) ON DELETE RESTRICT,
    CONSTRAINT ck_bids_amount CHECK (amount > 0)
);

-- Ровно один победитель на лот.
CREATE UNIQUE INDEX uq_bids_single_winner ON bids (lot_id) WHERE status = 'winner';

-- «Лучшее предложение по лоту» — индекс отдаёт минимум без сортировки.
CREATE INDEX ix_bids_lot_amount ON bids (lot_id, amount) WHERE status <> 'withdrawn';

-- История участия конкретного исполнителя.
CREATE INDEX ix_bids_contractor ON bids (contractor_id, submitted_at DESC);


-- ---------------------------------------------------------------------
-- 6. История статусов тендера (задание 6: кто, когда и почему изменил).
--
--    Append-only журнал. UPDATE/DELETE закрыты правилами ниже —
--    аудит, который можно молча отредактировать, аудитом не является.
-- ---------------------------------------------------------------------

CREATE TABLE tender_status_history (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tender_id   BIGINT        NOT NULL,
    from_status tender_status,                       -- NULL = создание тендера
    to_status   tender_status NOT NULL,
    changed_by  TEXT          NOT NULL,
    reason      TEXT,
    changed_at  TIMESTAMPTZ   NOT NULL DEFAULT now(),

    CONSTRAINT fk_history_tender
        FOREIGN KEY (tender_id) REFERENCES tenders (id) ON DELETE CASCADE,
    CONSTRAINT ck_history_transition CHECK (from_status IS DISTINCT FROM to_status),
    CONSTRAINT ck_history_actor      CHECK (length(btrim(changed_by)) > 0)
);

-- Лента истории одного тендера, свежие сверху.
CREATE INDEX ix_history_tender_time ON tender_status_history (tender_id, changed_at DESC);

-- Аналитика длительности этапов бежит по to_status + времени.
CREATE INDEX ix_history_status_time ON tender_status_history (to_status, changed_at);

-- Запись создания ровно одна на тендер.
CREATE UNIQUE INDEX uq_history_creation
    ON tender_status_history (tender_id) WHERE from_status IS NULL;

-- Журнал только на дозапись: правку задним числом запрещаем в БД.
-- DELETE намеренно не блокируем триггером — иначе сломается ON DELETE CASCADE
-- с tenders; удаление закрыто грантами (см. sql/04_roles.sql).
CREATE OR REPLACE FUNCTION forbid_history_update() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'tender_status_history is append-only (attempt to update id=%)', OLD.id
        USING ERRCODE = 'restrict_violation';
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_history_immutable
    BEFORE UPDATE ON tender_status_history
    FOR EACH ROW EXECUTE FUNCTION forbid_history_update();


-- ---------------------------------------------------------------------
-- Представление: текущая конкуренция по лотам. Используется аналитикой
-- и ручкой /analytics, чтобы не дублировать логику агрегации в двух местах.
-- ---------------------------------------------------------------------

CREATE VIEW v_lot_competition AS
SELECT
    l.id                                   AS lot_id,
    l.tender_id,
    l.start_price,
    count(DISTINCT b.contractor_id)        AS bidders,
    min(b.amount)                          AS best_amount,
    max(b.amount) FILTER (WHERE b.status = 'winner') AS winning_amount
FROM lots l
LEFT JOIN bids b ON b.lot_id = l.id AND b.status <> 'withdrawn'
GROUP BY l.id;
