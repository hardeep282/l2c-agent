"""Readings: what the LLM answered per lead, the next step plain code makes of it, and the work list.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-26
"""
from pathlib import Path
from typing import Sequence, Union

from alembic import op

revision: str = "0003"
down_revision: Union[str, Sequence[str], None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SQL_FILE = Path(__file__).resolve().parents[1] / "sql" / "0003_readings.sql"


def upgrade() -> None:
    connection = op.get_bind()
    for statement in SQL_FILE.read_text(encoding="utf-8").split(";"):
        if statement.strip():
            connection.exec_driver_sql(statement)


def downgrade() -> None:
    op.execute("DROP VIEW IF EXISTS lead_worklist")
    for table in ("lead_next_steps", "lead_readings"):
        op.execute(f"DROP TABLE IF EXISTS {table}")
