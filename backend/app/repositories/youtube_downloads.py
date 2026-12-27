"""YouTube download data access layer (SQLAlchemy)."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.user_progress import UserProgress
from app.models.youtube_download import YoutubeDownload


def create(
    db: Session,
    *,
    url: str,
    title: str,
    quality: str,
    description: str | None,
    thumbnail_url: str | None,
    uploader: str | None,
    duration_sec: int | None,
) -> YoutubeDownload:
    """Create a pending download row (the worker fills file_path/status)."""
    row = YoutubeDownload(
        url=url,
        title=title,
        quality=quality,
        description=description,
        thumbnail_url=thumbnail_url,
        uploader=uploader,
        duration_sec=duration_sec,
        status="pending",
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def list_all(db: Session) -> list[YoutubeDownload]:
    """All downloads, newest first (by insertion order)."""
    stmt = select(YoutubeDownload).order_by(YoutubeDownload.id.desc())
    return list(db.scalars(stmt))


def list_file_paths(db: Session) -> set[str]:
    """Every non-null file_path already tracked (for import dedup)."""
    stmt = select(YoutubeDownload.file_path).where(
        YoutubeDownload.file_path.is_not(None)
    )
    return {path for path in db.scalars(stmt) if path}


def create_ready_import(
    db: Session,
    *,
    url: str,
    title: str,
    file_path: str,
    duration_sec: int | None,
) -> YoutubeDownload:
    """Insert an already-downloaded file as a ready row (no worker)."""
    row = YoutubeDownload(
        url=url,
        title=title,
        quality="unknown",
        description=None,
        thumbnail_url=None,
        uploader=None,
        duration_sec=duration_sec,
        file_path=file_path,
        status="ready",
        progress_percent=100,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def get_by_id(db: Session, download_id: int) -> YoutubeDownload | None:
    """Fetch a single download by primary key."""
    return db.get(YoutubeDownload, download_id)


def update_status(
    db: Session,
    download_id: int,
    status: str,
    *,
    file_path: str | None = None,
    error: str | None = None,
) -> bool:
    """Persist a status transition; False when the row is missing."""
    row = db.get(YoutubeDownload, download_id)
    if row is None:
        return False
    row.status = status
    if file_path is not None:
        row.file_path = file_path
    if error is not None:
        row.error = error
    db.commit()
    return True


def update_progress(db: Session, download_id: int, percent: int) -> bool:
    """Persist download progress (0-100); False when the row is missing."""
    row = db.get(YoutubeDownload, download_id)
    if row is None:
        return False
    row.progress_percent = max(0, min(100, percent))
    db.commit()
    return True


def update_category(
    db: Session, download_id: int, category_id: int | None
) -> bool:
    """Assign (or clear with None) the category of a download."""
    row = db.get(YoutubeDownload, download_id)
    if row is None:
        return False
    row.category_id = category_id
    db.commit()
    return True


def list_stuck(db: Session) -> list[YoutubeDownload]:
    """Rows left in pending/downloading after a restart (never finished).

    The worker queue is in-memory, so a container restart orphans any row
    that was still pending or mid-download. The worker re-enqueues these at
    boot; they are the ones the UI shows a "Reanudar" button for.
    """
    stmt = select(YoutubeDownload).where(
        YoutubeDownload.status.in_(("pending", "downloading"))
    )
    return list(db.scalars(stmt))


def retry(db: Session, download_id: int) -> YoutubeDownload | None:
    """Reset a non-ready row back to pending so it can be re-enqueued.

    Clears progress, file path and error. Returns None when the row is
    missing; callers should refuse to retry rows already marked ready.
    """
    row = db.get(YoutubeDownload, download_id)
    if row is None:
        return None
    row.status = "pending"
    row.progress_percent = 0
    row.file_path = None
    row.error = None
    db.commit()
    db.refresh(row)
    return row


def delete(db: Session, download_id: int) -> bool:
    """Remove a download row; False when the row is missing."""
    row = db.get(YoutubeDownload, download_id)
    if row is None:
        return False
    db.delete(row)
    db.commit()
    return True


def get_progress(db: Session, user_id: int, download_id: int) -> int:
    """Saved watch progress seconds for a user/download (0 when none)."""
    stmt = select(UserProgress).where(
        UserProgress.user_id == user_id,
        UserProgress.download_id == download_id,
    )
    row = db.scalar(stmt)
    return row.progress_sec if row else 0


def get_progress_map(
    db: Session, user_id: int, download_ids: list[int]
) -> dict[int, int]:
    """Bulk-fetch watch progress seconds for many downloads of one user."""
    if not download_ids:
        return {}
    stmt = select(UserProgress).where(
        UserProgress.user_id == user_id,
        UserProgress.download_id.in_(download_ids),
    )
    return {
        row.download_id: row.progress_sec
        for row in db.scalars(stmt)
        if row.download_id
    }


def upsert_progress(
    db: Session,
    user_id: int,
    download_id: int,
    progress_sec: int,
    duration_sec: int | None,
) -> UserProgress:
    """Create or update the watch progress row for a user/download pair."""
    stmt = select(UserProgress).where(
        UserProgress.user_id == user_id,
        UserProgress.download_id == download_id,
    )
    row = db.scalar(stmt)
    if row is None:
        row = UserProgress(
            user_id=user_id,
            download_id=download_id,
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
