"""Trailer streaming endpoints (token-protected, Range support)."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException

from app.api.deps import DbSession, StreamUser
from app.core.streaming import stream_video
from app.repositories import movies as movie_repo
from app.repositories import series as series_repo

router_movies = APIRouter(prefix="/movies", tags=["trailers"])
router_series = APIRouter(prefix="/series", tags=["trailers"])

_READY = "ready"


@router_movies.get("/{movie_id}/trailer")
def stream_movie_trailer(movie_id: int, db: DbSession, user: StreamUser):
    """Stream a movie's local trailer; 404 unless a ready download exists."""
    movie = movie_repo.get_by_id(db, movie_id)
    if movie is None:
        raise HTTPException(status_code=404, detail="Movie not found")
    return _serve_trailer(movie.trailer_status, movie.trailer_path)


@router_series.get("/{series_id}/trailer")
def stream_series_trailer(series_id: int, db: DbSession, user: StreamUser):
    """Stream a series' local trailer; 404 unless a ready download exists."""
    series = series_repo.get_series_by_id(db, series_id)
    if series is None:
        raise HTTPException(status_code=404, detail="Series not found")
    return _serve_trailer(series.trailer_status, series.trailer_path)


def _serve_trailer(status: str | None, trailer_path: str | None):
    """Build the FileResponse or raise 404 when no local trailer is ready."""
    if status != _READY or not trailer_path:
        raise HTTPException(status_code=404, detail="Trailer not ready")
    path = Path(trailer_path)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Trailer file missing")
    return stream_video(path)
