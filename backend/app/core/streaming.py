"""Video streaming helpers (HTTP Range support via Starlette)."""

from __future__ import annotations

from pathlib import Path

from fastapi.responses import FileResponse

_CONTENT_TYPES: dict[str, str] = {
    ".mp4": "video/mp4",
    ".m4v": "video/mp4",
    ".mkv": "video/x-matroska",
    ".avi": "video/x-msvideo",
    ".mov": "video/quicktime",
    ".wmv": "video/x-ms-wmv",
}


def content_type_for(path: Path) -> str:
    """Best-effort media type for a video file extension."""
    return _CONTENT_TYPES.get(path.suffix.lower(), "application/octet-stream")


def stream_video(path: Path) -> FileResponse:
    """Build a FileResponse that honors HTTP Range requests (seek/resume).

    Starlette's FileResponse natively supports the ``Range`` header, which is
    what browsers use to seek and to resume playback after a pause/reload.
    """
    return FileResponse(
        path,
        media_type=content_type_for(path),
        filename=path.name,
    )
