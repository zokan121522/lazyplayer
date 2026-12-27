"""Local artwork cache: poster and backdrop stored in each title's ficha folder."""

from __future__ import annotations

from pathlib import Path

import httpx

from app.services import fichas

ARTWORK_FILES = {"poster": "caratula.jpg", "backdrop": "fondo.jpg"}

# Public HTTP path served by the backend for cached artwork.
ARTWORK_API_PREFIX = "/api/artwork"


def cached_path(kind: str, media_kind: str, tmdb_id: int) -> Path:
    """Path where an artwork file lives (or will live) for a TMDB id."""
    return fichas.folder(media_kind, tmdb_id) / ARTWORK_FILES[kind]


def resolved_url(
    remote_url: str | None, kind: str, media_kind: str, tmdb_id: int | None
) -> str | None:
    """Local serve path when cached, remote TMDB URL otherwise."""
    if tmdb_id is not None and cached_path(kind, media_kind, tmdb_id).is_file():
        return f"{ARTWORK_API_PREFIX}/{media_kind}/{tmdb_id}/{kind}.jpg"
    return remote_url


async def download(
    kind: str, media_kind: str, tmdb_id: int, url: str | None
) -> Path | None:
    """Fetch an artwork image into the ficha folder; returns the file path.

    Idempotent: already-cached artwork is skipped (no network round-trip).
    Returns None when the source URL is missing or the download fails.
    """
    if not url:
        return None
    target = cached_path(kind, media_kind, tmdb_id)
    if target.is_file():
        return target
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.get(url)
            response.raise_for_status()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(response.content)
        return target
    except (httpx.HTTPError, OSError):
        return None
