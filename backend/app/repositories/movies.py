"""Movie data access layer (SQLAlchemy), plus per-user progress lookups."""

from __future__ import annotations

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.movie import Movie
from app.models.user_progress import UserProgress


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


def list_in_progress(db: Session, user_id: int) -> list[Movie]:
    """Return movies with partial progress for a user ('Continue watching')."""
    effective_duration = func.coalesce(Movie.duration_sec, UserProgress.duration_sec)
    stmt = (
        select(Movie)
        .join(UserProgress, UserProgress.movie_id == Movie.id)
        .where(
            UserProgress.user_id == user_id,
            UserProgress.progress_sec > 0,
            or_(
                effective_duration.is_(None),
                UserProgress.progress_sec < effective_duration,
            ),
        )
        .order_by(UserProgress.updated_at.desc())
    )
    return list(db.scalars(stmt))


def get_progress(db: Session, user_id: int, movie_id: int) -> int:
    """Return the saved progress seconds for a user/movie (0 when none)."""
    stmt = select(UserProgress).where(
        UserProgress.user_id == user_id, UserProgress.movie_id == movie_id
    )
    row = db.scalar(stmt)
    return row.progress_sec if row else 0


def get_progress_map(db: Session, user_id: int, movie_ids: list[int]) -> dict[int, int]:
    """Bulk-fetch progress seconds for many movies of one user."""
    if not movie_ids:
        return {}
    stmt = select(UserProgress).where(
        UserProgress.user_id == user_id, UserProgress.movie_id.in_(movie_ids)
    )
    return {row.movie_id: row.progress_sec for row in db.scalars(stmt) if row.movie_id}


def upsert_progress(
    db: Session,
    user_id: int,
    movie_id: int,
    progress_sec: int,
    duration_sec: int | None,
) -> UserProgress:
    """Create or update the progress row for a user/movie pair."""
    stmt = select(UserProgress).where(
        UserProgress.user_id == user_id, UserProgress.movie_id == movie_id
    )
    row = db.scalar(stmt)
    if row is None:
        row = UserProgress(
            user_id=user_id,
            movie_id=movie_id,
            progress_sec=progress_sec,
            duration_sec=duration_sec,
        )
        db.add(row)
    else:
        row.progress_sec = progress_sec
        if duration_sec is not None:
            row.duration_sec = duration_sec
    # Propagate the player-reported duration back to the movie row so that
    # continue-watching can rely on it even when enrichment has not run yet.
    if duration_sec is not None:
        movie = db.get(Movie, movie_id)
        if movie is not None and movie.duration_sec is None:
            movie.duration_sec = duration_sec
    db.commit()
    db.refresh(row)
    return row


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
