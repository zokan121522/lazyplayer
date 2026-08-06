"""Tests for metadata enrichment (filename parsing + TMDB matching)."""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from app.services import artwork
from app.services.metadata import enrich_file, parse_filename
from app.services.scanner import duration_seconds


async def _noop_download(kind: str, tmdb_id: int, url: str | None) -> None:
    """Stand-in for artwork.download in tests that must not hit the network."""


def test_parse_filename_dotted_title_with_year() -> None:
    assert parse_filename("The.Matrix.1999") == ("The Matrix", 1999)


def test_duration_seconds_missing_file_returns_none() -> None:
    assert duration_seconds("/media/does-not-exist.mp4") is None


def test_parse_filename_space_title_with_year() -> None:
    assert parse_filename("Dune Part Two 2024") == ("Dune Part Two", 2024)


def test_parse_filename_no_year() -> None:
    assert parse_filename("Interstellar") == ("Interstellar", None)


class FakeTMDb:
    """Deterministic stand-in for TMDbClient."""

    def __init__(self) -> None:
        self.queries: list[tuple[str, int | None]] = []
        self.trailer = "https://www.youtube.com/watch?v=abc123"

    async def search_movie(self, query: str, year: int | None = None) -> dict | None:
        self.queries.append((query, year))
        if "matrix" in query.lower():
            return {
                "tmdb_id": 603,
                "title": "The Matrix",
                "original_title": "The Matrix",
                "overview": "A hacker discovers reality is a simulation.",
                "year": 1999,
                "poster_url": "https://image.tmdb.org/t/p/w500/x.jpg",
                "backdrop_url": None,
                "genres": ["Acción", "Ciencia ficción"],
                "rating": 8.2,
            }
        return None

    async def movie_videos(self, tmdb_id: int) -> str | None:
        return self.trailer

    async def tv_videos(self, tmdb_id: int) -> str | None:
        return None


@pytest.mark.asyncio
async def test_enrich_file_creates_movie(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = FakeTMDb()
    monkeypatch.setattr(artwork, "download", _noop_download)
    path = Path("/media/The.Matrix.1999.mkv")

    movie, created = await enrich_file(db_session, path, tmdb=fake)

    assert created is True
    assert movie.title == "The Matrix"
    assert movie.year == 1999
    assert movie.genres == ["Acción", "Ciencia ficción"]
    assert movie.trailer_url == "https://www.youtube.com/watch?v=abc123"
    assert movie.file_path == str(path)
    assert fake.queries == [("The Matrix", 1999)]


@pytest.mark.asyncio
async def test_enrich_file_stores_title_when_no_match(db_session: Session) -> None:
    fake = FakeTMDb()
    path = Path("/media/My.Home.Video.mp4")

    movie, created = await enrich_file(db_session, path, tmdb=fake)

    assert created is True
    assert movie.title == "My Home Video"
    assert movie.tmdb_id is None
    assert movie.overview is None


@pytest.mark.asyncio
async def test_enrich_file_updates_existing_movie(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = FakeTMDb()
    monkeypatch.setattr(artwork, "download", _noop_download)
    path = Path("/media/The.Matrix.1999.mkv")

    await enrich_file(db_session, path, tmdb=fake)
    movie, created = await enrich_file(db_session, path, tmdb=fake)

    assert created is False
    assert movie.title == "The Matrix"
    count = db_session.query(type(movie)).count()
    assert count == 1
