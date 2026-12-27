"""Unified favorites listing (movies and series the caller likes)."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.deps import CurrentUser, DbSession
from app.repositories import favorites as fav_repo
from app.repositories import movies as movie_repo
from app.repositories import series as series_repo
from app.schemas.movie import movie_payload
from app.schemas.series import episode_payload
from app.services import artwork

router = APIRouter(prefix="/favorites", tags=["favorites"])


@router.get("")
def list_favorites(user: CurrentUser, db: DbSession) -> dict:
    """Favorite movies and series, newest favorite first."""
    movies = fav_repo.favorite_movies(db, user.id)
    series = fav_repo.favorite_series(db, user.id)

    movie_progress = movie_repo.get_progress_map(db, user.id, [m.id for m in movies])

    def movie_item(m) -> dict:
        payload = movie_payload(m, movie_progress.get(m.id, 0), True)
        payload["media_type"] = "movie"
        return payload

    def series_item(s) -> dict:
        episodes = series_repo.list_episodes(db, s.id)
        progress = series_repo.get_episode_progress_map(
            db, user.id, [e.id for e in episodes]
        )
        seasons: list[dict] = []
        for ep in episodes:
            season = (
                seasons[-1]
                if seasons and seasons[-1]["season_number"] == ep.season_number
                else None
            )
            if season is None:
                season = {"season_number": ep.season_number, "episodes": []}
                seasons.append(season)
            season["episodes"].append(episode_payload(ep, progress.get(ep.id, 0)))
        return {
            "id": s.id,
            "tmdb_id": s.tmdb_id,
            "title": s.title,
            "original_title": s.original_title,
            "year": s.year,
            "overview": s.overview,
            "poster_url": artwork.resolved_url(
                s.poster_url, "poster", "series", s.tmdb_id
            ),
            "backdrop_url": artwork.resolved_url(
                s.backdrop_url, "backdrop", "series", s.tmdb_id
            ),
            "genres": s.genres or [],
            "rating": s.rating,
            "trailer_url": s.trailer_url,
            "trailer_status": s.trailer_status,
            "episode_count": len(episodes),
            "is_favorite": True,
            "media_type": "series",
            "seasons": seasons,
        }

    return {
        "movies": [movie_item(m) for m in movies],
        "series": [series_item(s) for s in series],
    }
