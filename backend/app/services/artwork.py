"""Local artwork cache: posters/backdrops downloaded once to the data volume."""

from __future__ import annotations

from pathlib import Path

import httpx

from app.core.config import get_settings

_ARTWORK_DIRS = ("poster", "backdrop")

# Public HTTP path served by the backend for cached artwork.
ARTWORK_API_PREFIX = "/api/artwork"


def artwork_dir(kind: str) -> Path:
    """Return the on-disk directory for a kind of artwork (poster/backdrop)."""
    if kind not in _ARTWORK_DIRS:
        raise ValueError(f"unknown artwork kind: {kind!r}")
    return Path(get_settings().data_dir) / "artwork" / kind


def _ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def cached_path(kind: str, tmdb_id: int) -> Path:
    """Path where an artwork file lives (or will live) for a TMDB id."""
    return artwork_dir(kind) / f"{kind}-{tmdb_id}.jpg"


def is_cached(kind: str, tmdb_id: int) -> bool:
    """True when the artwork already exists on disk (idempotent skip)."""
    return cached_path(kind, tmdb_id).is_file()


def serve_path(kind: str, tmdb_id: int) -> str:
    """Backend URL that streams the cached artwork (None-safe for callers)."""
    return f"{ARTWORK_API_PREFIX}/{kind}/{kind}-{tmdb_id}.jpg"


def resolved_url(
    remote_url: str | None, kind: str, tmdb_id: int | None
) -> str | None:
    """Local serve path when cached, remote TMDB URL otherwise."""
    if tmdb_id is not None and is_cached(kind, tmdb_id):
        return serve_path(kind, tmdb_id)
    return remote_url


async def download(kind: str, tmdb_id: int, url: str | None) -> Path | None:
    """Fetch an artwork image into the local cache; returns the file path.

    Idempotent: already-cached artwork is skipped (no network round-trip).
    Returns None when the source URL is missing or the download fails.
    """
    if not url:
        return None
    target = cached_path(kind, tmdb_id)
    if target.is_file():
        return target
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.get(url)
            response.raise_for_status()
        _ensure_dir(target.parent)
        target.write_bytes(response.content)
        return target
    except httpx.HTTPError:
        return None
