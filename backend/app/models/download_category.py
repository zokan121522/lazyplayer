"""User-configurable categories for YouTube downloads."""

from datetime import datetime

from sqlalchemy import DateTime, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class DownloadCategory(Base):
    """A user-defined category label applied to YouTube downloads.

    Categories are free-form (name + optional color) so each user can
    organize their downloads their own way.
    """

    __tablename__ = "download_categories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    color: Mapped[str | None] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
