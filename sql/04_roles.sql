-- =====================================================================
--  Права приложения.
--
--  Сервис ходит в БД под ролью app_service, а не под владельцем схемы.
--  Смысл: журнал аудита должен быть недоступен на UPDATE/DELETE даже
--  при ошибке в коде или SQL-инъекции — привилегии надёжнее ревью.
--
--  Выполняется владельцем БД после 01_schema.sql. В docker-compose
--  подключается опционально (см. README, раздел «Роли»).
-- =====================================================================

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_service') THEN
        CREATE ROLE app_service LOGIN PASSWORD 'change_me_in_production';
    END IF;
END
$$;

GRANT USAGE ON SCHEMA public TO app_service;

GRANT SELECT, INSERT, UPDATE, DELETE
    ON companies, contractors, tenders, lots, bids
    TO app_service;

-- Журнал — только чтение и дозапись.
GRANT SELECT, INSERT ON tender_status_history TO app_service;
REVOKE UPDATE, DELETE ON tender_status_history FROM app_service;

GRANT SELECT ON v_lot_competition TO app_service;

-- Последовательности identity-колонок.
GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO app_service;

ALTER DEFAULT PRIVILEGES IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO app_service;
