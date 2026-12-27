"""allow the same TMDB title in two files

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-25

"""
from typing import Sequence, Union

from alembic import op

revision: str = "0009"
down_revision: Union[str, None] = "0008"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _rebuild(unique: bool) -> None:
    for table in ("movies", "series"):
        op.drop_index(f"ix_{table}_tmdb_id", table_name=table)
        op.create_index(f"ix_{table}_tmdb_id", table, ["tmdb_id"], unique=unique)


def upgrade() -> None:
    _rebuild(unique=False)


def downgrade() -> None:
    _rebuild(unique=True)
