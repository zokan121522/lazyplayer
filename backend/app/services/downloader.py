"""Background trailer downloader: a queue drained by a yt-dlp worker thread.

Scan/enrich enqueue trailers; the worker downloads each (max 720p mp4) into
the data volume and persists status transitions on the catalog rows.
"""

from __future__ import annotations

import queue
import threading
from pathlib import Path

from yt_dlp import YoutubeDL

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models.movie import Movie
from app.models.series import Series

# Job: (kind, tmdb_id, youtube_url, title)
TrailerJob = tuple[str, int, str, str]

_TRAILER_FORMAT = "best[height<=720]/best[height<=720][ext=mp4]"

_READY = "ready"
_DOWNLOADING = "downloading"
_FAILED = "failed"


def trailer_path(kind: str, tmdb_id: int) -> Path:
    """Where the trailer file lives (or will live) for a TMDB id."""
    return Path(get_settings().data_dir) / "trailers" / f"{kind}-{tmdb_id}.mp4"


def _model_for(kind: str):
    """Catalog model matching a job kind ('movie' or 'series')."""
    return Movie if kind == "movie" else Series


def _find_item(db, kind: str, tmdb_id: int):
    return db.query(_model_for(kind)).filter_by(tmdb_id=tmdb_id).first()


def set_trailer_status(
    db, kind: str, tmdb_id: int, status: str, path: str | None = None
) -> None:
    """Persist a trailer status transition; no-op when the row is missing."""
    item = _find_item(db, kind, tmdb_id)
    if item is None:
        return
    item.trailer_status = status
    if path is not None:
        item.trailer_path = path
    db.commit()


def _download(url: str, dest: Path) -> bool:
    """Download a trailer with yt-dlp; True when the mp4 landed on disk."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    options = {
        "format": _TRAILER_FORMAT,
        "outtmpl": str(dest),
        "merge_output_format": "mp4",
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
    }
    try:
        with YoutubeDL(options) as ydl:
            ydl.download([url])
        return dest.is_file()
    except Exception:  # noqa: BLE001 — yt-dlp wraps errors; worker must survive
        return False


def _process_job(job: TrailerJob) -> None:
    """Run one trailer job: downloading → ready/failed with DB updates."""
    kind, tmdb_id, url, _title = job
    with SessionLocal() as db:
        set_trailer_status(db, kind, tmdb_id, _DOWNLOADING)
    dest = trailer_path(kind, tmdb_id)
    ok = _download(url, dest)
    with SessionLocal() as db:
        if ok:
            set_trailer_status(db, kind, tmdb_id, _READY, path=str(dest))
        else:
            set_trailer_status(db, kind, tmdb_id, _FAILED)


def enqueue_trailer(kind: str, tmdb_id: int, url: str | None, title: str) -> bool:
    """Queue a trailer download; False when there is nothing to enqueue.

    Skips rows already downloaded or currently downloading (retry rule:
    only pending/failed/none are re-enqueued on the next scan).
    """
    if not url:
        return False
    with SessionLocal() as db:
        item = _find_item(db, kind, tmdb_id)
        if item is None or item.trailer_status in (_READY, _DOWNLOADING):
            return False
    _queue.put((kind, tmdb_id, url, title))
    return True


_queue: queue.Queue[TrailerJob | None] = queue.Queue()
_thread: threading.Thread | None = None


def _worker_loop() -> None:
    """Drain the queue forever; None is the shutdown sentinel."""
    while True:
        job = _queue.get()
        if job is None:
            return
        _process_job(job)
        _queue.task_done()


def start_worker() -> threading.Thread:
    """Start the background trailer worker (idempotent)."""
    global _thread
    if _thread is not None and _thread.is_alive():
        return _thread
    _thread = threading.Thread(target=_worker_loop, daemon=True, name="trailer-worker")
    _thread.start()
    return _thread


def stop_worker() -> None:
    """Signal the worker to stop after draining pending jobs."""
    _queue.put(None)
