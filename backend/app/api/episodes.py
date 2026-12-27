"""Episode streaming and progress endpoints (authenticated)."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import FileResponse

from app.api import library
from app.api.deps import CurrentUser, DbSession, StreamUser
from app.services import deletion
from app.core import hls
from app.core.streaming import stream_video
from app.repositories import series as repo
from app.schemas.movie import ProgressUpdate
from app.schemas.series import EpisodeOut, episode_payload

router = APIRouter(prefix="/episodes", tags=["episodes"])


def _episode_or_404(db: DbSession, episode_id: int):
    episode = repo.get_episode_by_id(db, episode_id)
    if episode is None:
        raise HTTPException(status_code=404, detail="Episode not found")
    return episode


def _or_http(action, *args):
    try:
        return action(*args)
    except deletion.DeletionError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc


@router.get("/{episode_id}/deletion")
def deletion_preview(episode_id: int, db: DbSession, user: CurrentUser) -> dict:
    """What deleting this episode would free."""
    return _or_http(deletion.episode_sizes, db, [_episode_or_404(db, episode_id)])


@router.delete("/{episode_id}", status_code=204)
async def delete_episode(episode_id: int, db: DbSession, user: CurrentUser) -> Response:
    """Delete one episode for good. There is no undo."""
    if library._scan_lock.locked():
        raise HTTPException(status_code=409, detail="Hay un escaneo en marcha: prueba después")
    async with library._scan_lock:
        episode = _episode_or_404(db, episode_id)
        series = repo.get_series_by_id(db, episode.series_id)
        _or_http(deletion.delete_episodes, db, series, [episode])
    return Response(status_code=204)


@router.get("/{episode_id}", response_model=EpisodeOut)
def get_episode(episode_id: int, db: DbSession, user: CurrentUser) -> dict:
    """Single episode with the caller's watch progress."""
    episode = _episode_or_404(db, episode_id)
    progress = repo.get_episode_progress(db, user.id, episode_id)
    return episode_payload(episode, progress)


@router.get("/{episode_id}/stream")
def stream_episode(episode_id: int, db: DbSession, user: StreamUser):
    """Stream the episode file, honoring HTTP Range requests."""
    episode = _episode_or_404(db, episode_id)
    path = Path(episode.file_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Media file missing")
    return stream_video(path)


@router.get("/{episode_id}/stream/hls/index.m3u8")
def stream_episode_hls(
    episode_id: int,
    request: Request,
    db: DbSession,
    user: StreamUser,
):
    """HLS manifest for the episode (seekable playback of transcoded media)."""
    episode = _episode_or_404(db, episode_id)
    path = Path(episode.file_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Media file missing")
    manifest = hls.ensure_hls_manifest(path)
    if manifest is None:
        raise HTTPException(
            status_code=503,
            detail="HLS manifest is being generated",
            headers={"Retry-After": "3"},
        )
    token = request.query_params.get("token")
    body = hls.render_manifest(
        manifest, f"/api/episodes/{episode_id}/stream/hls", token
    )
    return Response(
        content=body,
        media_type="application/vnd.apple.mpegurl",
        headers={"Cache-Control": "no-cache"},
    )


@router.get("/{episode_id}/stream/hls/{segment}")
def stream_episode_hls_segment(
    episode_id: int,
    segment: str,
    db: DbSession,
    user: StreamUser,
):
    """Serve one cached HLS segment/init file (supports HTTP Range)."""
    episode = _episode_or_404(db, episode_id)
    path = Path(episode.file_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Media file missing")
    seg = hls.segment_path(path, segment)
    if seg is None or not seg.is_file():
        raise HTTPException(status_code=404, detail="Segment not found")
    return FileResponse(seg, media_type="video/mp4")


@router.post("/{episode_id}/progress", response_model=EpisodeOut)
def save_episode_progress(
    episode_id: int, body: ProgressUpdate, db: DbSession, user: CurrentUser
) -> dict:
    """Persist the caller's watch progress for an episode."""
    episode = _episode_or_404(db, episode_id)
    repo.upsert_episode_progress(
        db, user.id, episode_id, body.progress_sec, body.duration_sec
    )
    return episode_payload(episode, body.progress_sec)
