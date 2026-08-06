"""Movie data access layer (SQLAlchemy)."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.movie import Movie


def get_by_id(db: Session, movie_id: int) -> Movie | None:
    """Return a movie by primary key, or None."""
    return db.get(Movie, movie_id)


def get_by_file_path(db: Session, file_path: str) -> Movie | None:
    """Return a movie by its unique file path, or None."""
    stmt = select(Movie).where(Movie.file_path == file_path)
    return db.scalar(stmt)


def list_movies(db: Session) -> list[Movie]:
    """Return all movies, newest first."""
    stmt = select(Movie).order_by(Movie.created_at.desc())
    return list(db.scalars(stmt))


def list_in_progress(db: Session) -> list[Movie]:
    """Return movies with partial progress (for 'Continue watching')."""
    stmt = (
        select(Movie)
        .where(Movie.progress_sec > 0, Movie.progress_sec < Movie.duration_sec)
        .order_by(Movie.updated_at.desc())
    )
    return list(db.scalars(stmt))


def create(db: Session, **fields: object) -> Movie:
    """Persist a new movie row."""
    movie = Movie(**fields)
    db.add(movie)
    db.commit()
    db.refresh(movie)
    return movie


def update(db: Session, movie: Movie, **fields: object) -> Movie:
    """Apply field updates to an existing movie."""
    for key, value in fields.items():
        setattr(movie, key, value)
    db.commit()
    db.refresh(movie)
    return movie


def upsert_by_file_path(
    db: Session, file_path: str, **fields: object
) -> tuple[Movie, bool]:
    """Create or update a movie by file path; returns (movie, created)."""
    existing = get_by_file_path(db, file_path)
    if existing is None:
        return create(db, file_path=file_path, **fields), True
    return update(db, existing, **fields), False
