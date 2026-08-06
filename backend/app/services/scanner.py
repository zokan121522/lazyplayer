"""Library scanner: locate video files under the media root."""

from __future__ import annotations

from pathlib import Path

from app.core.config import get_settings

VIDEO_EXTENSIONS: frozenset[str] = frozenset(
    {".mp4", ".mkv", ".avi", ".mov", ".m4v", ".wmv"}
)


def video_files(root: str | Path) -> list[Path]:
    """Return every video file under ``root``, sorted by path."""
    root_path = Path(root)
    if not root_path.exists():
        return []
    return [
        p
        for p in sorted(root_path.rglob("*"))
        if p.is_file() and p.suffix.lower() in VIDEO_EXTENSIONS
    ]


def scan_library() -> list[Path]:
    """Scan the configured media path for video files."""
    settings = get_settings()
    return video_files(settings.media_path)
