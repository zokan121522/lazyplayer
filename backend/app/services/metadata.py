"""Metadata enrichment: match video files to TMDB and persist catalog rows."""

from __future__ import annotations

import logging
from pathlib import Path

import httpx
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.tmdb import TMDbClient, TMDbError
from app.models.movie import Movie
from app.models.series import Series
from app.repositories import movies as repo
from app.repositories import series as repo_series
from app.repositories import settings as repo_settings
from app.services import artwork, downloader, fichas
from app.services.scanner import duration_seconds, parse_filename

_TITLE_YEAR_RE = None  # kept for backwards-compat imports; parser lives in scanner

logger = logging.getLogger(__name__)


async def _save_ficha(media_kind: str, found: dict, title: str, year: int | None) -> None:
    """Store description, poster and backdrop in the title's ficha folder."""
    tmdb_id = found["tmdb_id"]
    target = fichas.folder(media_kind, tmdb_id, title, year)
    fichas.write_description(target, found.get("overview"))
    await artwork.download("poster", media_kind, tmdb_id, found.get("poster_url"))
    await artwork.download("backdrop", media_kind, tmdb_id, found.get("backdrop_url"))


def _report_failure(db: Session, name: str, exc: Exception) -> None:
    """Keep scanning after one bad title; a rejected key stops everything."""
    db.rollback()
    if isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code == 401:
        raise TMDbError("La clave de TMDB no es válida") from None
    # Only the exception type: httpx messages carry the URL, and with it the key.
    logger.warning("No se pudo completar la ficha de %s (%s)", name, type(exc).__name__)


def _enqueue_trailer(
    db: Session, kind: str, tmdb_id: int, trailer_url: str | None, title: str
) -> None:
    """Queue a trailer download for a freshly enriched item."""
    downloader.enqueue_trailer(kind, tmdb_id, trailer_url, title, db=db)


def _tmdb_client(db: Session) -> TMDbClient:
    """Build the TMDB client with the key persisted in the settings row.

    The settings row is the source of truth for the API key (editable from the
    Settings page); the environment variable is a fallback for bootstrapping.
    """
    cfg = repo_settings.get(db)
    key = cfg.tmdb_api_key if cfg else get_settings().tmdb_api_key
    return TMDbClient(key)


async def enrich_file(
    db: Session,
    path: Path,
    tmdb: TMDbClient | None = None,
) -> tuple[Movie, bool]:
    """Match a video file to TMDB and upsert its Movie; returns (movie, created).

    When TMDB has no match, the movie is stored with the parsed title only.
    """
    title, year = parse_filename(path.stem)
    client = tmdb or _tmdb_client(db)
    if isinstance(client, TMDbClient) and not client.configured:
        # TMDB not configured — store the parsed title only, no network calls.
        return repo.upsert_by_file_path(
            db,
            file_path=str(path),
            file_name=path.name,
            title=title,
            year=year,
            duration_sec=duration_seconds(path),
        )
    found = await client.search_movie(title, year=year)
    if not found:
        return repo.upsert_by_file_path(
            db,
            file_path=str(path),
            file_name=path.name,
            title=title,
            year=year,
            duration_sec=duration_seconds(path),
        )
    trailer = await client.movie_videos(found["tmdb_id"])
    movie = repo.upsert_by_file_path(
        db,
        file_path=str(path),
        file_name=path.name,
        tmdb_id=found["tmdb_id"],
        title=found["title"] or title,
        original_title=found["original_title"],
        year=found["year"] or year,
        overview=found["overview"],
        poster_url=found["poster_url"],
        backdrop_url=found["backdrop_url"],
        genres=found["genres"],
        rating=found["rating"],
        trailer_url=trailer,
        duration_sec=duration_seconds(path),
    )
    await _save_ficha("movie", found, found["title"] or title, found["year"] or year)
    _enqueue_trailer(db, "movie", found["tmdb_id"], trailer, found["title"] or title)
    return movie


async def scan_and_enrich(db: Session, paths: list[Path]) -> tuple[int, int]:
    """Enrich a batch of movie files; returns (created, updated)."""
    created = updated = 0
    for path in paths:
        failed = False
        try:
            _, is_new = await enrich_file(db, path)
        except Exception as exc:  # noqa: BLE001 — one title must not abort the scan
            _report_failure(db, path.name, exc)
            failed = True
        # Outside the except block: a second error must not drag the first one
        # (and its URL with the key) into the server log.
        if failed:
            is_new = repo.get_by_file_path(db, str(path)) is None
            if is_new:  # still list it, with the parsed title only
                await enrich_file(db, path, tmdb=TMDbClient(""))
        if is_new:
            created += 1
        else:
            updated += 1
    return created, updated


async def enrich_series_folder(
    db: Session,
    folder: str,
    title: str,
    year: int | None,
    tmdb: TMDbClient | None = None,
) -> Series:
    """Upsert a series by folder name, enriched with TMDB when configured."""
    client = tmdb or _tmdb_client(db)
    fields: dict = {"folder_name": folder, "title": title, "year": year}
    found = None
    trailer_url = None
    if isinstance(client, TMDbClient) and client.configured:
        found = await client.search_tv(title, year=year)
        if found:
            trailer_url = await client.tv_videos(found["tmdb_id"])
            fields.update(
                {
                    "tmdb_id": found["tmdb_id"],
                    "title": found["title"] or title,
                    "original_title": found["original_title"],
                    "year": found["year"] or year,
                    "overview": found["overview"],
                    "poster_url": found["poster_url"],
                    "backdrop_url": found["backdrop_url"],
                    "genres": found["genres"],
                    "rating": found["rating"],
                    "trailer_url": trailer_url,
                }
            )
    series, _ = repo_series.upsert_by_folder(db, **fields)
    if found is not None:
        await _save_ficha(
            "series", found, found["title"] or title, found["year"] or year
        )
        _enqueue_trailer(
            db, "series", found["tmdb_id"], trailer_url, found["title"] or title
        )
    return series


async def scan_and_enrich_series(
    db: Session, entries: list[dict], tmdb: TMDbClient | None = None
) -> tuple[int, int, int, int]:
    """Enrich series descriptors; returns (series, episodes_created, episodes_updated, removed).

    Episodes are upserted by file path, so a rescan reassigns them to the
    canonical series (matched by derived title). Series left with zero
    episodes afterwards are orphans of tag-variant folders and are deleted.
    """
    episodes_created = episodes_updated = 0
    for entry in entries:
        series = None
        try:
            series = await enrich_series_folder(
                db, entry["folder"], entry["title"], entry["year"], tmdb
            )
        except Exception as exc:  # noqa: BLE001 — one title must not abort the scan
            _report_failure(db, entry["folder"], exc)
        if series is None:  # keep what we already knew; a new show gets its name
            series = repo_series.get_series_by_folder(
                db, entry["folder"]
            ) or repo_series.get_series_by_derived_title(db, entry["title"])
        if series is None:
            series = await enrich_series_folder(
                db, entry["folder"], entry["title"], entry["year"], TMDbClient("")
            )
        for ep in entry["episodes"]:
            _, is_new = repo_series.upsert_episode(
                db,
                str(ep["path"]),
                series_id=series.id,
                season_number=ep["season"],
                episode_number=ep["episode"],
                title=ep["title"],
                file_name=ep["path"].name,
                duration_sec=duration_seconds(ep["path"]),
            )
            if is_new:
                episodes_created += 1
            else:
                episodes_updated += 1
    removed = repo_series.delete_series_without_episodes(db)
    return len(entries), episodes_created, episodes_updated, removed
