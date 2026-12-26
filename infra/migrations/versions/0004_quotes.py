"""Quote drafts, their lines and the decisions about them. Rows are only ever added.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-26
"""
from pathlib import Path
from typing import Sequence, Union

from alembic import op

revision: str = "0004"
down_revision: Union[str, Sequence[str], None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SQL_FILE = Path(__file__).resolve().parents[1] / "sql" / "0004_quotes.sql"


def upgrade() -> None:
    # The whole file at once: the trigger function has semicolons inside, so it can't be cut at every semicolon.
    op.get_bind().connection.driver_connection.execute(SQL_FILE.read_text(encoding="utf-8"))


def downgrade() -> None:
    op.execute("DROP VIEW IF EXISTS quote_latest")
    for table in ("quote_decisions", "quote_draft_lines", "quote_drafts"):
        op.execute(f"DROP TABLE IF EXISTS {table}")
    op.execute("DROP FUNCTION IF EXISTS quotes_only_add")
    op.execute("DROP SEQUENCE IF EXISTS quote_numbers")
