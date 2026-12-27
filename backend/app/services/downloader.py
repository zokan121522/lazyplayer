"""Background trailer downloader: a queue drained by a yt-dlp worker thread.

Scan/enrich enqueue trailers; the worker downloads each (max 720p mp4) into
the title's ficha folder and persists status transitions on the catalog rows.
"""

from __future__ import annotations

import logging
import queue
import shutil
import threading
from pathlib import Path

from sqlalchemy.orm import Session
from yt_dlp import YoutubeDL

from app.core.database import SessionLocal
from app.models.movie import Movie
from app.models.series import Series
from app.services import fichas

# Job: (kind, tmdb_id, youtube_url, title)
TrailerJob = tuple[str, int, str, str]

# YouTube serves video and audio apart: take H.264 + AAC (what browsers play)
# and let ffmpeg join them; a single ready-made file is the fallback.
_TRAILER_FORMAT = "bv*[height<=720][vcodec^=avc1]+ba[ext=m4a]/b[height<=720]"

_READY = "ready"
_DOWNLOADING = "downloading"
_FAILED = "failed"

logger = logging.getLogger(__name__)


def trailer_path(kind: str, tmdb_id: int) -> Path:
    """Where the trailer file lives (or will live) for a TMDB id."""
    return fichas.folder(kind, tmdb_id) / "trailer.mp4"


def _model_for(kind: str):
    """Catalog model matching a job kind ('movie' or 'series')."""
    return Movie if kind == "movie" else Series


def _find_items(db: Session, kind: str, tmdb_id: int) -> list:
    """Every row with this TMDB id (the same title may exist in two files)."""
    return db.query(_model_for(kind)).filter_by(tmdb_id=tmdb_id).all()


def _session_or(db: Session | None) -> tuple[Session, bool]:
    """Return (session, owns): the injected session, or a fresh one we own."""
    if db is not None:
        return db, False
    return SessionLocal(), True


def set_trailer_status(
    db: Session, kind: str, tmdb_id: int, status: str, path: str | None = None
) -> None:
    """Persist a trailer status transition; no-op when the row is missing."""
    for item in _find_items(db, kind, tmdb_id):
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


def _process_job(job: TrailerJob, db: Session | None = None) -> None:
    """Run one trailer job: downloading → ready/failed with DB updates."""
    kind, tmdb_id, url, _title = job
    session, owns = _session_or(db)
    try:
        set_trailer_status(session, kind, tmdb_id, _DOWNLOADING)
    finally:
        if owns:
            session.close()
    dest = trailer_path(kind, tmdb_id)
    ok = _download(url, dest)
    session, owns = _session_or(db)
    try:
        if not _find_items(session, kind, tmdb_id):
            # Deleted while we were downloading: do not leave its ficha behind.
            shutil.rmtree(dest.parent, ignore_errors=True)
        elif ok:
            set_trailer_status(session, kind, tmdb_id, _READY, path=str(dest))
        else:
            set_trailer_status(session, kind, tmdb_id, _FAILED)
        fichas.write_report(session)
    except OSError:
        pass  # the report is informative: never kill the worker over it
    finally:
        _queued.discard((kind, tmdb_id))
        if owns:
            session.close()


def enqueue_trailer(
    kind: str, tmdb_id: int, url: str | None, title: str, db: Session | None = None
) -> bool:
    """Queue a trailer download; False when there is nothing to enqueue.

    A file already on disk is just marked ready. A job already waiting is not
    queued again; a "downloading" row left over by a restart is retried.
    """
    if not url:
        return False
    session, owns = _session_or(db)
    try:
        items = _find_items(session, kind, tmdb_id)
        if not items:
            return False
        dest = trailer_path(kind, tmdb_id)
        if dest.is_file():
            set_trailer_status(session, kind, tmdb_id, _READY, path=str(dest))
            return False
        if all(
            item.trailer_status == _READY
            and (not item.trailer_path or Path(item.trailer_path).is_file())
            for item in items
        ):
            return False
    finally:
        if owns:
            session.close()
    if (kind, tmdb_id) in _queued:
        return False
    _queued.add((kind, tmdb_id))
    _queue.put((kind, tmdb_id, url, title))
    return True


_queue: queue.Queue[TrailerJob | None] = queue.Queue()
_queued: set[tuple[str, int]] = set()
_thread: threading.Thread | None = None


def _worker_loop() -> None:
    """Drain the queue forever; None is the shutdown sentinel."""
    while True:
        job = _queue.get()
        if job is None:
            return
        try:
            _process_job(job)
        except Exception:  # noqa: BLE001 — a lost disk or DB must not end the thread
            logger.exception("Falló la descarga del tráiler %s %s", job[0], job[1])
        finally:
            _queued.discard((job[0], job[1]))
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
