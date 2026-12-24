"""Ingest tables: runs, raw leads, refused leads, decisions and the work queue view.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-23
"""
from pathlib import Path
from typing import Sequence, Union

from alembic import op

revision: str = "0002"
down_revision: Union[str, Sequence[str], None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SQL_FILE = Path(__file__).resolve().parents[1] / "sql" / "0002_ingest.sql"


def upgrade() -> None:
    connection = op.get_bind()
    for statement in SQL_FILE.read_text(encoding="utf-8").split(";"):
        if statement.strip():
            connection.exec_driver_sql(statement)


def downgrade() -> None:
    op.execute("DROP VIEW IF EXISTS ingest_queue")
    for table in ("ingest_decisions", "ingest_refused", "ingest_leads", "ingest_runs"):
        op.execute(f"DROP TABLE IF EXISTS {table}")
