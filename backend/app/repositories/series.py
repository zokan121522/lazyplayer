"""Series and episode data access layer (SQLAlchemy)."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.series import Episode, Series
from app.models.user_progress import UserProgress
from app.services.scanner import derive_series_title


def get_series_by_id(db: Session, series_id: int) -> Series | None:
    """Return a series by primary key, or None."""
    return db.get(Series, series_id)


def get_series_by_folder(db: Session, folder_name: str) -> Series | None:
    """Return a series by its unique folder name, or None."""
    stmt = select(Series).where(Series.folder_name == folder_name)
    return db.scalar(stmt)


def get_series_by_derived_title(db: Session, title: str) -> Series | None:
    """Return a series whose *derived* title matches ``title``, or None.

    Uses the same canonicalization as the scanner (tags/season markers
    stripped), so "Silo - Temporada 1 [HDTV][Cap.104]" and "Silo" both
    resolve to the same series. Prefers the row whose folder name already
    equals the derived title (the canonical one), falling back to the
    oldest series with a matching title.
    """
    key = derive_series_title(title)
    stmt = select(Series).order_by(Series.created_at.asc())
    best: Series | None = None
    for series in db.scalars(stmt):
        if derive_series_title(series.folder_name) == key:
            return series
        if best is None and derive_series_title(series.title or "") == key:
            best = series
    return best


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
    """Create or update a series by folder name; returns (series, created).

    When no series carries the exact folder name, falls back to matching by
    the derived title so tag/season variants of the same show consolidate
    into one row instead of creating duplicates.
    """
    existing = get_series_by_folder(db, folder_name)
    if existing is None:
        title = fields.get("title")
        if isinstance(title, str):
            existing = get_series_by_derived_title(db, title)
            if existing is not None:
                # Adopt the canonical folder name so the next scan matches by
                # exact folder instead of falling back to title matching.
                existing.folder_name = folder_name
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


def delete_series_without_episodes(db: Session) -> int:
    """Delete series that ended up with zero episodes (orphans after rescan).

    When a rescan reassigns episodes to a canonical series (by file path),
    the tag-variant series rows become empty and are no longer needed.
    Returns the number of series removed.
    """
    stmt = (
        select(Series)
        .outerjoin(Episode, Episode.series_id == Series.id)
        .group_by(Series.id)
        .having(func.count(Episode.id) == 0)
    )
    orphans = list(db.scalars(stmt))
    for series in orphans:
        db.delete(series)
    db.commit()
    return len(orphans)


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


def get_continue_map(
    db: Session, user_id: int, series_ids: list[int]
) -> dict[int, tuple[Episode, int]]:
    """Most recent in-progress episode per series ('Continue watching').

    Returns a ``{series_id: (Episode, progress_sec)}`` map where each episode
    is the last one the user watched (by update time) that is not yet
    finished (progress below duration, or unknown duration). Bulk: two
    queries total regardless of catalog size.
    """
    if not series_ids:
        return {}
    stmt = select(Episode).where(Episode.series_id.in_(series_ids))
    episodes = list(db.scalars(stmt))
    if not episodes:
        return {}
    episode_by_id: dict[int, Episode] = {e.id: e for e in episodes}
    progress_stmt = select(UserProgress).where(
        UserProgress.user_id == user_id,
        UserProgress.episode_id.in_([e.id for e in episodes]),
    )
    # (updated_at desc, episode_id asc) so the last watched episode of a
    # series is considered first; ties break deterministically.
    rows = sorted(
        (
            row
            for row in db.scalars(progress_stmt)
            if row.episode_id is not None
        ),
        key=lambda r: (r.updated_at, r.episode_id),
        reverse=True,
    )
    continue_map: dict[int, tuple[Episode, int]] = {}
    for row in rows:
        ep = episode_by_id.get(row.episode_id)
        if ep is None or ep.series_id in continue_map:
            continue
        if row.progress_sec > 0 and (
            ep.duration_sec is None or row.progress_sec < ep.duration_sec
        ):
            continue_map[ep.series_id] = (ep, row.progress_sec)
    return continue_map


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
