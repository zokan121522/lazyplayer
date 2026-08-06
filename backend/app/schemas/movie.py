"""Pydantic schemas for the movie API."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict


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
    duration_sec: int | None
    progress_sec: int
    progress_percent: float
    created_at: datetime


class ProgressUpdate(BaseModel):
    """Request body for saving watch progress."""

    progress_sec: int
    duration_sec: int | None = None
