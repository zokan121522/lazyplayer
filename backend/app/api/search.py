"""Catalog search endpoint (movies + series, case-insensitive)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser, DbSession
from app.repositories import favorites as fav_repo
from app.repositories import movies as movies_repo
from app.repositories import search as search_repo
from app.repositories import series as series_repo
from app.schemas.movie import MovieOut, movie_payload
from app.schemas.search import SearchOut
from app.schemas.series import SeriesOut, series_payload

router = APIRouter(prefix="/search", tags=["search"])


@router.get("", response_model=SearchOut)
def search(
    q: Annotated[str, Query(min_length=1, max_length=120)],
    user: CurrentUser,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=20)] = 8,
) -> dict:
    """Search the local catalog by title, original title or file/folder name."""
    movies = search_repo.search_movies(db, q, limit=limit)
    series = search_repo.search_series(db, q, limit=limit)
    movie_favs = fav_repo.favorite_movie_ids(db, user.id)
    series_favs = fav_repo.favorite_series_ids(db, user.id)
    return {
        "movies": [
            movie_payload(m, 0, m.id in movie_favs) for m in movies
        ],
        "series": [
            series_payload(s, episode_count=series_repo.episode_count(db, s.id), is_favorite=s.id in series_favs)
            for s in series
        ],
    }
