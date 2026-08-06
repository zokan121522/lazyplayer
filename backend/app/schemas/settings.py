"""Pydantic schemas for library settings."""

from __future__ import annotations

from pydantic import BaseModel, Field


class SettingsOut(BaseModel):
    """Public settings — the TMDB key is never echoed back."""

    movies_dir: str
    series_dir: str
    language: str
    tmdb_key_set: bool


class SettingsUpdate(BaseModel):
    """Editable settings. ``tmdb_api_key`` is only stored when non-empty."""

    movies_dir: str = Field(min_length=1, max_length=500)
    series_dir: str = Field(min_length=1, max_length=500)
    language: str = Field(default="es-ES", max_length=10)
    tmdb_api_key: str | None = Field(default=None, max_length=200)
