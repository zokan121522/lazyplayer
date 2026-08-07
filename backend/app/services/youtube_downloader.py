"""Background YouTube downloader: metadata extraction + queue drained by yt-dlp.

Users paste a YouTube URL; the API extracts the video metadata (title,
description with topic checkpoints, thumbnail) right away so the UI can show
it while the worker downloads the file in the background.
"""

from __future__ import annotations

import queue
import threading
import time
from collections.abc import Callable
from pathlib import Path

from sqlalchemy.orm import Session
from yt_dlp import YoutubeDL

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.repositories import youtube_downloads as repo

# Quality presets offered in the UI, mapped to yt-dlp format selectors.
QUALITY_FORMATS: dict[str, str] = {
    "maxima": "bestvideo+bestaudio/best",
    "1080p": "best[height<=1080]",
    "720p": "best[height<=720]",
    "480p": "best[height<=480]",
    "minima": "worst",
}

# Job: (download_id, url, quality)
YoutubeJob = tuple[int, str, str]

_PENDING = "pending"
_DOWNLOADING = "downloading"
_READY = "ready"
_FAILED = "failed"

_EXTRACT_OPTIONS = {
    "quiet": True,
    "no_warnings": True,
    "noplaylist": True,
    "socket_timeout": 30,
}


def youtube_path(download_id: int) -> Path:
    """Where the downloaded file lives (or will live) for a download id."""
    return Path(get_settings().youtube_dir) / f"{download_id}.mp4"


def extract_metadata(url: str) -> dict | None:
    """Fetch video metadata (title/description/thumbnail) without downloading.

    Returns None when yt-dlp cannot resolve the URL — the caller turns that
    into a 4xx. Description is kept verbatim: it usually holds the study
    checkpoints the user wants to keep.
    """
    try:
        with YoutubeDL({**_EXTRACT_OPTIONS, "skip_download": True}) as ydl:
            info = ydl.extract_info(url, download=False)
    except Exception:  # noqa: BLE001 — yt-dlp wraps errors; surface as None
        return None
    if not info:
        return None
    thumbnails = info.get("thumbnails") or []
    return {
        "title": info.get("title") or url,
        "description": info.get("description"),
        "thumbnail_url": info.get("thumbnail") or (
            thumbnails[-1].get("url") if thumbnails else None
        ),
        "uploader": info.get("uploader"),
        "duration_sec": info.get("duration"),
    }


def enqueue_download(download_id: int, url: str, quality: str) -> None:
    """Queue a background download for an already-created pending row."""
    _queue.put((download_id, url, quality))


def _progress_hook(download_id: int) -> Callable[[dict], None]:
    """Return a yt-dlp hook persisting progress % (1s throttle + floor).

    yt-dlp reports each stream separately (bestvideo+bestaudio merges two
    downloads), so a naive write would let the counter go backwards when the
    audio stream starts. We keep a high-water mark and never persist less
    than what was already stored.
    """
    high_water = 0
    last_flush = float("-inf")  # always persist the first event

    def hook(data: dict) -> None:
        nonlocal high_water, last_flush
        if data.get("status") != "downloading":
            return
        total = data.get("total_bytes") or data.get("total_bytes_estimate")
        if not total:
            return  # fragment/unknown length — nothing to compute
        percent = int((data.get("downloaded_bytes") or 0) * 100 // total)
        high_water = max(high_water, percent)
        now = time.monotonic()
        if now - last_flush < 1.0:
            return
        last_flush = now
        with SessionLocal() as session:
            repo.update_progress(session, download_id, high_water)

    return hook


def _download(url: str, dest: Path, quality: str, download_id: int) -> bool:
    """Download a video with yt-dlp; True when the mp4 landed on disk."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    fmt = QUALITY_FORMATS.get(quality, QUALITY_FORMATS["maxima"])
    options = {
        "format": fmt,
        "outtmpl": str(dest),
        "merge_output_format": "mp4",
        "progress_hooks": [_progress_hook(download_id)],
        **_EXTRACT_OPTIONS,
    }
    try:
        with YoutubeDL(options) as ydl:
            ydl.download([url])
        return dest.is_file()
    except Exception:  # noqa: BLE001 — yt-dlp wraps errors; worker must survive
        return False


def _process_job(job: YoutubeJob) -> None:
    """Run one download job: downloading → ready/failed with DB updates."""
    download_id, url, quality = job
    with SessionLocal() as session:
        repo.update_status(session, download_id, _DOWNLOADING)
        repo.update_progress(session, download_id, 0)

    dest = youtube_path(download_id)
    ok = _download(url, dest, quality, download_id)

    with SessionLocal() as session:
        if ok:
            repo.update_status(session, download_id, _READY, file_path=str(dest))
            repo.update_progress(session, download_id, 100)
        else:
            repo.update_status(
                session,
                download_id,
                _FAILED,
                error="La descarga falló (¿enlace inválido o vídeo restringido?)",
            )


_queue: queue.Queue[YoutubeJob | None] = queue.Queue()
_thread: threading.Thread | None = None


def _worker_loop() -> None:
    """Drain the queue forever; None is the shutdown sentinel."""
    while True:
        job = _queue.get()
        if job is None:
            return
        _process_job(job)
        _queue.task_done()


def start_youtube_worker() -> threading.Thread:
    """Start the background YouTube worker (idempotent).

    Re-enqueues any rows left in pending/downloading by a previous run: the
    queue is in-memory, so a container restart orphans those downloads unless
    we re-queue them here at boot.
    """
    global _thread
    if _thread is not None and _thread.is_alive():
        return _thread
    _requeue_stuck()
    _thread = threading.Thread(target=_worker_loop, daemon=True, name="youtube-worker")
    _thread.start()
    return _thread


def _requeue_stuck() -> None:
    """Re-queue rows orphaned by a previous process (pending/downloading)."""
    try:
        with SessionLocal() as session:
            stuck = repo.list_stuck(session)
    except Exception:  # noqa: BLE001 — boot must not fail on DB hiccups
        return
    for row in stuck:
        _queue.put((row.id, row.url, row.quality))


def stop_youtube_worker() -> None:
    """Signal the worker to stop after draining pending jobs."""
    _queue.put(None)
