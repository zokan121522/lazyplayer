"""Pydantic schemas for the movie API."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from app.core import hls
from app.models.movie import Movie
from app.services import artwork, converter


class MovieOut(BaseModel):
    """Public movie representation returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    tmdb_id: int | None
    title: str
    original_title: str | None
    year: int | None
    overview: str | None
    poster_url: str | None
    backdrop_url: str | None
    genres: list[str]
    rating: float | None
    trailer_url: str | None
    trailer_status: str = "none"
    duration_sec: int | None
    progress_sec: int
    progress_percent: float
    is_favorite: bool = False
    #: True when the file plays natively in the browser (no transcode): the
    #: client streams it direct (like downloads) instead of via HLS.
    streamable_direct: bool = True
    #: True when the cached HLS playlist exists for this file, so the client
    #: can switch to HLS (seekable) instead of the live transcode stream.
    hls_ready: bool = False
    #: Container extension (mp4, mkv, avi, …) shown as a badge in the UI.
    format: str = "unknown"
    #: File size in bytes (None when the file is missing).
    file_size_bytes: int | None = None
    #: True when the file can be converted to a browser-safe MP4.
    convertible: bool = False
    #: Background MP4 conversion state: idle/queued/running/done/failed.
    conversion_status: str = "idle"
    #: Last conversion failure message (None when no error or not failed).
    conversion_error: str | None = None
    #: Background conversion progress (0-100); None when not converting.
    conversion_progress: float | None = None
    created_at: datetime


class ProgressUpdate(BaseModel):
    """Request body for saving watch progress."""

    progress_sec: int
    duration_sec: int | None = None


def movie_payload(
    movie: Movie, progress_sec: int = 0, is_favorite: bool = False
) -> dict:
    """Serialize a Movie with caller-scoped progress (net-netflix-style)."""
    percent = 0.0
    if movie.duration_sec:
        percent = round(min(progress_sec / movie.duration_sec * 100, 100.0), 1)
    streamable_direct, hls_ready = hls.playback_flags(movie.file_path)
    source = Path(movie.file_path)
    container = source.suffix.lower().lstrip(".") or "unknown"
    try:
        size_bytes = source.stat().st_size if source.is_file() else None
    except OSError:
        size_bytes = None
    return {
        "id": movie.id,
        "tmdb_id": movie.tmdb_id,
        "title": movie.title,
        "original_title": movie.original_title,
        "year": movie.year,
        "overview": movie.overview,
        "poster_url": artwork.resolved_url(
            movie.poster_url, "poster", "movie", movie.tmdb_id
        ),
        "backdrop_url": artwork.resolved_url(
            movie.backdrop_url, "backdrop", "movie", movie.tmdb_id
        ),
        "genres": movie.genres or [],
        "rating": movie.rating,
        "trailer_url": movie.trailer_url,
        "trailer_status": movie.trailer_status,
        "duration_sec": movie.duration_sec,
        "progress_sec": progress_sec,
        "progress_percent": percent,
        "is_favorite": is_favorite,
        "streamable_direct": streamable_direct,
        "hls_ready": hls_ready,
        "format": container,
        "file_size_bytes": size_bytes,
        "convertible": converter.needs_conversion(source),
        "conversion_status": converter.conversion_status(movie.id),
        "conversion_error": converter.conversion_error(movie.id),
        "conversion_progress": converter.conversion_progress(movie.id),
        "created_at": movie.created_at,
    }
