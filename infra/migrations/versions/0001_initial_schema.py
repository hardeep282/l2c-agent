

"""Initial schema: create all 51 tables from the dataset schema.

Revision ID: 0001
Revises:
Create Date: 2026-09-27
"""
from pathlib import Path
import re
from typing import Sequence, Union

from alembic import op

# Revision identifiers used by Alembic to track what has run.
revision: str = "0001"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SQL_FILE = Path(__file__).resolve().parents[1] / "sql" / "0001_initial_schema.sql"


def _statements() -> list[str]:
    sql = SQL_FILE.read_text(encoding="utf-8")
    return [s.strip() for s in sql.split(";") if "CREATE TABLE" in s]


def _tables() -> list[str]:
    return [re.search(r"CREATE TABLE (\w+)", s).group(1) for s in _statements()]


def upgrade() -> None:
    """Create all 51 tables."""
    for statement in _statements():
        op.execute(statement)


def downgrade() -> None:
    """Drop the tables in reverse order (undo of upgrade)."""
    for table in reversed(_tables()):
        op.execute(f"DROP TABLE IF EXISTS {table}")