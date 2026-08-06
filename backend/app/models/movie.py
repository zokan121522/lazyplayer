from datetime import datetime

from sqlalchemy import JSON, DateTime, Float, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Movie(Base):
    """A movie in the catalog, enriched with TMDB metadata."""

    __tablename__ = "movies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tmdb_id: Mapped[int | None] = mapped_column(Integer, unique=True, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    original_title: Mapped[str | None] = mapped_column(String(255))
    year: Mapped[int | None] = mapped_column(Integer)
    overview: Mapped[str | None] = mapped_column(Text)
    poster_url: Mapped[str | None] = mapped_column(String(500))
    backdrop_url: Mapped[str | None] = mapped_column(String(500))
    genres: Mapped[list] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"), default=list
    )
    rating: Mapped[float | None] = mapped_column(Float)
    trailer_url: Mapped[str | None] = mapped_column(String(500))
    trailer_path: Mapped[str | None] = mapped_column(String(1000))
    trailer_status: Mapped[str] = mapped_column(
        String(20), default="none", server_default="none"
    )
    file_path: Mapped[str] = mapped_column(String(1000), unique=True, nullable=False)
    file_name: Mapped[str] = mapped_column(String(1000), nullable=False)
    duration_sec: Mapped[int | None] = mapped_column(Integer)
    progress_sec: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    @property
    def progress_percent(self) -> float:
        """Watch progress as a 0-100 value (0 when no duration known)."""
        if not self.duration_sec:
            return 0.0
        return round(min(self.progress_sec / self.duration_sec * 100, 100.0), 1)
