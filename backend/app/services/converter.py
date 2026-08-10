"""Background MP4 conversion for non-browser-safe media.

Files that need transcoding (AC3/EAC3/MP3 audio, legacy video) can be
converted ONCE to a browser-safe MP4 so they play direct forever — no HLS
cache and no live transcode involved. The conversion worker mirrors the
HLS warm-up pattern: a single daemon thread drains a queue, one ffmpeg at
a time.

The command is smart:
- h264 video (e.g. MKV/AC3): remux ``-c:v copy -c:a aac`` — fast, the video
  stream is copied untouched (zero quality loss)
- legacy video (e.g. AVI/MPEG4): transcode ``-c:v libx264 -c:a aac``

Output lands at ``<name>.mp4.part``, is atomically renamed to ``<name>.mp4``,
the DB row is repointed to the new file, the original file is deleted and any
stale HLS cache for the old path is removed. Conversion is destructive — the
client must confirm before enqueuing (the UI shows a confirmation dialog).
"""

from __future__ import annotations

import logging
import os
import queue
import shutil
import subprocess
import threading
from pathlib import Path

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.hls import cache_dir_for
from app.core.streaming import (
    _AUDIO_BITRATE,
    _bin,
    _needs_video_transcode,
)
from app.models.movie import Movie

logger = logging.getLogger(__name__)

#: Containers that are already browser-safe; everything else is convertible.
_SAFE_CONTAINERS = frozenset({".mp4", ".m4v"})

_STATUS_LOCK = threading.Lock()
_STATUS: dict[int, str] = {}
_ERRORS: dict[int, str] = {}

_queue: queue.Queue[int | None] = queue.Queue()
_thread: threading.Thread | None = None


def needs_conversion(path: Path) -> bool:
    """True when the file is not already a browser-safe MP4/M4V container."""
    return path.suffix.lower() not in _SAFE_CONTAINERS


def conversion_status(movie_id: int) -> str:
    """Latest conversion state for a movie (idle/queued/running/done/failed)."""
    with _STATUS_LOCK:
        return _STATUS.get(movie_id, "idle")


def conversion_error(movie_id: int) -> str | None:
    """Last conversion error message for a movie (None when none)."""
    with _STATUS_LOCK:
        return _ERRORS.get(movie_id)


def enqueue_conversion(movie_id: int) -> bool:
    """Queue a movie for MP4 conversion; False when already queued/running."""
    with _STATUS_LOCK:
        if _STATUS.get(movie_id) in ("queued", "running"):
            return False
        _STATUS[movie_id] = "queued"
        _ERRORS.pop(movie_id, None)
    _queue.put(movie_id)
    return True


def _convert_command(source: Path, out_path: Path) -> list[str]:
    """ffmpeg args producing a browser-safe MP4 (copy video when already h264)."""
    mtime = int(source.stat().st_mtime)
    video_args = (
        ["-c:v", "libx264", "-preset", "veryfast", "-crf", "23"]
        if _needs_video_transcode(str(source), mtime)
        else ["-c:v", "copy"]
    )
    return [
        _bin("ffmpeg"),
        "-hide_banner",
        "-loglevel",
        "error",
        "-nostdin",
        "-y",
        "-i",
        str(source),
        "-map",
        "0:v:0",
        "-map",
        "0:a:0",
        *video_args,
        "-c:a",
        "aac",
        "-b:a",
        _AUDIO_BITRATE,
        "-movflags",
        "+faststart",
        # The output lands at ``<name>.mp4.part`` for atomic replace; ffmpeg
        # infers the container from the extension, so force MP4 explicitly or
        # it aborts with "Unable to choose an output format".
        "-f",
        "mp4",
        str(out_path),
    ]


def _transcode_to_mp4(source: Path, part: Path) -> None:
    """Run ffmpeg into ``part``; raise RuntimeError with stderr on failure."""
    proc = subprocess.run(
        _convert_command(source, part),
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0 or not part.is_file():
        raise RuntimeError(proc.stderr.strip()[:500] or "ffmpeg failed")


def _delete_source(source: Path) -> None:
    """Remove the original file and any HLS cache generated for it."""
    try:
        source.unlink()
    except OSError:
        logger.warning("Could not delete original %s", source)
    cache_dir = cache_dir_for(source)
    if cache_dir.exists():
        shutil.rmtree(cache_dir, ignore_errors=True)


def _finalize(session, movie: Movie, source: Path, target: Path, part: Path) -> None:
    """Atomically publish the MP4, repoint the DB row and delete the original."""
    os.replace(part, target)
    movie.file_path = str(target)
    movie.file_name = target.name
    session.commit()
    _delete_source(source)


def _run_conversion(movie_id: int) -> None:
    """Convert one movie; destructive (deletes the original) on success."""
    session = SessionLocal()
    try:
        movie = session.get(Movie, movie_id)
        if movie is None:
            _set_status(movie_id, "failed", "Movie not found")
            return
        source = Path(movie.file_path)
        if not source.is_file():
            _set_status(movie_id, "failed", "Media file missing")
            return
        if not needs_conversion(source):
            _set_status(movie_id, "failed", "Already an MP4")
            return
        target = source.with_suffix(".mp4")
        part = target.with_name(f"{target.name}.part")
        try:
            if part.exists():
                part.unlink()
            _set_status(movie_id, "running")
            _transcode_to_mp4(source, part)
            _finalize(session, movie, source, target, part)
            _set_status(movie_id, "done")
        except Exception as exc:  # noqa: BLE001 — worker must survive
            logger.exception("Conversion failed for movie %s", movie_id)
            _set_status(movie_id, "failed", str(exc)[:500])
            if part.exists():
                part.unlink(missing_ok=True)
    finally:
        session.close()


def _set_status(movie_id: int, status: str, error: str | None = None) -> None:
    with _STATUS_LOCK:
        _STATUS[movie_id] = status
        if error is None:
            _ERRORS.pop(movie_id, None)
        else:
            _ERRORS[movie_id] = error


def _worker_loop() -> None:
    """Drain the conversion queue forever; None is the shutdown sentinel."""
    while True:
        movie_id = _queue.get()
        if movie_id is None:
            return
        try:
            _run_conversion(movie_id)
        finally:
            _queue.task_done()


def start_conversion_worker() -> threading.Thread:
    """Start the background conversion worker (idempotent)."""
    global _thread
    if _thread is not None and _thread.is_alive():
        return _thread
    _thread = threading.Thread(
        target=_worker_loop, daemon=True, name="conversion-worker"
    )
    _thread.start()
    return _thread


def stop_conversion_worker() -> None:
    """Signal the conversion worker to stop after draining pending work."""
    _queue.put(None)
