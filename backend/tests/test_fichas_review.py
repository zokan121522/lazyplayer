"""Regressions found in review of the fichas feature."""

from __future__ import annotations

import logging
from pathlib import Path

import httpx
import pytest
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.tmdb import TMDbClient
from app.models.series import Series
from app.services import artwork, downloader, fichas, metadata


@pytest.fixture(autouse=True)
def media(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(get_settings(), "media_path", str(tmp_path))
    downloader._queued.clear()
    return tmp_path


class _Timeout(TMDbClient):
    async def search_tv(self, query: str, year: int | None = None):
        raise httpx.ConnectTimeout("x")


@pytest.mark.asyncio
async def test_failed_rescan_keeps_series_data(db_session: Session, monkeypatch) -> None:
    db_session.add(
        Series(folder_name="invasion", title="Invasión", year=2021, tmdb_id=9)
    )
    db_session.commit()
    monkeypatch.setattr(metadata, "_tmdb_client", lambda db: _Timeout("k"))
    await metadata.scan_and_enrich_series(
        db_session,
        [{"folder": "invasion", "title": "invasion", "year": None, "episodes": [
            {"path": Path("/x/a.mkv"), "season": 1, "episode": 1, "title": ""}
        ]}],
    )
    series = db_session.query(Series).one()
    assert (series.title, series.year) == ("Invasión", 2021)


def test_worker_survives_a_crashing_job(monkeypatch) -> None:
    done: list[int] = []

    def process(job) -> None:
        if job[1] == 1:
            raise RuntimeError("disk gone")
        done.append(job[1])

    monkeypatch.setattr(downloader, "_process_job", process)
    monkeypatch.setattr(downloader, "_queue", __import__("queue").Queue())
    downloader._queued.add(("movie", 1))
    for job in (("movie", 1, "u", "t"), ("movie", 2, "u", "t"), None):
        downloader._queue.put(job)
    downloader._worker_loop()
    assert done == [2]
    assert ("movie", 1) not in downloader._queued


@pytest.mark.asyncio
async def test_implausible_year_is_not_dropped(monkeypatch) -> None:
    async def _get(self, path, params=None):
        return [] if "year" in params else [{"id": 1, "title": "Blade Runner"}]

    monkeypatch.setattr(TMDbClient, "_get", _get)
    assert await TMDbClient("k").search_movie("Blade Runner", year=2049) is None


def test_favorite_series_use_local_artwork(client, auth_headers, db_session: Session) -> None:
    series = Series(folder_name="silo", title="Silo", tmdb_id=9, trailer_status="ready")
    db_session.add(series)
    db_session.commit()
    path = artwork.cached_path("poster", "series", 9)
    path.parent.mkdir(parents=True)
    path.write_bytes(b"img")
    client.post(f"/api/series/{series.id}/favorite", headers=auth_headers)
    item = client.get("/api/favorites", headers=auth_headers).json()["series"][0]
    assert item["poster_url"] == "/api/artwork/series/9/poster.jpg"
    assert item["trailer_status"] == "ready"


def test_scan_without_media_folders_is_refused(client, auth_headers, media: Path) -> None:
    response = client.post("/api/library/scan", headers=auth_headers)
    assert response.status_code == 503
    assert not (media / "_Fichas").exists()


def test_trailer_format_accepts_separate_video_and_audio() -> None:
    """YouTube often offers no single file with both tracks."""
    from yt_dlp import YoutubeDL

    info = {
        "id": "x", "title": "x", "extractor": "t", "webpage_url": "https://t/x",
        "formats": [
            {"format_id": "a", "url": "https://t/a", "ext": "m4a",
             "acodec": "mp4a", "vcodec": "none"},
            {"format_id": "v", "url": "https://t/v", "ext": "mp4",
             "acodec": "none", "vcodec": "avc1.4D401F", "height": 720},
        ],
    }
    with YoutubeDL({"format": downloader._TRAILER_FORMAT, "quiet": True}) as ydl:
        picked = ydl.process_ie_result(info, download=False)
    assert picked["format_id"] == "v+a"


def test_second_scan_while_running_is_refused(client, auth_headers, monkeypatch) -> None:
    from app.api import library

    class Busy:
        def locked(self) -> bool:
            return True

    monkeypatch.setattr(library, "_scan_lock", Busy())
    assert client.post("/api/library/scan", headers=auth_headers).status_code == 409


def test_report_failure_does_not_break_scan(client, auth_headers, media: Path, monkeypatch) -> None:
    (media / "Movies").mkdir()

    def boom(db) -> None:
        raise OSError("read only")

    monkeypatch.setattr(fichas, "write_report", boom)
    assert client.post("/api/library/scan", headers=auth_headers).status_code == 200


@pytest.mark.asyncio
async def test_key_never_chained_into_fallback_errors(db_session: Session, monkeypatch, caplog) -> None:
    class Broken(TMDbClient):
        async def search_movie(self, query, year=None):
            raise httpx.ConnectError("https://t/?api_key=SECRETKEY")

    real = metadata.enrich_file

    async def enrich(db, path, tmdb=None):
        if tmdb is not None:
            raise RuntimeError("db down")
        return await real(db, path)

    monkeypatch.setattr(metadata, "_tmdb_client", lambda db: Broken("k"))
    monkeypatch.setattr(metadata, "enrich_file", enrich)
    with caplog.at_level(logging.WARNING), pytest.raises(RuntimeError) as info:
        await metadata.scan_and_enrich(db_session, [Path("/x/A.mkv")])
    assert info.value.__context__ is None
    assert "SECRETKEY" not in caplog.text
