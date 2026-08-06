"""Library configuration persisted in the database (single row, id=1)."""

from datetime import datetime

from sqlalchemy import DateTime, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class LibrarySettings(Base):
    """Editable library configuration.

    ``movies_dir`` / ``series_dir`` are paths relative to the mounted media
    root (``MEDIA_PATH``), so they can be changed at runtime without
    remounting Docker volumes.
    """

    __tablename__ = "settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    movies_dir: Mapped[str] = mapped_column(
        String(500), nullable=False, server_default="Movies"
    )
    series_dir: Mapped[str] = mapped_column(
        String(500), nullable=False, server_default="Series"
    )
    tmdb_api_key: Mapped[str] = mapped_column(
        String(200), nullable=False, server_default=""
    )
    language: Mapped[str] = mapped_column(
        String(10), nullable=False, server_default="es-ES"
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
