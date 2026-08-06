"""Series and episode data access layer (SQLAlchemy)."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.series import Episode, Series
from app.models.user_progress import UserProgress


def get_series_by_id(db: Session, series_id: int) -> Series | None:
    """Return a series by primary key, or None."""
    return db.get(Series, series_id)


def get_series_by_folder(db: Session, folder_name: str) -> Series | None:
    """Return a series by its unique folder name, or None."""
    stmt = select(Series).where(Series.folder_name == folder_name)
    return db.scalar(stmt)


def list_series(db: Session) -> list[Series]:
    """Return all series, newest first."""
    stmt = select(Series).order_by(Series.created_at.desc())
    return list(db.scalars(stmt))


def list_episodes(db: Session, series_id: int) -> list[Episode]:
    """Return all episodes of a series, ordered by season and number."""
    stmt = (
        select(Episode)
        .where(Episode.series_id == series_id)
        .order_by(Episode.season_number, Episode.episode_number)
    )
    return list(db.scalars(stmt))


def get_episode_by_id(db: Session, episode_id: int) -> Episode | None:
    """Return an episode by primary key, or None."""
    return db.get(Episode, episode_id)


def get_episode_by_file_path(db: Session, file_path: str) -> Episode | None:
    """Return an episode by its unique file path, or None."""
    stmt = select(Episode).where(Episode.file_path == file_path)
    return db.scalar(stmt)


def upsert_by_folder(
    db: Session, folder_name: str, **fields: object
) -> tuple[Series, bool]:
    """Create or update a series by folder name; returns (series, created)."""
    existing = get_series_by_folder(db, folder_name)
    if existing is None:
        series = Series(folder_name=folder_name, **fields)
        db.add(series)
        db.commit()
        db.refresh(series)
        return series, True
    for key, value in fields.items():
        setattr(existing, key, value)
    db.commit()
    db.refresh(existing)
    return existing, False


def upsert_episode(
    db: Session, file_path: str, **fields: object
) -> tuple[Episode, bool]:
    """Create or update an episode by file path; returns (episode, created)."""
    existing = get_episode_by_file_path(db, file_path)
    if existing is None:
        episode = Episode(file_path=file_path, **fields)
        db.add(episode)
        db.commit()
        db.refresh(episode)
        return episode, True
    for key, value in fields.items():
        setattr(existing, key, value)
    db.commit()
    db.refresh(existing)
    return existing, False


def episode_count(db: Session, series_id: int) -> int:
    """Number of episodes in a series."""
    stmt = select(func.count()).select_from(Episode).where(
        Episode.series_id == series_id
    )
    return int(db.scalar(stmt) or 0)


def get_episode_progress(db: Session, user_id: int, episode_id: int) -> int:
    """Saved progress seconds for a user/episode (0 when none)."""
    stmt = select(UserProgress).where(
        UserProgress.user_id == user_id, UserProgress.episode_id == episode_id
    )
    row = db.scalar(stmt)
    return row.progress_sec if row else 0


def get_episode_progress_map(
    db: Session, user_id: int, episode_ids: list[int]
) -> dict[int, int]:
    """Bulk-fetch progress seconds for many episodes of one user."""
    if not episode_ids:
        return {}
    stmt = select(UserProgress).where(
        UserProgress.user_id == user_id, UserProgress.episode_id.in_(episode_ids)
    )
    return {
        row.episode_id: row.progress_sec for row in db.scalars(stmt) if row.episode_id
    }


def upsert_episode_progress(
    db: Session,
    user_id: int,
    episode_id: int,
    progress_sec: int,
    duration_sec: int | None,
) -> UserProgress:
    """Create or update the progress row for a user/episode pair."""
    stmt = select(UserProgress).where(
        UserProgress.user_id == user_id, UserProgress.episode_id == episode_id
    )
    row = db.scalar(stmt)
    if row is None:
        row = UserProgress(
            user_id=user_id,
            episode_id=episode_id,
            progress_sec=progress_sec,
            duration_sec=duration_sec,
        )
        db.add(row)
    else:
        row.progress_sec = progress_sec
        if duration_sec is not None:
            row.duration_sec = duration_sec
    db.commit()
    db.refresh(row)
    return row
