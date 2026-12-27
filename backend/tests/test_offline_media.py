"""Tests for the fully offline media feature (trailers + artwork cache)."""

from __future__ import annotations

from pathlib import Path
from typing import Self

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.movie import Movie
from app.models.series import Series
from app.services import artwork, downloader


@pytest.fixture()
def data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point the data volume at a temp dir for the duration of a test."""
    settings = get_settings()
    monkeypatch.setattr(settings, "data_dir", str(tmp_path))
    monkeypatch.setattr(settings, "media_path", str(tmp_path))
    downloader._queued.clear()
    return tmp_path


def _add_movie(db: Session, *, trailer_status: str = "none", trailer_path: str | None = None) -> Movie:
    movie = Movie(
        title="The Matrix",
        tmdb_id=603,
        file_path="/media/The.Matrix.1999.mkv",
        file_name="The.Matrix.1999.mkv",
        trailer_url="https://www.youtube.com/watch?v=abc123",
        trailer_status=trailer_status,
        trailer_path=trailer_path,
    )
    db.add(movie)
    db.commit()
    db.refresh(movie)
    return movie


# ─── Worker ────────────────────────────────────────────────────────────────


def test_process_job_marks_ready_on_success(
    db_session: Session, data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    movie = _add_movie(db_session)
    monkeypatch.setattr(downloader, "_download", lambda url, dest: True)

    downloader._process_job(
        ("movie", movie.tmdb_id, movie.trailer_url, movie.title), db=db_session
    )

    db_session.refresh(movie)
    assert movie.trailer_status == "ready"
    assert movie.trailer_path == str(
        downloader.trailer_path("movie", movie.tmdb_id)
    )


def test_process_job_marks_failed_on_error(
    db_session: Session, data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    movie = _add_movie(db_session)
    monkeypatch.setattr(downloader, "_download", lambda url, dest: False)

    downloader._process_job(
        ("movie", movie.tmdb_id, movie.trailer_url, movie.title), db=db_session
    )

    db_session.refresh(movie)
    assert movie.trailer_status == "failed"
    assert movie.trailer_path is None


def test_enqueue_trailer_skips_ready(
    db_session: Session, data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    movie = _add_movie(db_session, trailer_status="ready")
    monkeypatch.setattr(downloader, "_queue", __import__("queue").Queue())

    enqueued = downloader.enqueue_trailer(
        "movie", movie.tmdb_id, movie.trailer_url, movie.title, db=db_session
    )

    assert enqueued is False
    assert downloader._queue.empty()


def test_enqueue_trailer_skips_missing_url(
    db_session: Session, data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    movie = _add_movie(db_session)
    monkeypatch.setattr(downloader, "_queue", __import__("queue").Queue())

    enqueued = downloader.enqueue_trailer(
        "movie", movie.tmdb_id, None, movie.title, db=db_session
    )

    assert enqueued is False


# ─── Trailer endpoint ──────────────────────────────────────────────────────


def test_trailer_endpoint_404_when_not_ready(client: TestClient, auth_headers: dict, db_session: Session) -> None:
    movie = _add_movie(db_session)

    response = client.get(f"/api/movies/{movie.id}/trailer", headers=auth_headers)

    assert response.status_code == 404
    assert response.json()["detail"] == "Trailer not ready"


def test_trailer_endpoint_streams_with_range(
    client: TestClient,
    auth_headers: dict,
    db_session: Session,
    data_dir: Path,
) -> None:
    trailer = data_dir / "trailers" / "movie-603.mp4"
    trailer.parent.mkdir(parents=True, exist_ok=True)
    trailer.write_bytes(b"x" * 100)
    _add_movie(
        db_session,
        trailer_status="ready",
        trailer_path=str(trailer),
    )

    movie_id = db_session.query(Movie).filter_by(tmdb_id=603).first().id
    response = client.get(
        f"/api/movies/{movie_id}/trailer",
        headers={**auth_headers, "Range": "bytes=0-9"},
    )

    assert response.status_code == 206
    assert response.headers["content-range"] == "bytes 0-9/100"
    assert response.content == b"x" * 10


def test_series_trailer_endpoint_404_when_not_ready(
    client: TestClient, auth_headers: dict, db_session: Session
) -> None:
    series = Series(
        title="Inception", tmdb_id=27205, folder_name="Inception", trailer_status="none"
    )
    db_session.add(series)
    db_session.commit()
    db_session.refresh(series)

    response = client.get(
        f"/api/series/{series.id}/trailer", headers=auth_headers
    )

    assert response.status_code == 404


# ─── Artwork cache ─────────────────────────────────────────────────────────


class _FakeArtworkResponse:
    raise_for_status = lambda self: None
    content = b"fake-image-bytes"


class _FakeHTTP:
    def __init__(self) -> None:
        self.calls = 0

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *args) -> bool:
        return False

    async def get(self, url: str) -> _FakeArtworkResponse:
        self.calls += 1
        return _FakeArtworkResponse()


@pytest.mark.asyncio
async def test_artwork_download_caches_once(
    data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_http = _FakeHTTP()
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: fake_http)
    url = "https://image.tmdb.org/t/p/w500/poster.jpg"

    first = await artwork.download("poster", "movie", 603, url)
    second = await artwork.download("poster", "movie", 603, url)

    assert first == artwork.cached_path("poster", "movie", 603)
    assert first.is_file()
    assert second == first
    assert fake_http.calls == 1  # idempotent — no second network call


@pytest.mark.asyncio
async def test_artwork_download_returns_none_without_url(data_dir: Path) -> None:
    assert await artwork.download("poster", "movie", 603, None) is None


def test_resolved_url_uses_local_path_when_cached(
    data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cached = artwork.cached_path("poster", "movie", 603)
    cached.parent.mkdir(parents=True, exist_ok=True)
    cached.write_bytes(b"img")

    assert artwork.resolved_url(
        "https://tmdb/poster.jpg", "poster", "movie", 603
    ) == ("/api/artwork/movie/603/poster.jpg")


def test_resolved_url_falls_back_to_remote_when_uncached(
    data_dir: Path,
) -> None:
    remote = "https://image.tmdb.org/t/p/w500/poster.jpg"

    assert artwork.resolved_url(remote, "poster", "movie", 603) == remote
    assert artwork.resolved_url(remote, "poster", "movie", None) == remote
