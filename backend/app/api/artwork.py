"""Serves locally cached artwork (posters/backdrops) to the frontend."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from app.services.artwork import artwork_dir

router = APIRouter(prefix="/artwork", tags=["artwork"])

_SAFE_KINDS = ("poster", "backdrop")


@router.get("/{kind}/{filename}")
def get_artwork(kind: str, filename: str):
    """Stream a cached artwork file; 404 for unknown kinds or missing files.

    The filename is validated to match ``{kind}-{tmdb_id}.jpg`` so the URL
    can never escape the artwork directory (path traversal safe).
    """
    if kind not in _SAFE_KINDS:
        raise HTTPException(status_code=404, detail="Artwork not found")
    path = Path(filename)
    if path.suffix.lower() != ".jpg" or not path.stem.startswith(f"{kind}-"):
        raise HTTPException(status_code=404, detail="Artwork not found")
    tmdb_id = path.stem[len(kind) + 1 :]
    if not tmdb_id.isdigit():
        raise HTTPException(status_code=404, detail="Artwork not found")
    target = artwork_dir(kind) / filename
    if not target.is_file():
        raise HTTPException(status_code=404, detail="Artwork not found")
    return FileResponse(target, media_type="image/jpeg")
