# syntax=docker/dockerfile:1.7

# =====================================================================
#  Многостадийная сборка.
#
#  Стадия builder ставит зависимости и компилирует всё, что требует
#  компилятора; в финальный образ переезжает только готовый virtualenv.
#  Итог: в рантайме нет ни gcc, ни заголовков, ни кэша pip — меньше вес
#  и меньше поверхность атаки.
# =====================================================================

# ---------------------------------------------------------------------
FROM python:3.12-slim AS builder

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONDONTWRITEBYTECODE=1

RUN apt-get update \
    && apt-get install --no-install-recommends -y build-essential \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /build
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Сначала только метаданные проекта: слой с зависимостями пересобирается
# лишь при изменении pyproject.toml, а не при каждой правке кода.
COPY pyproject.toml README.md LICENSE ./

# Ставим проект ради разрешения зависимостей, после чего сам проект
# удаляем: в venv остаются только сторонние пакеты. Иначе пустышка
# app/, созданная на этом шаге, попала бы в site-packages и перекрыла
# настоящий код, который в рантайме лежит исходниками в /app.
RUN mkdir -p app && touch app/__init__.py \
    && pip install --no-cache-dir . \
    && pip uninstall --yes tender-tracker

# ---------------------------------------------------------------------
FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONPATH=/app

# curl нужен для HEALTHCHECK; ставим до понижения привилегий.
RUN apt-get update \
    && apt-get install --no-install-recommends -y curl \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 appuser

COPY --from=builder /opt/venv /opt/venv

WORKDIR /app
COPY --chown=appuser:appuser app ./app
COPY --chown=appuser:appuser migrations ./migrations
COPY --chown=appuser:appuser sql ./sql
COPY --chown=appuser:appuser alembic.ini pyproject.toml README.md LICENSE ./

# Процесс не должен работать от root: при компрометации приложения
# это разница между «читает свои файлы» и «делает в контейнере всё».
USER appuser

EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=3s --start-period=20s --retries=3 \
    CMD curl -fsS http://localhost:8000/health/live || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "2"]
