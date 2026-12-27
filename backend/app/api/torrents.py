"""Torrent downloads, authenticated."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path as FilePath
from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException, Path
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from app.api import library
from app.api.deps import CurrentUser, DbSession
from app.core.config import get_settings
from app.core.tmdb import TMDbError
from app.repositories import settings as repo_settings
from app.services import metadata, scanner, torrents

router = APIRouter(prefix="/torrents", tags=["torrents"])

# qBittorrent treats the word "all" as every torrent: only real hashes get through.
Hash = Annotated[str, Path(pattern=r"^(?:[0-9a-fA-F]{40}|[0-9a-fA-F]{64})$")]


class AddRequest(BaseModel):
    magnet: str | None = Field(default=None, max_length=4000)
    torrent_base64: str | None = Field(default=None, max_length=7_000_000)


class LibraryRequest(BaseModel):
    kind: Literal["movie", "series"]


def _run(action: Callable[..., Any], *args: Any) -> Any:
    try:
        return action(*args)
    except torrents.TorrentError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc


@router.get("")
def list_torrents(user: CurrentUser) -> list[dict]:
    return _run(torrents.list_torrents)


@router.post("", status_code=204)
def add_torrent(req: AddRequest, user: CurrentUser) -> None:
    _run(torrents.add, req.magnet, req.torrent_base64)


@router.post("/{torrent_hash}/pause", status_code=204)
def pause_torrent(torrent_hash: Hash, user: CurrentUser) -> None:
    _run(torrents.pause, torrent_hash)


@router.post("/{torrent_hash}/resume", status_code=204)
def resume_torrent(torrent_hash: Hash, user: CurrentUser) -> None:
    _run(torrents.resume, torrent_hash)


@router.delete("/{torrent_hash}", status_code=204)
def remove_torrent(torrent_hash: Hash, user: CurrentUser, delete_files: bool = False) -> None:
    _run(torrents.remove, torrent_hash, delete_files)


async def _catalog(db: DbSession, root: FilePath, target: FilePath, kind: str) -> None:
    """Add the moved title to the catalog, never at the same time as a scan."""
    async with library._scan_lock:
        if kind == "movie":
            paths = scanner.video_files(target) if target.is_dir() else [target]
            await metadata.scan_and_enrich(db, paths)
        else:
            # The series pass drops what it does not see, so it gets everything.
            await metadata.scan_and_enrich_series(db, scanner.series_structure(root))


@router.post("/{torrent_hash}/library")
async def add_to_library(
    torrent_hash: Hash, req: LibraryRequest, user: CurrentUser, db: DbSession
) -> dict:
    cfg = repo_settings.get(db)
    name = cfg.movies_dir if req.kind == "movie" else cfg.series_dir
    root = FilePath(get_settings().media_path) / name
    try:
        target = await run_in_threadpool(torrents.move_to_library, torrent_hash, root, req.kind)
    except torrents.TorrentError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
    warning = None
    try:
        await _catalog(db, root, target, req.kind)
    except TMDbError as exc:
        warning = f"Ya está en la carpeta, pero sin ficha: {exc}. Escanea la biblioteca."
    return {"name": target.name, "warning": warning}
