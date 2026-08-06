"""Per-user favorites (movies and series the user likes)."""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class UserFavorite(Base):
    """A movie or series marked as favorite by a user."""

    __tablename__ = "user_favorites"
    __table_args__ = (
        UniqueConstraint(
            "user_id", "movie_id", name="uq_user_favorites_movie"
        ),
        UniqueConstraint(
            "user_id", "series_id", name="uq_user_favorites_series"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"), index=True, nullable=False
    )
    movie_id: Mapped[int | None] = mapped_column(ForeignKey("movies.id"))
    series_id: Mapped[int | None] = mapped_column(ForeignKey("series.id"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
