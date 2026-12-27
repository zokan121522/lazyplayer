"""Serves locally cached artwork (posters/backdrops) to the frontend."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from app.services.artwork import ARTWORK_FILES, cached_path

router = APIRouter(prefix="/artwork", tags=["artwork"])

_MEDIA_KINDS = ("movie", "series")


@router.get("/{media_kind}/{tmdb_id}/{kind}.jpg")
def get_artwork(media_kind: str, tmdb_id: int, kind: str):
    """Stream a cached artwork file; 404 for unknown kinds or missing files.

    Every URL part is an allow-listed word or an integer, so the request can
    never escape the fichas folder.
    """
    if media_kind not in _MEDIA_KINDS or kind not in ARTWORK_FILES:
        raise HTTPException(status_code=404, detail="Artwork not found")
    target = cached_path(kind, media_kind, tmdb_id)
    if not target.is_file():
        raise HTTPException(status_code=404, detail="Artwork not found")
    return FileResponse(target, media_type="image/jpeg")
