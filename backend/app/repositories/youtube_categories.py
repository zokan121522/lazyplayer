"""Download category data access layer (SQLAlchemy)."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.download_category import DownloadCategory


def create(
    db: Session, *, name: str, color: str | None = None
) -> DownloadCategory:
    """Create a new download category."""
    row = DownloadCategory(name=name, color=color)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def list_all(db: Session) -> list[DownloadCategory]:
    """All categories, alphabetical by name."""
    stmt = select(DownloadCategory).order_by(DownloadCategory.name.asc())
    return list(db.scalars(stmt))


def get_by_id(db: Session, category_id: int) -> DownloadCategory | None:
    """Fetch a single category by primary key."""
    return db.get(DownloadCategory, category_id)


def get_by_name(db: Session, name: str) -> DownloadCategory | None:
    """Fetch a category by its unique name."""
    stmt = select(DownloadCategory).where(DownloadCategory.name == name)
    return db.scalars(stmt).first()


def rename(
    db: Session, category_id: int, *, name: str, color: str | None = None
) -> DownloadCategory | None:
    """Rename/recolor a category; None when the category is missing."""
    row = db.get(DownloadCategory, category_id)
    if row is None:
        return None
    row.name = name
    if color is not None:
        row.color = color
    db.commit()
    db.refresh(row)
    return row


def delete(db: Session, category_id: int) -> bool:
    """Remove a category; downloads fall back to NULL (SET NULL)."""
    row = db.get(DownloadCategory, category_id)
    if row is None:
        return False
    db.delete(row)
    db.commit()
    return True
