"""Library management endpoints (scan + enrich), authenticated."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter

from app.api.deps import CurrentUser, DbSession
from app.core.config import get_settings
from app.repositories import settings as repo_settings
from app.services import metadata, scanner

router = APIRouter(prefix="/library", tags=["library"])


async def _scan_all(db: DbSession) -> dict:
    """Scan movies + series using the persisted settings and enrich with TMDB."""
    cfg = repo_settings.get(db)
    root = Path(get_settings().media_path)

    movie_paths = scanner.video_files(root / cfg.movies_dir)
    created, updated = await metadata.scan_and_enrich(db, movie_paths)

    series_entries = scanner.series_structure(root / cfg.series_dir)
    series_count, episodes_created, episodes_updated = (
        await metadata.scan_and_enrich_series(db, series_entries)
    )
    return {
        "scanned": len(movie_paths),
        "created": created,
        "updated": updated,
        "series": series_count,
        "episodes_created": episodes_created,
        "episodes_updated": episodes_updated,
    }


@router.post("/scan")
async def scan_library(db: DbSession, user: CurrentUser) -> dict:
    """Scan the configured movie and series folders, enriching new content."""
    return await _scan_all(db)


@router.post("/enrich")
async def enrich_library(db: DbSession, user: CurrentUser) -> dict:
    """Re-scan everything and refresh metadata/artwork from TMDB."""
    return await _scan_all(db)
