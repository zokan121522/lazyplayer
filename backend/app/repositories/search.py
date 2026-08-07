"""Catalog search across movies and series (SQLAlchemy, case-insensitive)."""

from __future__ import annotations

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models.movie import Movie
from app.models.series import Series


def search_movies(db: Session, query: str, limit: int = 8) -> list[Movie]:
    """Return movies whose title, original title or file name match ``query``.

    Uses case-insensitive ``ILIKE`` so "inception" finds "Inception". Order
    favors exact/prefix title matches; the file name is included so results
    still surface before TMDB enrichment has run.
    """
    pattern = f"%{query}%"
    stmt = (
        select(Movie)
        .where(
            or_(
                Movie.title.ilike(pattern),
                Movie.original_title.ilike(pattern),
                Movie.file_name.ilike(pattern),
            )
        )
        .order_by(Movie.title.asc())
        .limit(limit)
    )
    return list(db.scalars(stmt))


def search_series(db: Session, query: str, limit: int = 8) -> list[Series]:
    """Return series whose title, original title or folder name match ``query``."""
    pattern = f"%{query}%"
    stmt = (
        select(Series)
        .where(
            or_(
                Series.title.ilike(pattern),
                Series.original_title.ilike(pattern),
                Series.folder_name.ilike(pattern),
            )
        )
        .order_by(Series.title.asc())
        .limit(limit)
    )
    return list(db.scalars(stmt))
