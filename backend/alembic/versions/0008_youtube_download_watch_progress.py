"""phase 8: watch progress for youtube downloads

Revision ID: 0008
Revises: 0007
Create Date: 2026-08-07

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0008"
down_revision: Union[str, None] = "0007"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "user_progress",
        sa.Column("download_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_user_progress_download_id",
        "user_progress",
        "youtube_downloads",
        ["download_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_unique_constraint(
        "uq_user_progress_download",
        "user_progress",
        ["user_id", "download_id"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "uq_user_progress_download", "user_progress", type_="unique"
    )
    op.drop_constraint(
        "fk_user_progress_download_id", "user_progress", type_="foreignkey"
    )
    op.drop_column("user_progress", "download_id")
