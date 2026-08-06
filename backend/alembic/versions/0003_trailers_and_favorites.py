"""phase 3: trailers and user favorites

Revision ID: 0003
Revises: 0002
Create Date: 2026-08-06

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0003"
down_revision: Union[str, None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "movies", sa.Column("trailer_url", sa.String(length=500), nullable=True)
    )
    op.add_column(
        "series", sa.Column("trailer_url", sa.String(length=500), nullable=True)
    )

    op.create_table(
        "user_favorites",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("movie_id", sa.Integer(), nullable=True),
        sa.Column("series_id", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index(
        op.f("ix_user_favorites_user_id"), "user_favorites", ["user_id"]
    )
    op.create_foreign_key(
        "fk_user_favorites_user_id", "user_favorites", "users", ["user_id"], ["id"]
    )
    op.create_foreign_key(
        "fk_user_favorites_movie_id",
        "user_favorites",
        "movies",
        ["movie_id"],
        ["id"],
    )
    op.create_foreign_key(
        "fk_user_favorites_series_id",
        "user_favorites",
        "series",
        ["series_id"],
        ["id"],
    )
    op.create_unique_constraint(
        "uq_user_favorites_movie", "user_favorites", ["user_id", "movie_id"]
    )
    op.create_unique_constraint(
        "uq_user_favorites_series", "user_favorites", ["user_id", "series_id"]
    )


def downgrade() -> None:
    op.drop_table("user_favorites")
    op.drop_column("series", "trailer_url")
    op.drop_column("movies", "trailer_url")
