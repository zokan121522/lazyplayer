"""phase 4: fully offline media — trailer path/status columns

Revision ID: 0004
Revises: 0003
Create Date: 2026-08-06

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0004"
down_revision: Union[str, None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "movies",
        sa.Column("trailer_path", sa.String(length=1000), nullable=True),
    )
    op.add_column(
        "movies",
        sa.Column(
            "trailer_status",
            sa.String(length=20),
            nullable=False,
            server_default="none",
        ),
    )
    op.add_column(
        "series",
        sa.Column("trailer_path", sa.String(length=1000), nullable=True),
    )
    op.add_column(
        "series",
        sa.Column(
            "trailer_status",
            sa.String(length=20),
            nullable=False,
            server_default="none",
        ),
    )


def downgrade() -> None:
    op.drop_column("series", "trailer_status")
    op.drop_column("series", "trailer_path")
    op.drop_column("movies", "trailer_status")
    op.drop_column("movies", "trailer_path")
