"""Favorite movies and series data access layer (SQLAlchemy)."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.favorite import UserFavorite
from app.models.movie import Movie
from app.models.series import Series


def is_movie_favorite(db: Session, user_id: int, movie_id: int) -> bool:
    """True when the user marked the movie as favorite."""
    stmt = select(UserFavorite).where(
        UserFavorite.user_id == user_id, UserFavorite.movie_id == movie_id
    )
    return db.scalar(stmt) is not None


def is_series_favorite(db: Session, user_id: int, series_id: int) -> bool:
    """True when the user marked the series as favorite."""
    stmt = select(UserFavorite).where(
        UserFavorite.user_id == user_id, UserFavorite.series_id == series_id
    )
    return db.scalar(stmt) is not None


def favorite_movie_ids(db: Session, user_id: int) -> set[int]:
    """Set of movie ids favorited by the user."""
    stmt = select(UserFavorite.movie_id).where(
        UserFavorite.user_id == user_id, UserFavorite.movie_id.is_not(None)
    )
    return {row for row in db.scalars(stmt) if row is not None}


def favorite_series_ids(db: Session, user_id: int) -> set[int]:
    """Set of series ids favorited by the user."""
    stmt = select(UserFavorite.series_id).where(
        UserFavorite.user_id == user_id, UserFavorite.series_id.is_not(None)
    )
    return {row for row in db.scalars(stmt) if row is not None}


def add_movie(db: Session, user_id: int, movie_id: int) -> UserFavorite:
    """Mark a movie as favorite (idempotent)."""
    stmt = select(UserFavorite).where(
        UserFavorite.user_id == user_id, UserFavorite.movie_id == movie_id
    )
    row = db.scalar(stmt)
    if row is None:
        row = UserFavorite(user_id=user_id, movie_id=movie_id)
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


def add_series(db: Session, user_id: int, series_id: int) -> UserFavorite:
    """Mark a series as favorite (idempotent)."""
    stmt = select(UserFavorite).where(
        UserFavorite.user_id == user_id, UserFavorite.series_id == series_id
    )
    row = db.scalar(stmt)
    if row is None:
        row = UserFavorite(user_id=user_id, series_id=series_id)
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


def remove_movie(db: Session, user_id: int, movie_id: int) -> bool:
    """Unmark a movie; returns True when a row was removed."""
    stmt = select(UserFavorite).where(
        UserFavorite.user_id == user_id, UserFavorite.movie_id == movie_id
    )
    row = db.scalar(stmt)
    if row is None:
        return False
    db.delete(row)
    db.commit()
    return True


def remove_series(db: Session, user_id: int, series_id: int) -> bool:
    """Unmark a series; returns True when a row was removed."""
    stmt = select(UserFavorite).where(
        UserFavorite.user_id == user_id, UserFavorite.series_id == series_id
    )
    row = db.scalar(stmt)
    if row is None:
        return False
    db.delete(row)
    db.commit()
    return True


def favorite_movies(db: Session, user_id: int) -> list[Movie]:
    """Favorite movies, newest first."""
    stmt = (
        select(Movie)
        .join(UserFavorite, UserFavorite.movie_id == Movie.id)
        .where(UserFavorite.user_id == user_id)
        .order_by(UserFavorite.created_at.desc())
    )
    return list(db.scalars(stmt))


def favorite_series(db: Session, user_id: int) -> list[Series]:
    """Favorite series, newest first."""
    stmt = (
        select(Series)
        .join(UserFavorite, UserFavorite.series_id == Series.id)
        .where(UserFavorite.user_id == user_id)
        .order_by(UserFavorite.created_at.desc())
    )
    return list(db.scalars(stmt))
