"""Series catalog endpoints (authenticated)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Response, status

from app.api import library
from app.api.deps import CurrentUser, DbSession
from app.services import deletion
from app.repositories import favorites as fav_repo
from app.repositories import series as repo
from app.schemas.series import (
    SeriesDetailOut,
    SeriesOut,
    episode_payload,
    series_payload,
)

router = APIRouter(prefix="/series", tags=["series"])


@router.get("", response_model=list[SeriesOut])
def list_series(user: CurrentUser, db: DbSession) -> list[dict]:
    """All series with their episode counts and the caller's watch progress."""
    items = repo.list_series(db)
    favs = fav_repo.favorite_series_ids(db, user.id)
    continue_map = repo.get_continue_map(db, user.id, [s.id for s in items])
    return [
        {
            **series_payload(
                s,
                episode_count=repo.episode_count(db, s.id),
                continue_episode=continue_map.get(s.id),
            ),
            "is_favorite": s.id in favs,
        }
        for s in items
    ]


@router.get("/{series_id}", response_model=SeriesDetailOut)
def get_series(series_id: int, user: CurrentUser, db: DbSession) -> dict:
    """Series detail with seasons and episodes (progress scoped to caller)."""
    series = repo.get_series_by_id(db, series_id)
    if series is None:
        raise HTTPException(status_code=404, detail="Series not found")
    episodes = repo.list_episodes(db, series_id)
    progress = repo.get_episode_progress_map(db, user.id, [e.id for e in episodes])

    seasons: list[dict] = []
    for ep in episodes:
        season = seasons[-1] if seasons and seasons[-1]["season_number"] == ep.season_number else None
        if season is None:
            season = {"season_number": ep.season_number, "episodes": []}
            seasons.append(season)
        season["episodes"].append(episode_payload(ep, progress.get(ep.id, 0)))

    return {
        **series_payload(series, episode_count=len(episodes)),
        "is_favorite": fav_repo.is_series_favorite(db, user.id, series_id),
        "seasons": seasons,
    }


def _or_http(action, db: DbSession, series_id: int):
    """Run a deletion step for an existing series, turning its errors into HTTP."""
    series = repo.get_series_by_id(db, series_id)
    if series is None:
        raise HTTPException(status_code=404, detail="Series not found")
    try:
        return action(db, series)
    except deletion.DeletionError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc


@router.get("/{series_id}/deletion")
def deletion_preview(series_id: int, db: DbSession, user: CurrentUser) -> dict:
    """What deleting the whole series would free."""
    return _or_http(deletion.series_sizes, db, series_id)


@router.delete("/{series_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_series(series_id: int, db: DbSession, user: CurrentUser) -> Response:
    """Delete every episode and the series itself. There is no undo."""
    if library._scan_lock.locked():
        raise HTTPException(status_code=409, detail="Hay un escaneo en marcha: prueba después")
    async with library._scan_lock:
        _or_http(deletion.delete_series, db, series_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{series_id}/favorite", status_code=status.HTTP_204_NO_CONTENT)
def add_favorite(series_id: int, db: DbSession, user: CurrentUser) -> Response:
    """Mark a series as favorite for the caller."""
    if repo.get_series_by_id(db, series_id) is None:
        raise HTTPException(status_code=404, detail="Series not found")
    fav_repo.add_series(db, user.id, series_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/{series_id}/favorite", status_code=status.HTTP_204_NO_CONTENT)
def remove_favorite(series_id: int, db: DbSession, user: CurrentUser) -> Response:
    """Unmark a series as favorite for the caller."""
    fav_repo.remove_series(db, user.id, series_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
