"""Video streaming helpers (HTTP Range + on-the-fly transcode to browser-safe codecs).

Transcodes audio (AC3/EAC3/MP3) to AAC and legacy video codecs (MPEG-4
Part 2 / Xvid / DivX from old AVIs) to H.264 when the browser cannot
decode them natively.
"""

from __future__ import annotations

import asyncio
import json
import shutil
import subprocess
from collections.abc import AsyncIterator
from functools import lru_cache
from pathlib import Path

from fastapi.responses import FileResponse, StreamingResponse

_CONTENT_TYPES: dict[str, str] = {
    ".mp4": "video/mp4",
    ".m4v": "video/mp4",
    ".mkv": "video/x-matroska",
    ".avi": "video/x-msvideo",
    ".mov": "video/quicktime",
    ".wmv": "video/x-ms-wmv",
}

# Audio codecs most browsers cannot decode natively (no AC3/EAC3 in
# Chrome/Edge/Firefox/Safari; MP3-in-MP4 is not consistently supported).
# These trigger the on-the-fly transcode.
_UNSUPPORTED_AUDIO_CODECS: frozenset[str] = frozenset(
    {
        "ac3",
        "eac3",
        "mp3",
        # Remux-grade audio: WebKit/Safari cannot decode TrueHD/DTS/MLP inside
        # a <video> element either (BDRemux downloads carry these, e.g. Iron
        # Man). They must be transcoded to AAC to be audible at all.
        "truehd",
        "dts",
        "dtshd",
        "dts_es",
        "dts_express",
        "mlp",
    }
)

# Legacy video codecs browsers cannot play. MPEG-4 Part 2 (Xvid/DivX)
# reports as "mpeg4" in ffprobe and is what old AVIs carry.
_UNSUPPORTED_VIDEO_CODECS: frozenset[str] = frozenset(
    {
        "mpeg4",
        "msmpeg4",
        "msmpeg4v2",
        "msmpeg4v3",
        "wmv1",
        "wmv2",
        "wmv3",
        "vc1",
        "rv10",
        "rv20",
        "rv30",
        "rv40",
        "vp6f",
        "vp6",
        "vp7",
    }
)

_AUDIO_BITRATE = "192k"
_CHUNK_SIZE = 64 * 1024
_PROBE_TIMEOUT_SEC = 15


def _bin(name: str) -> str:
    """Path to an ffmpeg-family binary (falls back to PATH lookup)."""
    return shutil.which(name) or name


def content_type_for(path: Path) -> str:
    """Best-effort media type for a video file extension."""
    return _CONTENT_TYPES.get(path.suffix.lower(), "application/octet-stream")


def _audio_codecs(path: Path) -> set[str]:
    """Audio codec names present in a file, via ffprobe (empty on failure)."""
    proc = subprocess.run(
        [
            _bin("ffprobe"),
            "-v",
            "error",
            "-select_streams",
            "a",
            "-show_entries",
            "stream=codec_name",
            "-of",
            "json",
            str(path),
        ],
        capture_output=True,
        text=True,
        timeout=_PROBE_TIMEOUT_SEC,
        check=False,
    )
    if proc.returncode != 0:
        return set()
    try:
        streams = json.loads(proc.stdout).get("streams", [])
    except json.JSONDecodeError:
        return set()
    return {s.get("codec_name") for s in streams if s.get("codec_name")}


_SPANISH_LANGUAGES = frozenset({"spa", "es", "esp", "cas"})


@lru_cache(maxsize=256)
def audio_order(path: str, mtime: int) -> tuple[int, ...]:
    """Audio track indices with the Castilian one first (empty if unknown).

    Castilian beats Latin American Spanish; with no Spanish track the file's
    own order is kept.
    """
    proc = subprocess.run(
        [
            _bin("ffprobe"),
            "-v",
            "error",
            "-select_streams",
            "a",
            "-show_entries",
            "stream_tags=language,title",
            "-of",
            "json",
            path,
        ],
        capture_output=True,
        text=True,
        timeout=_PROBE_TIMEOUT_SEC,
        check=False,
    )
    if proc.returncode != 0:
        return ()
    try:
        streams = json.loads(proc.stdout).get("streams", [])
    except json.JSONDecodeError:
        return ()

    def rank(index: int) -> int:
        tags = streams[index].get("tags", {})
        language = tags.get("language", "").lower()
        title = tags.get("title", "").lower()
        if "latin" in title:
            return 1 if language in _SPANISH_LANGUAGES else 2
        if language in _SPANISH_LANGUAGES or "castellano" in title:
            return 0
        return 2

    indices = list(range(len(streams)))
    if not indices:
        return ()
    best = min(indices, key=rank)
    return (best, *(i for i in indices if i != best))


def preferred_audio(path: Path) -> int:
    """Index of the audio track to play (0 when it cannot be told)."""
    try:
        mtime = int(path.stat().st_mtime)
    except OSError:
        return 0
    order = audio_order(str(path), mtime)
    return order[0] if order else 0


def _video_codecs(path: Path) -> set[str]:
    """Video codec names present in a file, via ffprobe (empty on failure)."""
    proc = subprocess.run(
        [
            _bin("ffprobe"),
            "-v",
            "error",
            "-select_streams",
            "v",
            "-show_entries",
            "stream=codec_name",
            "-of",
            "json",
            str(path),
        ],
        capture_output=True,
        text=True,
        timeout=_PROBE_TIMEOUT_SEC,
        check=False,
    )
    if proc.returncode != 0:
        return set()
    try:
        streams = json.loads(proc.stdout).get("streams", [])
    except json.JSONDecodeError:
        return set()
    return {s.get("codec_name") for s in streams if s.get("codec_name")}


@lru_cache(maxsize=256)
def _needs_audio_transcode(path: str, mtime: int) -> bool:
    """True when the file carries audio the browser cannot decode."""
    return bool(_audio_codecs(Path(path)) & _UNSUPPORTED_AUDIO_CODECS)


@lru_cache(maxsize=256)
def _needs_video_transcode(path: str, mtime: int) -> bool:
    """True when the file carries legacy video the browser cannot decode."""
    return bool(_video_codecs(Path(path)) & _UNSUPPORTED_VIDEO_CODECS)


@lru_cache(maxsize=256)
def _needs_transcode(path: str, mtime: int) -> bool:
    """True when audio or video must be transcoded on the fly."""
    return _needs_audio_transcode(path, mtime) or _needs_video_transcode(path, mtime)


def needs_transcode_for(path: Path) -> bool:
    """True when the browser cannot decode this file natively.

    Used by catalog payloads to expose ``streamable_direct`` (and by the HLS
    warm-up worker to pick which files deserve a cache). Conservative on
    failure: if the file cannot be probed/stat'ed, assume transcode is needed.
    """
    try:
        mtime = int(path.stat().st_mtime)
    except OSError:
        return True
    return _needs_transcode(str(path), mtime)


def _transcode_command(path: Path) -> list[str]:
    """ffmpeg args: re-encode video to H.264 only when required, always AAC audio."""
    mtime = int(path.stat().st_mtime)
    video_args = (
        ["-c:v", "libx264", "-preset", "veryfast", "-crf", "23"]
        if _needs_video_transcode(str(path), mtime)
        else ["-c:v", "copy"]
    )
    return [
        _bin("ffmpeg"),
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(path),
        "-map",
        "0:v:0",
        "-map",
        f"0:a:{preferred_audio(path)}",
        *video_args,
        "-c:a",
        "aac",
        # Downmix to stereo — Safari/iPad cannot decode AAC 5.1 in MP4
        # (video plays, audio silent). Stereo guarantees audible output.
        "-ac",
        "2",
        "-b:a",
        _AUDIO_BITRATE,
        "-movflags",
        "frag_keyframe+empty_moov+default_base_moof",
        "-f",
        "mp4",
        "pipe:1",
    ]


async def _transcode_stream(path: Path) -> AsyncIterator[bytes]:
    """Yield ffmpeg output chunks; terminate the process if the client leaves."""
    proc = await asyncio.create_subprocess_exec(
        *_transcode_command(path),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )
    try:
        stdout = proc.stdout
        assert stdout is not None
        while chunk := await stdout.read(_CHUNK_SIZE):
            yield chunk
    finally:
        # The process may have exited on its own while we were reading
        # (e.g. ffmpeg error) — terminating an already-reaped subprocess
        # raises ProcessLookupError, so only terminate a live one.
        if proc.returncode is None:
            try:
                proc.terminate()
            except ProcessLookupError:
                pass
        await proc.wait()


def stream_video(path: Path) -> FileResponse | StreamingResponse:
    """Serve a video, transcoding unsupported audio/video codecs on the fly.

    Files with browser-safe codecs keep Starlette's native Range support
    (seek/resume). Transcoded files stream a fragmented MP4; note that byte
    range seeking does not apply to the live transcode output.
    """
    try:
        mtime = int(path.stat().st_mtime)
    except OSError:
        mtime = 0
    if _needs_transcode(str(path), mtime):
        return StreamingResponse(
            _transcode_stream(path),
            media_type="video/mp4",
            headers={"Accept-Ranges": "none", "Cache-Control": "no-cache"},
        )
    return FileResponse(
        path,
        media_type=content_type_for(path),
        filename=path.name,
    )
