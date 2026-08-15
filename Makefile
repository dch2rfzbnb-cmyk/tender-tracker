.DEFAULT_GOAL := help
SHELL := /bin/bash

PSQL_ADMIN ?= postgresql://tender:tender@localhost:5432/postgres
PSQL_URL   ?= postgresql://tender:tender@localhost:5432/tender

.PHONY: help
help: ## Показать список команд
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) \
		| awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}'

# ---------------------------------------------------------------- docker

.PHONY: up
up: ## Поднять стек (app + postgres + redis) и дождаться готовности
	docker compose up -d --build --wait app
	@echo "API:     http://localhost:8000/docs"
	@echo "Health:  http://localhost:8000/health/ready"

.PHONY: down
down: ## Остановить стек и удалить тома
	docker compose down -v

.PHONY: logs
logs: ## Логи приложения
	docker compose logs -f app

.PHONY: seed
seed: ## Залить демо-данные в поднятую БД
	docker compose --profile seed run --rm seed

# ---------------------------------------------------------------- локально

.PHONY: install
install: ## Установить зависимости в текущее окружение
	pip install -e ".[dev]"

.PHONY: migrate
migrate: ## Применить миграции
	alembic upgrade head

.PHONY: run
run: ## Запустить приложение локально с автоперезагрузкой
	uvicorn app.main:app --reload

# ---------------------------------------------------------------- качество

.PHONY: fmt
fmt: ## Отформатировать код
	black .
	ruff check --fix .

.PHONY: lint
lint: ## Прогнать все проверки, которые гоняет CI
	black --check --diff .
	ruff check .
	flake8 app tests migrations
	mypy app

.PHONY: test
test: ## Прогнать тесты с покрытием
	pytest --cov=app --cov-report=term-missing

# ---------------------------------------------------------------- SQL

.PHONY: sql-schema
sql-schema: ## Создать схему в базе $(PSQL_URL) напрямую из SQL-файла
	psql -v ON_ERROR_STOP=1 "$(PSQL_URL)" -f sql/01_schema.sql

.PHONY: sql-analytics
sql-analytics: ## Выполнить аналитические запросы задания 4
	psql -v ON_ERROR_STOP=1 "$(PSQL_URL)" -f sql/03_analytics.sql

.PHONY: explain
explain: ## Снять планы запросов на большом датасете -> docs/EXPLAIN.md
	./scripts/explain.sh
