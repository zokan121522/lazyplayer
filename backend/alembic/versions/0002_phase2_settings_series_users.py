"""phase 2: settings, series, episodes, users, user progress

Revision ID: 0002
Revises: 0001
Create Date: 2026-08-06

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: Union[str, None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "settings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "movies_dir",
            sa.String(length=500),
            nullable=False,
            server_default="Movies",
        ),
        sa.Column(
            "series_dir",
            sa.String(length=500),
            nullable=False,
            server_default="Series",
        ),
        sa.Column(
            "tmdb_api_key",
            sa.String(length=200),
            nullable=False,
            server_default="",
        ),
        sa.Column(
            "language",
            sa.String(length=10),
            nullable=False,
            server_default="es-ES",
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )

    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "username", sa.String(length=50), nullable=False, unique=True
        ),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index(op.f("ix_users_username"), "users", ["username"], unique=True)

    op.create_table(
        "series",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tmdb_id", sa.Integer(), nullable=True),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("original_title", sa.String(length=255), nullable=True),
        sa.Column("year", sa.Integer(), nullable=True),
        sa.Column("overview", sa.Text(), nullable=True),
        sa.Column("poster_url", sa.String(length=500), nullable=True),
        sa.Column("backdrop_url", sa.String(length=500), nullable=True),
        sa.Column("genres", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("rating", sa.Float(), nullable=True),
        sa.Column(
            "folder_name", sa.String(length=500), nullable=False, unique=True
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index(
        op.f("ix_series_folder_name"), "series", ["folder_name"], unique=True
    )
    op.create_index(op.f("ix_series_tmdb_id"), "series", ["tmdb_id"], unique=True)

    op.create_table(
        "episodes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("series_id", sa.Integer(), nullable=False),
        sa.Column("tmdb_id", sa.Integer(), nullable=True),
        sa.Column("season_number", sa.Integer(), nullable=False),
        sa.Column("episode_number", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=500), nullable=False),
        sa.Column("file_path", sa.String(length=1000), nullable=False),
        sa.Column("file_name", sa.String(length=1000), nullable=False),
        sa.Column("duration_sec", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index(
        op.f("ix_episodes_file_path"), "episodes", ["file_path"], unique=True
    )
    op.create_index(
        op.f("ix_episodes_series_id"), "episodes", ["series_id"]
    )
    op.create_foreign_key(
        "fk_episodes_series_id", "episodes", "series", ["series_id"], ["id"]
    )

    op.create_table(
        "user_progress",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("movie_id", sa.Integer(), nullable=True),
        sa.Column("episode_id", sa.Integer(), nullable=True),
        sa.Column(
            "progress_sec", sa.Integer(), nullable=False, server_default="0"
        ),
        sa.Column("duration_sec", sa.Integer(), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index(
        op.f("ix_user_progress_user_id"),
        "user_progress",
        ["user_id"],
    )
    op.create_foreign_key(
        "fk_user_progress_user_id", "user_progress", "users", ["user_id"], ["id"]
    )
    op.create_foreign_key(
        "fk_user_progress_movie_id",
        "user_progress",
        "movies",
        ["movie_id"],
        ["id"],
    )
    op.create_foreign_key(
        "fk_user_progress_episode_id",
        "user_progress",
        "episodes",
        ["episode_id"],
        ["id"],
    )
    op.create_unique_constraint(
        "uq_user_progress_movie", "user_progress", ["user_id", "movie_id"]
    )
    op.create_unique_constraint(
        "uq_user_progress_episode", "user_progress", ["user_id", "episode_id"]
    )

    # Seed the single settings row
    op.execute(
        "INSERT INTO settings (id, movies_dir, series_dir, tmdb_api_key, language) "
        "VALUES (1, 'Movies', 'Series', '', 'es-ES')"
    )


def downgrade() -> None:
    op.drop_table("user_progress")
    op.drop_table("episodes")
    op.drop_table("series")
    op.drop_table("users")
    op.drop_table("settings")
