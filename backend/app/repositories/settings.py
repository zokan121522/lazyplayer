"""Settings data access layer (single-row config)."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.models.settings import LibrarySettings

ROW_ID = 1


def get(db: Session) -> LibrarySettings:
    """Return the settings row, creating it with defaults on first access."""
    row = db.get(LibrarySettings, ROW_ID)
    if row is None:
        row = LibrarySettings(id=ROW_ID)
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


def update(db: Session, **fields: object) -> LibrarySettings:
    """Apply field updates to the settings row and persist them."""
    row = get(db)
    for key, value in fields.items():
        setattr(row, key, value)
    db.commit()
    db.refresh(row)
    return row
