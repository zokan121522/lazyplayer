"""Video streaming helpers (HTTP Range + on-the-fly AC3/EAC3 to AAC transcode)."""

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
# Chrome/Edge/Firefox/Safari). These trigger the on-the-fly transcode.
_UNSUPPORTED_AUDIO_CODECS: frozenset[str] = frozenset({"ac3", "eac3"})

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


@lru_cache(maxsize=256)
def _needs_audio_transcode(path: str, mtime: int) -> bool:
    """True when the file carries audio the browser cannot decode."""
    return bool(_audio_codecs(Path(path)) & _UNSUPPORTED_AUDIO_CODECS)


def _transcode_command(path: Path) -> list[str]:
    """ffmpeg args: copy video, convert audio to AAC, fragmented MP4 to stdout."""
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
        "0:a:0",
        "-c:v",
        "copy",
        "-c:a",
        "aac",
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
        proc.terminate()
        await proc.wait()


def stream_video(path: Path) -> FileResponse | StreamingResponse:
    """Serve a video, transcoding unsupported audio (AC3/EAC3) to AAC on the fly.

    Files with browser-safe audio keep Starlette's native Range support
    (seek/resume). Transcoded files stream a fragmented MP4; note that byte
    range seeking does not apply to the live transcode output.
    """
    try:
        mtime = int(path.stat().st_mtime)
    except OSError:
        mtime = 0
    if _needs_audio_transcode(str(path), mtime):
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
