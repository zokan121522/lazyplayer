"""Library management endpoints (scan + enrich + naming analysis), authenticated."""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.api.deps import CurrentUser, DbSession
from app.core import hls
from app.core.config import get_settings
from app.core.tmdb import TMDbError
from app.repositories import settings as repo_settings
from app.services import analysis, fichas, metadata, scanner

router = APIRouter(prefix="/library", tags=["library"])
logger = logging.getLogger(__name__)
_scan_lock = asyncio.Lock()


async def _scan_once(db: DbSession) -> dict:
    """Run a scan unless one is already running (two would step on each other)."""
    if _scan_lock.locked():
        raise HTTPException(status_code=409, detail="Ya hay un escaneo en marcha")
    async with _scan_lock:
        return await _scan_all(db)


async def _scan_all(db: DbSession) -> dict:
    """Scan movies + series using the persisted settings and enrich with TMDB."""
    cfg = repo_settings.get(db)
    root = Path(get_settings().media_path)

    # An unplugged drive can leave an empty mount point behind: never write there.
    if not any((root / name).is_dir() for name in (cfg.movies_dir, cfg.series_dir)):
        raise HTTPException(
            status_code=503,
            detail="No encuentro las carpetas de películas y series: ¿está el disco conectado?",
        )
    movie_paths = scanner.video_files(root / cfg.movies_dir)
    series_entries = scanner.series_structure(root / cfg.series_dir)
    try:
        created, updated = await metadata.scan_and_enrich(db, movie_paths)
        series_count, episodes_created, episodes_updated, removed = (
            await metadata.scan_and_enrich_series(db, series_entries)
        )
    except TMDbError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    try:
        fichas.write_report(db)
    except OSError:
        logger.warning("No se pudo escribir el informe de fichas")
    hls_warmup = _enqueue_hls_warmup(movie_paths, series_entries)
    return {
        "scanned": len(movie_paths),
        "created": created,
        "updated": updated,
        "series": series_count,
        "episodes_created": episodes_created,
        "episodes_updated": episodes_updated,
        "series_removed": removed,
        "hls_warmup_queued": hls_warmup,
    }


def _enqueue_hls_warmup(
    movie_paths: list[Path], series_entries: list[dict]
) -> int:
    """Queue HLS cache generation for catalog files that need transcoding."""
    sources = list(movie_paths)
    for entry in series_entries:
        sources.extend(ep["path"] for ep in entry.get("episodes", []))
    return sum(1 for path in sources if hls.enqueue_warmup(path))


@router.post("/scan")
async def scan_library(db: DbSession, user: CurrentUser) -> dict:
    """Scan the configured movie and series folders, enriching new content."""
    return await _scan_once(db)


@router.post("/enrich")
async def enrich_library(db: DbSession, user: CurrentUser) -> dict:
    """Re-scan everything and refresh metadata/artwork from TMDB."""
    return await _scan_once(db)


class RenameRequest(BaseModel):
    path: str
    new_name: str


def _media_roots(db: DbSession) -> tuple[Path, Path]:
    """Resolve the configured movies and series roots under the media path."""
    cfg = repo_settings.get(db)
    root = Path(get_settings().media_path)
    return root / cfg.movies_dir, root / cfg.series_dir


@router.get("/analysis")
async def analyze_library(db: DbSession, user: CurrentUser) -> dict:
    """Detect naming/structure issues in the movies and series folders."""
    movies_root, series_root = _media_roots(db)
    issues = analysis.analyze_media(db, movies_root, series_root)
    return {"issues": issues, "count": len(issues)}


@router.post("/rename")
async def rename_library(req: RenameRequest, db: DbSession, user: CurrentUser) -> dict:
    """Rename a file/folder on disk and keep movie/series/episode rows in sync."""
    root = Path(get_settings().media_path)
    try:
        return analysis.rename_media(db, root, req.path, req.new_name)
    except analysis.RenameError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
