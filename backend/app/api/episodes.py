"""Episode streaming and progress endpoints (authenticated)."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException

from app.api.deps import CurrentUser, DbSession, StreamUser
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
