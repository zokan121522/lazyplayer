"""YouTube downloads API: create/list/delete + streaming of finished files."""

from __future__ import annotations

import subprocess
from pathlib import Path

from fastapi import APIRouter, HTTPException

from app.api.deps import CurrentUser, DbSession, StreamUser
from app.core.config import get_settings
from app.core.streaming import stream_video
from app.repositories import youtube_categories as cat_repo
from app.repositories import youtube_downloads as repo
from app.schemas.movie import ProgressUpdate
from app.schemas.youtube import (
    DownloadCategoryAssign,
    DownloadCategoryCreate,
    DownloadCategoryUpdate,
    YoutubeDownloadCreate,
    YoutubeDownloadOut,
    category_payload,
    youtube_payload,
)
from app.services.youtube_downloader import (
    enqueue_download,
    extract_metadata,
)

router = APIRouter(prefix="/youtube", tags=["youtube"])

_READY = "ready"

_IMPORT_EXTENSIONS = {".mp4", ".mkv", ".webm", ".avi", ".mov", ".m4v"}


def _video_files(root: Path) -> list[Path]:
    """Sorted video files directly inside root (case-insensitive suffixes)."""
    return sorted(
        path
        for path in root.iterdir()
        if path.is_file() and path.suffix.lower() in _IMPORT_EXTENSIONS
    )


def _probe_duration(path: Path) -> int | None:
    """Best-effort media duration via ffprobe (None on any failure)."""
    try:
        result = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(path),
            ],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        return int(float(result.stdout.strip()))
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


@router.post("/import")
def import_existing_files(db: DbSession, user: CurrentUser) -> dict:
    """Import video files already present in youtube_dir as ready rows."""
    root = Path(get_settings().youtube_dir)
    if not root.is_dir():
        return {"imported": 0, "skipped": 0, "items": []}
    known = repo.list_file_paths(db)
    items: list[dict] = []
    skipped = 0
    for path in _video_files(root):
        if str(path) in known:
            skipped += 1
            continue
        row = repo.create_ready_import(
            db,
            url=f"reimportado://{path.name}",
            title=f"Vídeo {path.stem}",
            file_path=str(path),
            duration_sec=_probe_duration(path),
        )
        items.append(youtube_payload(row))
    return {"imported": len(items), "skipped": skipped, "items": items}


@router.post("/downloads", status_code=201)
def create_download(body: YoutubeDownloadCreate, db: DbSession, user: CurrentUser) -> dict:
    """Fetch metadata for a URL and enqueue its background download.

    The description (topic checkpoints) is captured up front so the client can
    render it immediately, before the worker finishes the video.
    """
    meta = extract_metadata(body.url)
    if meta is None:
        raise HTTPException(
            status_code=422, detail="No se pudo leer el vídeo. ¿El enlace es válido?"
        )
    row = repo.create(
        db,
        url=body.url,
        title=meta["title"],
        quality=body.quality,
        description=meta["description"],
        thumbnail_url=meta["thumbnail_url"],
        uploader=meta["uploader"],
        duration_sec=meta["duration_sec"],
    )
    enqueue_download(row.id, body.url, body.quality)
    return youtube_payload(row)


@router.get("/downloads")
def list_downloads(db: DbSession, user: CurrentUser) -> list[dict]:
    """All downloads, newest first, with caller-scoped watch progress."""
    rows = repo.list_all(db)
    progress = repo.get_progress_map(db, user.id, [r.id for r in rows])
    return [youtube_payload(row, progress.get(row.id, 0)) for row in rows]


@router.get("/downloads/{download_id}")
def get_download(download_id: int, db: DbSession, user: CurrentUser) -> dict:
    """A single download (used by the player page)."""
    row = repo.get_by_id(db, download_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Descarga no encontrada")
    return youtube_payload(row, repo.get_progress(db, user.id, download_id))


@router.post("/downloads/{download_id}/progress", response_model=YoutubeDownloadOut)
def save_download_progress(
    download_id: int, body: ProgressUpdate, db: DbSession, user: CurrentUser
) -> dict:
    """Persist the caller's watch progress (and optionally media duration)."""
    row = repo.get_by_id(db, download_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Descarga no encontrada")
    repo.upsert_progress(
        db, user.id, download_id, body.progress_sec, body.duration_sec
    )
    return youtube_payload(row, body.progress_sec)


@router.delete("/downloads/{download_id}", status_code=204)
def delete_download(download_id: int, db: DbSession, user: CurrentUser) -> None:
    """Delete a download and its file on disk (when present)."""
    row = repo.get_by_id(db, download_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Descarga no encontrada")
    if row.file_path:
        try:
            Path(row.file_path).unlink(missing_ok=True)
        except OSError:
            pass
    repo.delete(db, download_id)


@router.post("/downloads/{download_id}/retry")
def retry_download(download_id: int, db: DbSession, user: CurrentUser) -> dict:
    """Re-enqueue a download that never finished (pending/downloading/failed).

    The worker queue lives in memory, so downloads left mid-flight after a
    restart stay stuck forever. This resets the row to pending and queues it
    again with the URL and quality stored at creation time.
    """
    row = repo.get_by_id(db, download_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Descarga no encontrada")
    if row.status == _READY:
        raise HTTPException(status_code=409, detail="La descarga ya está completa")
    # Drop any partial file so yt-dlp starts clean.
    if row.file_path:
        try:
            Path(row.file_path).unlink(missing_ok=True)
        except OSError:
            pass
    row = repo.retry(db, download_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Descarga no encontrada")
    enqueue_download(row.id, row.url, row.quality)
    return youtube_payload(row)


@router.put("/downloads/{download_id}/category")
def assign_category(
    download_id: int, body: DownloadCategoryAssign, db: DbSession, user: CurrentUser
) -> dict:
    """Assign a category to a download (None clears it)."""
    if repo.get_by_id(db, download_id) is None:
        raise HTTPException(status_code=404, detail="Descarga no encontrada")
    if body.category_id is not None and cat_repo.get_by_id(db, body.category_id) is None:
        raise HTTPException(status_code=404, detail="Categoría no encontrada")
    repo.update_category(db, download_id, body.category_id)
    row = repo.get_by_id(db, download_id)
    return youtube_payload(row, repo.get_progress(db, user.id, download_id))


@router.get("/categories")
def list_categories(db: DbSession, user: CurrentUser) -> list[dict]:
    """All categories, alphabetical by name."""
    return [category_payload(cat) for cat in cat_repo.list_all(db)]


@router.post("/categories", status_code=201)
def create_category(
    body: DownloadCategoryCreate, db: DbSession, user: CurrentUser
) -> dict:
    """Create a new category; 409 when the name already exists."""
    name = body.name.strip()
    if cat_repo.get_by_name(db, name) is not None:
        raise HTTPException(status_code=409, detail="Ya existe una categoría con ese nombre")
    return category_payload(cat_repo.create(db, name=name, color=body.color))


@router.patch("/categories/{category_id}")
def update_category(
    category_id: int, body: DownloadCategoryUpdate, db: DbSession, user: CurrentUser
) -> dict:
    """Rename/recolor a category."""
    existing = cat_repo.get_by_name(db, body.name.strip())
    if existing is not None and existing.id != category_id:
        raise HTTPException(status_code=409, detail="Ya existe una categoría con ese nombre")
    row = cat_repo.rename(
        db, category_id, name=body.name.strip(), color=body.color
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Categoría no encontrada")
    return category_payload(row)


@router.delete("/categories/{category_id}", status_code=204)
def delete_category(
    category_id: int, db: DbSession, user: CurrentUser
) -> None:
    """Delete a category; its downloads fall back to no category."""
    if not cat_repo.delete(db, category_id):
        raise HTTPException(status_code=404, detail="Categoría no encontrada")


@router.get("/downloads/{download_id}/stream")
def stream_download(download_id: int, db: DbSession, user: StreamUser):
    """Stream a finished download; 404 unless the file is ready."""
    row = repo.get_by_id(db, download_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Descarga no encontrada")
    if row.status != _READY or not row.file_path:
        raise HTTPException(status_code=404, detail="Descarga no disponible aún")
    path = Path(row.file_path)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Archivo de descarga no existe")
    return stream_video(path)
