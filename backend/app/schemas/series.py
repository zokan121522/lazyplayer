"""Pydantic schemas for series and episodes."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from app.models.series import Episode, Series
from app.services import artwork


class EpisodeOut(BaseModel):
    """Public episode representation (progress scoped to the caller)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    series_id: int
    season_number: int
    episode_number: int
    title: str
    duration_sec: int | None
    progress_sec: int = 0
    progress_percent: float = 0.0


class SeasonOut(BaseModel):
    """A season with its episodes, ordered."""

    season_number: int
    episodes: list[EpisodeOut]


class SeriesOut(BaseModel):
    """Public series representation for catalog rows."""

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
    episode_count: int = 0
    is_favorite: bool = False


class SeriesDetailOut(SeriesOut):
    """Series detail with seasons and episodes."""

    seasons: list[SeasonOut] = []


def episode_payload(episode: Episode, progress_sec: int = 0) -> dict:
    """Serialize an Episode with caller-scoped watch progress."""
    percent = 0.0
    if episode.duration_sec:
        percent = round(min(progress_sec / episode.duration_sec * 100, 100.0), 1)
    return {
        "id": episode.id,
        "series_id": episode.series_id,
        "season_number": episode.season_number,
        "episode_number": episode.episode_number,
        "title": episode.title,
        "duration_sec": episode.duration_sec,
        "progress_sec": progress_sec,
        "progress_percent": percent,
    }


def series_payload(
    series: Series,
    episode_count: int = 0,
    is_favorite: bool = False,
) -> dict:
    """Serialize a Series with offline-aware artwork URLs (shared by routers)."""
    return {
        "id": series.id,
        "tmdb_id": series.tmdb_id,
        "title": series.title,
        "original_title": series.original_title,
        "year": series.year,
        "overview": series.overview,
        "poster_url": artwork.resolved_url(
            series.poster_url, "poster", series.tmdb_id
        ),
        "backdrop_url": artwork.resolved_url(
            series.backdrop_url, "backdrop", series.tmdb_id
        ),
        "genres": series.genres or [],
        "rating": series.rating,
        "trailer_url": series.trailer_url,
        "trailer_status": series.trailer_status,
        "episode_count": episode_count,
        "is_favorite": is_favorite,
    }
