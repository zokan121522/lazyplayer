"""phase 7: youtube download categories

Revision ID: 0007
Revises: 0006
Create Date: 2026-08-07

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0007"
down_revision: Union[str, None] = "0006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "download_categories",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("color", sa.String(20), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.UniqueConstraint("name", name="uq_download_categories_name"),
    )
    op.add_column(
        "youtube_downloads",
        sa.Column("category_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_youtube_downloads_category_id",
        "youtube_downloads",
        "download_categories",
        ["category_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_youtube_downloads_category_id",
        "youtube_downloads",
        ["category_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_youtube_downloads_category_id", table_name="youtube_downloads")
    op.drop_constraint(
        "fk_youtube_downloads_category_id",
        "youtube_downloads",
        type_="foreignkey",
    )
    op.drop_column("youtube_downloads", "category_id")
    op.drop_table("download_categories")
