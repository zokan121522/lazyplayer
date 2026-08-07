"""Pydantic schemas for YouTube downloads."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models.youtube_download import YoutubeDownload

# Quality presets offered in the UI (must mirror QUALITY_FORMATS keys).
Quality = Literal["maxima", "1080p", "720p", "480p", "minima"]


class YoutubeDownloadCreate(BaseModel):
    """Body of POST /api/youtube/downloads."""

    url: str = Field(min_length=8)
    quality: Quality = "maxima"


class YoutubeDownloadOut(BaseModel):
    """Public representation of a download (with its description)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    url: str
    title: str
    quality: str
    description: str | None
    thumbnail_url: str | None
    uploader: str | None
    duration_sec: int | None
    status: str
    progress_percent: int
    category_id: int | None
    error: str | None
    created_at: str
    watch_sec: int = 0
    watch_percent: float = 0.0


def youtube_payload(
    download: YoutubeDownload, watch_sec: int = 0
) -> dict:
    """Serialize a YoutubeDownload row with caller-scoped watch progress."""
    watch_percent = 0.0
    if download.duration_sec:
        watch_percent = round(
            min(watch_sec / download.duration_sec * 100, 100.0), 1
        )
    return {
        "id": download.id,
        "url": download.url,
        "title": download.title,
        "quality": download.quality,
        "description": download.description,
        "thumbnail_url": download.thumbnail_url,
        "uploader": download.uploader,
        "duration_sec": download.duration_sec,
        "status": download.status,
        "progress_percent": download.progress_percent,
        "category_id": download.category_id,
        "error": download.error,
        "created_at": (
            download.created_at.isoformat() if download.created_at else None
        ),
        "watch_sec": watch_sec,
        "watch_percent": watch_percent,
    }


class DownloadCategoryCreate(BaseModel):
    """Body of POST /api/youtube/categories."""

    name: str = Field(min_length=1, max_length=100)
    color: str | None = Field(default=None, max_length=20)


class DownloadCategoryUpdate(BaseModel):
    """Body of PATCH /api/youtube/categories/{id}."""

    name: str = Field(min_length=1, max_length=100)
    color: str | None = Field(default=None, max_length=20)


class DownloadCategoryOut(BaseModel):
    """Public representation of a download category."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    color: str | None
    created_at: str


def category_payload(category) -> dict:
    """Serialize a DownloadCategory row."""
    return {
        "id": category.id,
        "name": category.name,
        "color": category.color,
        "created_at": (
            category.created_at.isoformat() if category.created_at else None
        ),
    }


class DownloadCategoryAssign(BaseModel):
    """Body of PUT /api/youtube/downloads/{id}/category."""

    category_id: int | None = None


__all__ = [
    "DownloadCategoryAssign",
    "DownloadCategoryCreate",
    "DownloadCategoryOut",
    "DownloadCategoryUpdate",
    "Quality",
    "YoutubeDownloadCreate",
    "YoutubeDownloadOut",
    "category_payload",
    "youtube_payload",
]
