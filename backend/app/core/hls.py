"""HLS cache for media that needs on-the-fly transcode.

Files whose codecs are not browser-safe (AC3/EAC3/MP3 audio, legacy video)
are converted ONCE to a VOD HLS playlist (fragmented MP4 segments) and cached
under ``HLS_CACHE_DIR``. Serving static segments from disk keeps Starlette's
native Range support, so seeking works everywhere (Safari native HLS, Chrome/
Firefox via hls.js) instead of the buffered-only seek of a live transcode.

Generation happens lazily in a background thread on first request; the normal
``stream_video`` live-transcode path stays as a graceful fallback while the
cache is being built (first playback may buffer, subsequent ones seek fully).
"""

from __future__ import annotations

import hashlib
import logging
import os
import queue
import re
import shutil
import subprocess
import threading
from pathlib import Path

from app.core.config import get_settings
from app.core.streaming import (
    _AUDIO_BITRATE,
    _bin,
    _needs_video_transcode,
    needs_transcode_for,
    preferred_audio,
)

logger = logging.getLogger(__name__)

#: ffmpeg writes one init segment (fMP4) plus numbered media segments.
#: Only these exact names are ever served back to clients (path-traversal guard).
_SEGMENT_NAME_RE = re.compile(r"^(?:seg_\d{5}\.m4s|init\.mp4)$")

#: URI references inside the playlist: plain segment lines and #EXT-X-MAP.
_PLAIN_SEGMENT_RE = re.compile(r"^seg_\d{5}\.m4s$")
_MAP_URI_RE = re.compile(r'^(#EXT-X-MAP:URI=")([^"]+)(")$')

#: Segment length in seconds; the seek granularity the player can jump to.
_SEGMENT_SECONDS = "10"

_LOCK = threading.Lock()
_GENERATING: set[str] = set()


def _cache_key(source: Path) -> str:
    """Stable, content-addressed directory name for a media file."""
    return hashlib.sha256(str(source).encode("utf-8")).hexdigest()[:16]


def cache_dir_for(source: Path) -> Path:
    """Directory where the HLS cache for ``source`` lives (per source)."""
    name = _cache_key(source)
    # Caches built from the first track are wrong when another one is preferred.
    track = preferred_audio(source)
    if track:
        name = f"{name}-a{track}"
    return Path(get_settings().hls_cache_dir) / name


def manifest_path_for(source: Path) -> Path:
    """Path of the cached VOD playlist for ``source``."""
    return cache_dir_for(source) / "index.m3u8"


def manifest_is_ready(source: Path) -> bool:
    """True when a complete, non-stale playlist exists for ``source``.

    Freshness is derived from mtimes: the manifest (written last by ffmpeg)
    must be at least as new as the source file. Generation writes into a
    sibling ``.tmp`` directory and atomically renames it over the final one,
    so a present final directory always means a complete output.
    """
    if not source.is_file():
        return False
    try:
        src_mtime = int(source.stat().st_mtime)
        manifest = manifest_path_for(source)
        return manifest.is_file() and int(manifest.stat().st_mtime) >= src_mtime
    except OSError:
        return False


def ensure_hls_manifest(source: Path) -> Path | None:
    """Return the playlist path when ready, or kick off generation and return None.

    Generation is fire-and-forget in a daemon thread, guarded so the same
    source is only converted once at a time (across requests).
    """
    if manifest_is_ready(source):
        return manifest_path_for(source)
    key = str(source)
    with _LOCK:
        if key in _GENERATING:
            return None
        _GENERATING.add(key)
    threading.Thread(target=_generate, args=(source,), daemon=True).start()
    return None


def _hls_command(source: Path, out_dir: Path) -> list[str]:
    """ffmpeg args producing a VOD fMP4 HLS playlist for the source.

    Mirrors the live transcode decisions: video is copied when it is already
    browser-safe and re-encoded to H.264 otherwise; audio always becomes AAC.
    """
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
        "-i",
        str(source),
        "-map",
        "0:v:0",
        "-map",
        f"0:a:{preferred_audio(source)}",
        *video_args,
        "-c:a",
        "aac",
        # Downmix to stereo — Safari/iPad cannot decode AAC 5.1 in MP4
        # (video plays, audio silent). Stereo guarantees audible output.
        "-ac",
        "2",
        "-b:a",
        _AUDIO_BITRATE,
        "-f",
        "hls",
        "-hls_time",
        _SEGMENT_SECONDS,
        "-hls_playlist_type",
        "vod",
        "-hls_segment_type",
        "fmp4",
        "-hls_flags",
        "independent_segments+temp_file",
        "-hls_segment_filename",
        str(out_dir / "seg_%05d.m4s"),
        str(out_dir / "index.m3u8"),
    ]


def _generate(source: Path) -> None:
    """Convert ``source`` to HLS in a temp dir, then atomically publish it."""
    key = str(source)
    final_dir = cache_dir_for(source)
    tmp_dir = final_dir.with_name(f"{final_dir.name}.tmp")
    try:
        if tmp_dir.exists():
            shutil.rmtree(tmp_dir)
        tmp_dir.mkdir(parents=True, exist_ok=True)
        proc = subprocess.run(
            _hls_command(source, tmp_dir),
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            logger.warning(
                "HLS generation failed for %s: %s", source, proc.stderr.strip()
            )
            return
        if not (tmp_dir / "index.m3u8").is_file():
            logger.warning("HLS generation produced no manifest for %s", source)
            return
        if final_dir.exists():
            shutil.rmtree(final_dir)
        os.replace(tmp_dir, final_dir)
        logger.info("HLS cache ready for %s", source)
    except Exception:  # never let a background thread die loudly
        logger.exception("Unexpected HLS generation error for %s", source)
    finally:
        with _LOCK:
            _GENERATING.discard(key)


def is_segment_name(name: str) -> bool:
    """True when ``name`` is one of the files ffmpeg emits for this cache."""
    return bool(_SEGMENT_NAME_RE.match(name))


def playback_flags(file_path: str | Path | None) -> tuple[bool, bool]:
    """(streamable_direct, hls_ready) for a media file, safe on missing files.

    ``streamable_direct`` means the browser decodes the file natively, so the
    client should stream it direct (like downloads) instead of via HLS.
    ``hls_ready`` means the cached HLS playlist exists, so the client can use
    seekable HLS playback instead of the live transcode stream.
    """
    path = Path(file_path) if file_path else None
    if path is None or not path.is_file():
        return True, False
    return not needs_transcode_for(path), manifest_is_ready(path)


def segment_path(source: Path, name: str) -> Path | None:
    """Resolve a requested segment name inside the cache dir (safe only)."""
    if not is_segment_name(name):
        return None
    return cache_dir_for(source) / name


def render_manifest(manifest: Path, segment_base: str, token: str | None) -> str:
    """Rewrite the cached playlist so every URI resolves to the API.

    The stored playlist uses bare relative names (``seg_00000.m4s``,
    ``#EXT-X-MAP:URI="init.mp4"``). Clients resolve them against the URL they
    fetched the playlist from — which would land outside the stream routes —
    so each URI is made absolute to ``segment_base``. The auth token is
    appended so native (Safari) HLS, which cannot send headers, still gets
    authorized segment requests.
    """
    suffix = f"?token={token}" if token else ""
    out: list[str] = []
    for line in manifest.read_text(encoding="utf-8").splitlines():
        map_match = _MAP_URI_RE.match(line)
        if map_match:
            out.append(
                f'{map_match.group(1)}{segment_base}/{map_match.group(2)}'
                f'{suffix}{map_match.group(3)}'
            )
            continue
        if _PLAIN_SEGMENT_RE.match(line.strip()):
            out.append(f"{segment_base}/{line.strip()}{suffix}")
            continue
        out.append(line)
    return "\n".join(out) + "\n"


# --- Background HLS warm-up worker -----------------------------------------
#
# The library scan enqueues every media file that needs transcoding; a single
# daemon thread (one ffmpeg at a time, so the host CPU is never saturated)
# converts them to the cached HLS playlist in the background. First playback
# of a title falls back to the live transcode stream; subsequent ones serve
# static segments (seekable, generous buffer).

_warmup_queue: queue.Queue[Path | None] = queue.Queue()
_warmup_thread: threading.Thread | None = None


def enqueue_warmup(source: Path) -> bool:
    """Queue ``source`` for HLS cache generation (skips ready/in-flight files).

    Only files the browser cannot decode natively are queued: browser-safe
    files play direct and never need a cache. Returns True when queued.
    """
    if not source.is_file() or manifest_is_ready(source):
        return False
    if not needs_transcode_for(source):
        return False
    key = str(source)
    with _LOCK:
        if key in _GENERATING:
            return False
        _GENERATING.add(key)
    _warmup_queue.put(source)
    return True


def _warmup_loop() -> None:
    """Drain the warm-up queue forever; None is the shutdown sentinel."""
    while True:
        source = _warmup_queue.get()
        if source is None:
            return
        try:
            _generate(source)
        finally:
            _warmup_queue.task_done()


def start_warmup_worker() -> threading.Thread:
    """Start the background HLS warm-up worker (idempotent)."""
    global _warmup_thread
    if _warmup_thread is not None and _warmup_thread.is_alive():
        return _warmup_thread
    _warmup_thread = threading.Thread(
        target=_warmup_loop, daemon=True, name="hls-warmup"
    )
    _warmup_thread.start()
    return _warmup_thread


def stop_warmup_worker() -> None:
    """Signal the warm-up worker to stop after draining pending work."""
    _warmup_queue.put(None)
