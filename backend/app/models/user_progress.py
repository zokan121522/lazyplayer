"""Per-user watch progress (Netflix-style individual profiles)."""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class UserProgress(Base):
    """Watch progress for one user against one movie or one episode."""

    __tablename__ = "user_progress"
    __table_args__ = (
        UniqueConstraint("user_id", "movie_id", name="uq_user_progress_movie"),
        UniqueConstraint("user_id", "episode_id", name="uq_user_progress_episode"),
        UniqueConstraint(
            "user_id", "download_id", name="uq_user_progress_download"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"), index=True, nullable=False
    )
    movie_id: Mapped[int | None] = mapped_column(ForeignKey("movies.id"))
    episode_id: Mapped[int | None] = mapped_column(ForeignKey("episodes.id"))
    download_id: Mapped[int | None] = mapped_column(
        ForeignKey("youtube_downloads.id", ondelete="CASCADE")
    )
    progress_sec: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    duration_sec: Mapped[int | None] = mapped_column(Integer)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
