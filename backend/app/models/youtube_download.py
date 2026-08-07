from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class YoutubeDownload(Base):
    """A user-requested YouTube download (video + its description).

    The description is kept alongside the file because study videos usually
    carry the topic checkpoints there (e.g. "00:05:22 | 2 - Historia").
    """

    __tablename__ = "youtube_downloads"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    url: Mapped[str] = mapped_column(String(1000), nullable=False)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    quality: Mapped[str] = mapped_column(String(20), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    thumbnail_url: Mapped[str | None] = mapped_column(String(1000))
    uploader: Mapped[str | None] = mapped_column(String(255))
    duration_sec: Mapped[int | None] = mapped_column(Integer)
    file_path: Mapped[str | None] = mapped_column(String(1000))
    status: Mapped[str] = mapped_column(
        String(20), default="pending", server_default="pending"
    )
    progress_percent: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0"
    )
    category_id: Mapped[int | None] = mapped_column(
        ForeignKey("download_categories.id", ondelete="SET NULL"),
        index=True,
    )
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
