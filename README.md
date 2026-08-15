# Tender Tracker

Микросервис трекинга статусов тендеров с журналом аудита, схемой БД для
системы мониторинга госзакупок и полной инфраструктурой запуска.

Тестовое задание, выполнены три пункта, собранные в один связный проект:

| № | Задание | Где смотреть |
|---|---------|--------------|
| 6 | Микросервис трекинга статусов тендеров (FastAPI) | `app/`, `tests/` |
| 4 | Схема БД «Тендерная площадка» + аналитические запросы | `sql/`, `docs/EXPLAIN.md` |
| 9 | Docker, docker-compose (app + PostgreSQL + Redis), CI | `Dockerfile`, `docker-compose.yml`, `.github/workflows/ci.yml` |

Разбор логики решения, принятые решения и их обоснование — в
**[SOLUTION.md](SOLUTION.md)**.

---

## Быстрый старт

```bash
git clone <URL репозитория>
cd tender-tracker
cp .env.example .env

make up      # сборка образа, postgres + redis + миграции + приложение
make seed    # демо-данные (300 тендеров, ~1200 ставок)
```

Готово:

* Swagger UI — <http://localhost:8000/docs>
* OpenAPI — <http://localhost:8000/openapi.json>
* Readiness — <http://localhost:8000/health/ready>

Остановить и удалить тома: `make down`.

`make help` покажет остальные команды.

---

## Требования

* Docker 24+ с плагином Compose — для запуска стека;
* Python 3.11+ и PostgreSQL 16 — если запускать без контейнеров.

---

## Запуск без Docker

```bash
python -m venv .venv && source .venv/bin/activate
make install

createdb tender
export DATABASE_URL=postgresql+asyncpg://tender:tender@localhost:5432/tender
make migrate
psql "postgresql://tender:tender@localhost:5432/tender" -f sql/02_seed.sql

make run     # uvicorn с автоперезагрузкой
```

---

## API

Все ручки, изменяющие состояние, требуют заголовок `X-Actor` — в журнал
аудита нельзя писать событие без автора.

| Метод | Путь | Назначение |
|-------|------|------------|
| `POST` | `/api/v1/tenders` | Создать тендер (сразу в статусе «Черновик») |
| `GET` | `/api/v1/tenders` | Список с фильтрами `status`, `customer_company_id`, `search` и пагинацией |
| `GET` | `/api/v1/tenders/{id}` | Карточка тендера |
| `PATCH` | `/api/v1/tenders/{id}` | Правка карточки (статус — нельзя) |
| `POST` | `/api/v1/tenders/{id}/status` | Смена статуса с записью в журнал |
| `GET` | `/api/v1/tenders/{id}/history` | История изменений статуса |
| `GET` | `/api/v1/analytics/top-contractors` | Аналитический запрос 1 |
| `GET` | `/api/v1/analytics/customer-efficiency` | Аналитический запрос 2 |
| `GET` | `/health/live`, `/health/ready` | Liveness и readiness |

Пример полного цикла:

```bash
# создать
curl -sS -X POST http://localhost:8000/api/v1/tenders \
  -H 'Content-Type: application/json' -H 'X-Actor: ivanov@customer.gov' \
  -d '{
        "customer_company_id": 1,
        "title": "Капитальный ремонт кровли",
        "start_price": "1500000.00",
        "lots": [{"lot_number": 1, "title": "Кровельные работы", "start_price": "1500000.00"}]
      }'

# опубликовать
curl -sS -X POST http://localhost:8000/api/v1/tenders/1/status \
  -H 'Content-Type: application/json' -H 'X-Actor: ivanov@customer.gov' \
  -d '{"to_status": "active", "reason": "Извещение опубликовано в ЕИС"}'

# объявить победителя
curl -sS -X POST http://localhost:8000/api/v1/tenders/1/status \
  -H 'Content-Type: application/json' -H 'X-Actor: komissiya@customer.gov' \
  -d '{"to_status": "won", "reason": "Определён победитель", "winner_contractor_id": 1}'

# посмотреть журнал
curl -sS http://localhost:8000/api/v1/tenders/1/history
```

Недопустимый переход возвращает `409` с машиночитаемым телом:

```json
{
  "code": "invalid_status_transition",
  "message": "Переход «Черновик» → «Выигран» не разрешён",
  "details": {"from": "draft", "to": "won", "allowed": ["active"]}
}
```

---

## SQL-часть (задание 4)

```
sql/
├── 01_schema.sql                     DDL: таблицы, FK, CHECK, индексы, триггеры, представление
├── 02_seed.sql                       демо-данные, объём настраивается: -v tenders=50000
├── 03_analytics.sql                  запускалка двух аналитических запросов
├── 04_roles.sql                      роль приложения с урезанными правами
└── queries/
    ├── top_contractors.sql           запрос 1, параметризованный
    └── customer_efficiency.sql       запрос 2, параметризованный
```

```bash
make sql-analytics     # выполнить оба запроса
./scripts/explain.sh   # снять планы на 50 000 тендеров -> docs/EXPLAIN.md
```

Файлы из `sql/queries/` исполняются и из psql, и из приложения — второго
экземпляра этих запросов в проекте нет.

---

## Разработка

```bash
make fmt     # black + ruff --fix
make lint    # black --check, ruff, flake8, mypy — ровно то, что гоняет CI
make test    # pytest с покрытием
```

Тесты требуют поднятого PostgreSQL:

```bash
createdb tender_test
export TEST_DATABASE_URL=postgresql+asyncpg://tender:tender@localhost:5432/tender_test
make test
```

CI (`.github/workflows/ci.yml`) на каждый push прогоняет линтеры, тесты,
проверяет накат и откат миграций, выполняет SQL-скрипты задания 4 на чистой
базе и собирает docker-образ со smoke-тестом поднятого стека.

---

## Лицензия

[MIT](LICENSE).
