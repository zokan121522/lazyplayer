"""Where everything is stored and how much room is left."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from fastapi import APIRouter, HTTPException

from app.api.deps import CurrentUser, DbSession
from app.core.config import get_settings
from app.repositories import settings as repo_settings

router = APIRouter(prefix="/storage", tags=["storage"])


def _size(folder: Path) -> int:
    total = 0
    for base, _dirs, files in os.walk(folder):
        for name in files:
            try:
                total += os.lstat(os.path.join(base, name)).st_size
            except OSError:
                pass  # removed while we were counting (cache, downloads)
    return total


@router.get("")
def storage(user: CurrentUser, db: DbSession) -> dict:
    settings = get_settings()
    root = Path(settings.media_path)
    if not root.is_dir():
        raise HTTPException(status_code=503, detail="No encuentro el disco: ¿está conectado?")
    cfg = repo_settings.get(db)
    usage = shutil.disk_usage(root)
    groups = {
        "Películas": [cfg.movies_dir],
        "Series": [cfg.series_dir],
        "Originales": ["_Originales"],
        "Torrents": ["_Torrents"],
        "Caché y fichas": [".hls_cache", "_Fichas"],
    }
    parts = [
        {"label": label, "bytes": sum(_size(root / name) for name in names)}
        for label, names in groups.items()
    ]
    parts = [part for part in parts if part["bytes"]]
    counted = sum(part["bytes"] for part in parts)
    parts.append({"label": "Otras cosas", "bytes": max(usage.used - counted, 0)})
    return {
        "path": settings.host_media_path or settings.media_path,
        "total": usage.total,
        "used": usage.used,
        "free": usage.free,
        "parts": parts,
    }
