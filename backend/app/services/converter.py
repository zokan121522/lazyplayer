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

import json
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
    _PROBE_TIMEOUT_SEC,
    _bin,
    _needs_video_transcode,
    audio_order,
)
from app.models.movie import Movie

logger = logging.getLogger(__name__)

#: Containers that are already browser-safe; everything else is convertible.
_SAFE_CONTAINERS = frozenset({".mp4", ".m4v"})

_STATUS_LOCK = threading.Lock()
_STATUS: dict[int, str] = {}
_ERRORS: dict[int, str] = {}
#: Last known conversion progress (0-100) per movie, for the UI progress bar.
_PROGRESS: dict[int, float] = {}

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


def conversion_progress(movie_id: int) -> float | None:
    """Last known conversion progress (0-100) for a movie; None when unknown."""
    with _STATUS_LOCK:
        progress = _PROGRESS.get(movie_id)
    return None if progress is None else round(progress, 1)


def enqueue_conversion(movie_id: int) -> bool:
    """Queue a movie for MP4 conversion; False when already queued/running."""
    with _STATUS_LOCK:
        if _STATUS.get(movie_id) in ("queued", "running"):
            return False
        _STATUS[movie_id] = "queued"
        _ERRORS.pop(movie_id, None)
        _PROGRESS.pop(movie_id, None)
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
    # The original is deleted afterwards, so every audio track is carried over;
    # the Castilian one goes first and is marked as default.
    order = audio_order(str(source), mtime)
    audio_maps = [arg for i in order for arg in ("-map", f"0:a:{i}")]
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
        *(audio_maps or ["-map", "0:a"]),
        "-disposition:a",
        "0",
        "-disposition:a:0",
        "default",
        *video_args,
        "-c:a",
        "aac",
        # Downmix to stereo: Safari/iPad cannot decode AAC 5.1 (multichannel
        # AAC in MP4 plays video-only in Apple WebKit). Forcing 2 channels
        # keeps the output audible everywhere, not just in VLC/Chrome.
        "-ac",
        "2",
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


def _probe_duration(source: Path) -> float | None:
    """Best-effort total duration in seconds via ffprobe (None on failure)."""
    proc = subprocess.run(
        [
            _bin("ffprobe"),
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "json",
            str(source),
        ],
        capture_output=True,
        text=True,
        timeout=_PROBE_TIMEOUT_SEC,
        check=False,
    )
    if proc.returncode != 0:
        return None
    try:
        duration = float(
            json.loads(proc.stdout).get("format", {}).get("duration") or 0
        )
    except (json.JSONDecodeError, TypeError, ValueError):
        return None
    return duration or None


def _transcode_to_mp4(
    source: Path, part: Path, movie_id: int, total_sec: float | None
) -> None:
    """Run ffmpeg into ``part``, tracking progress; raise RuntimeError on failure."""
    proc = subprocess.Popen(
        _convert_command(source, part) + ["-progress", "pipe:1"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    # stderr is drained on a side thread so a chatty ffmpeg can never fill the
    # pipe while we consume stdout (-loglevel error keeps it tiny anyway).
    stderr_parts: list[str] = []

    def _drain_stderr() -> None:
        assert proc.stderr is not None
        stderr_parts.append(proc.stderr.read())

    reader = threading.Thread(target=_drain_stderr, daemon=True)
    reader.start()
    assert proc.stdout is not None
    for line in proc.stdout:
        _handle_progress_line(movie_id, line, total_sec)
    proc.wait()
    reader.join(timeout=5)
    if proc.returncode != 0 or not part.is_file():
        raise RuntimeError("".join(stderr_parts).strip()[:500] or "ffmpeg failed")


def _handle_progress_line(movie_id: int, line: str, total_sec: float | None) -> None:
    """Parse one ffmpeg ``-progress`` line (key=value) and store the percent."""
    if not total_sec:
        return
    key, _, value = line.strip().partition("=")
    try:
        # ffmpeg 7.x writes MICROseconds into both out_time_us and out_time_ms
        # (verified: out_time_ms=500000 alongside out_time=00:00:00.500000).
        # Dividing out_time_ms by 1_000 would inflate progress 1000x and pin
        # the bar at 100% within seconds, so both keys divide by 1_000_000.
        if key in ("out_time_us", "out_time_ms"):
            out_sec = int(value) / 1_000_000
        else:
            return
    except ValueError:
        return
    _set_progress(movie_id, min(out_sec / total_sec * 100.0, 100.0))


def _set_progress(movie_id: int, percent: float) -> None:
    with _STATUS_LOCK:
        _PROGRESS[movie_id] = percent


def _delete_source(source: Path) -> None:
    """Remove the original file and any HLS cache generated for it."""
    cache_dir = cache_dir_for(source)  # needs the file to pick the audio track
    try:
        source.unlink()
    except OSError:
        logger.warning("Could not delete original %s", source)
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
            _set_status(movie_id, "failed", "Película no encontrada")
            return
        source = Path(movie.file_path)
        if not source.is_file():
            _set_status(movie_id, "failed", "Falta el archivo de vídeo")
            return
        if not needs_conversion(source):
            _set_status(movie_id, "failed", "Ya es un MP4")
            return
        target = source.with_suffix(".mp4")
        part = target.with_name(f"{target.name}.part")
        try:
            if part.exists():
                part.unlink()
            _set_status(movie_id, "running")
            # Always probe the real file: ``movie.duration_sec`` can carry a
            # corrupt value from a bad scanner probe (e.g. 6s for a 100-min
            # movie), which would make the progress bar hit 100% instantly.
            total_sec = _probe_duration(source)
            _transcode_to_mp4(source, part, movie_id, total_sec)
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
        if status == "done":
            _PROGRESS[movie_id] = 100.0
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
