"""Базовая схема тендерной площадки.

Revision ID: 0001
Revises:
Create Date: 2026-08-15

Миграция выполняет sql/01_schema.sql как есть, а не переписывает DDL
конструкциями op.create_table(). Причина осознанная:

  * схема из задания 4 — самостоятельный артефакт, который должен читаться
    и запускаться человеком без Python-окружения;
  * половина её выразительности (частичные и покрывающие индексы,
    CHECK-и с регулярками, триггеры, представление) в Alembic-DSL
    всё равно записывается через op.execute сырым SQL;
  * два описания одной схемы гарантированно разъедутся, а разъехавшаяся
    схема — худший из возможных багов.

Следующие миграции пишутся уже обычным образом, поверх этой базы.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA_FILE = Path(__file__).resolve().parents[2] / "sql" / "01_schema.sql"


def upgrade() -> None:
    sql = SCHEMA_FILE.read_text(encoding="utf-8")
    op.execute(sql)


def downgrade() -> None:
    op.execute("""
        DROP VIEW IF EXISTS v_lot_competition;
        DROP TABLE IF EXISTS tender_status_history CASCADE;
        DROP TABLE IF EXISTS bids CASCADE;
        DROP TABLE IF EXISTS lots CASCADE;
        DROP TABLE IF EXISTS tenders CASCADE;
        DROP TABLE IF EXISTS contractors CASCADE;
        DROP TABLE IF EXISTS companies CASCADE;
        DROP TYPE IF EXISTS bid_status;
        DROP TYPE IF EXISTS tender_status;
        DROP FUNCTION IF EXISTS forbid_history_update();
        DROP FUNCTION IF EXISTS set_updated_at();
        """)
