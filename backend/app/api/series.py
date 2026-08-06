"""Series catalog endpoints (authenticated)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.api.deps import CurrentUser, DbSession
from app.repositories import series as repo
from app.schemas.series import (
    SeriesDetailOut,
    SeriesOut,
    episode_payload,
)

router = APIRouter(prefix="/series", tags=["series"])


@router.get("", response_model=list[SeriesOut])
def list_series(user: CurrentUser, db: DbSession) -> list[dict]:
    """All series with their episode counts, for catalog rows."""
    items = repo.list_series(db)
    return [
        {
            "id": s.id,
            "tmdb_id": s.tmdb_id,
            "title": s.title,
            "original_title": s.original_title,
            "year": s.year,
            "overview": s.overview,
            "poster_url": s.poster_url,
            "backdrop_url": s.backdrop_url,
            "genres": s.genres or [],
            "rating": s.rating,
            "episode_count": repo.episode_count(db, s.id),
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
        "id": series.id,
        "tmdb_id": series.tmdb_id,
        "title": series.title,
        "original_title": series.original_title,
        "year": series.year,
        "overview": series.overview,
        "poster_url": series.poster_url,
        "backdrop_url": series.backdrop_url,
        "genres": series.genres or [],
        "rating": series.rating,
        "episode_count": len(episodes),
        "seasons": seasons,
    }
