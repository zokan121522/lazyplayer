"""Library management endpoints (scan + enrich + naming analysis), authenticated."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.api.deps import CurrentUser, DbSession
from app.core import hls
from app.core.config import get_settings
from app.repositories import settings as repo_settings
from app.services import analysis, metadata, scanner

router = APIRouter(prefix="/library", tags=["library"])


async def _scan_all(db: DbSession) -> dict:
    """Scan movies + series using the persisted settings and enrich with TMDB."""
    cfg = repo_settings.get(db)
    root = Path(get_settings().media_path)

    movie_paths = scanner.video_files(root / cfg.movies_dir)
    created, updated = await metadata.scan_and_enrich(db, movie_paths)

    series_entries = scanner.series_structure(root / cfg.series_dir)
    series_count, episodes_created, episodes_updated, removed = (
        await metadata.scan_and_enrich_series(db, series_entries)
    )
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
    return await _scan_all(db)


@router.post("/enrich")
async def enrich_library(db: DbSession, user: CurrentUser) -> dict:
    """Re-scan everything and refresh metadata/artwork from TMDB."""
    return await _scan_all(db)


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
