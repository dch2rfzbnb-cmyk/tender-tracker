#!/usr/bin/env bash
#
# Снимает планы аналитических запросов на большом датасете и складывает
# их в docs/EXPLAIN.md.
#
# Зачем большой датасет: на трёх сотнях строк планировщик всегда выберет
# seq scan — читать всю таблицу дешевле, чем ходить по индексу. Индексы
# начинают отрабатывать на объёмах, поэтому сиды масштабируются.
#
# Для каждого запроса снимается два плана:
#   * как есть — то, что реально выполнит база;
#   * с принудительно отключёнными индексными доступами — контрольный
#     замер, показывающий вклад индексов.
#
# Использование:
#   ./scripts/explain.sh [число_тендеров]

set -euo pipefail

cd "$(dirname "$0")/.."

TENDERS="${1:-50000}"
ADMIN_URL="${ADMIN_URL:-postgresql://tender:tender@localhost:5432/postgres}"
DB_NAME="${DB_NAME:-tender_explain}"
DB_URL="${DB_URL:-postgresql://tender:tender@localhost:5432/${DB_NAME}}"
OUT="docs/EXPLAIN.md"

mkdir -p docs

echo "==> Пересоздаю базу ${DB_NAME}"
psql -q "$ADMIN_URL" -c "DROP DATABASE IF EXISTS ${DB_NAME};"
psql -q "$ADMIN_URL" -c "CREATE DATABASE ${DB_NAME};"

echo "==> Схема"
psql -q -v ON_ERROR_STOP=1 "$DB_URL" -f sql/01_schema.sql

echo "==> Данные: ${TENDERS} тендеров"
psql -q -v ON_ERROR_STOP=1 -v "tenders=${TENDERS}" "$DB_URL" -f sql/02_seed.sql >/dev/null

echo "==> Сбор статистики"
psql -q -v ON_ERROR_STOP=1 "$DB_URL" -c "VACUUM ANALYZE;"

run_explain() {
    local query_file="$1"
    local settings="$2"
    local tmp
    tmp="$(mktemp /tmp/explain.XXXXXX.sql)"

    {
        echo "\\set period_start '(date_trunc(''month'', now()) - interval ''1 month'')'"
        echo "\\set period_end   '(date_trunc(''month'', now()))'"
        echo "\\set top_n        3"
        echo "\\set since        '(now() - interval ''12 months'')'"
        [[ -n "$settings" ]] && echo "$settings"
        echo "EXPLAIN (ANALYZE, BUFFERS, COSTS, TIMING)"
        cat "$query_file"
    } > "$tmp"

    psql -q -X -A -t -v ON_ERROR_STOP=1 "$DB_URL" -f "$tmp"
    rm -f "$tmp"
}

row_counts=$(psql -X -A -t "$DB_URL" -c "
    SELECT 'компании: ' || (SELECT count(*) FROM companies)
        || ', тендеры: '  || (SELECT count(*) FROM tenders)
        || ', лоты: '     || (SELECT count(*) FROM lots)
        || ', ставки: '   || (SELECT count(*) FROM bids)
        || ', история: '  || (SELECT count(*) FROM tender_status_history);")

{
    echo "# Планы выполнения аналитических запросов"
    echo
    echo "Сгенерировано \`scripts/explain.sh\` на PostgreSQL "
    echo "\`$(psql -X -A -t "$DB_URL" -c 'SHOW server_version;')\`."
    echo
    echo "**Объём данных:** ${row_counts}"
    echo
    echo "Для каждого запроса приведены два плана: реальный и контрольный,"
    echo "снятый с \`enable_indexscan = off\` / \`enable_bitmapscan = off\`."
    echo "Разница между ними и есть вклад индексов из \`sql/01_schema.sql\`."
    echo

    for pair in "top_contractors:Запрос 1. Топ-3 исполнителя за месяц" \
                "customer_efficiency:Запрос 2. Эффективность заказчиков"; do
        name="${pair%%:*}"
        title="${pair#*:}"

        echo "## ${title}"
        echo
        echo "Источник: \`sql/queries/${name}.sql\`"
        echo
        echo "### План с индексами"
        echo
        echo '```'
        run_explain "sql/queries/${name}.sql" ""
        echo '```'
        echo
        echo "### Контрольный план без индексных доступов"
        echo
        echo '```'
        run_explain "sql/queries/${name}.sql" \
            "SET enable_indexscan = off; SET enable_bitmapscan = off; SET enable_indexonlyscan = off;"
        echo '```'
        echo
    done
} > "$OUT"

echo "==> Готово: ${OUT}"
