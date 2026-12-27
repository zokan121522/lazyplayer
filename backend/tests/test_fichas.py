"""Tests for the local 'fichas' folder: artwork, description, trailer and report."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.tmdb import TMDbClient, TMDbError
from app.models.movie import Movie
from app.services import artwork, downloader, fichas, metadata, scanner
from tests.test_metadata import FakeTMDb

URL = "https://www.youtube.com/watch?v=abc123"


@pytest.fixture(autouse=True)
def media(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(get_settings(), "media_path", str(tmp_path))
    downloader._queued.clear()

    async def _no_download(*args) -> None:
        return None

    monkeypatch.setattr(artwork, "download", _no_download)
    return tmp_path


def _movie(db: Session, name: str, **fields) -> Movie:
    fields.setdefault("title", name)
    movie = Movie(file_path=f"/media/{name}.mkv", file_name=f"{name}.mkv", **fields)
    db.add(movie)
    db.commit()
    return movie


def test_folder_sanitizes_title(media: Path) -> None:
    folder = fichas.folder("movie", 7, 'Alien: ¿Qué/Quién? "8".', 1999)
    assert folder.parent == media / "_Fichas" / "Peliculas"
    assert folder.name == "Alien ¿Qué Quién 8 (1999) [7]"


def test_folder_reused_by_id(media: Path) -> None:
    first = fichas.folder("movie", 7, "Alien", 1979)
    first.mkdir(parents=True)
    assert fichas.folder("movie", 7, "Otro nombre") == first
    assert fichas.folder("movie", 7) == first


def test_movie_and_series_do_not_collide(media: Path) -> None:
    movie = artwork.cached_path("poster", "movie", 7)
    series = artwork.cached_path("poster", "series", 7)
    assert movie != series
    assert movie.name == "caratula.jpg"
    assert artwork.cached_path("backdrop", "movie", 7).name == "fondo.jpg"


def test_artwork_endpoint(client, media: Path) -> None:
    path = artwork.cached_path("poster", "movie", 7)
    path.parent.mkdir(parents=True)
    path.write_bytes(b"img")
    assert artwork.resolved_url(None, "poster", "movie", 7) == "/api/artwork/movie/7/poster.jpg"
    assert client.get("/api/artwork/movie/7/poster.jpg").content == b"img"
    assert client.get("/api/artwork/music/7/poster.jpg").status_code == 404
    assert client.get("/api/artwork/movie/abc/poster.jpg").status_code in (404, 422)
    assert client.get("/api/artwork/movie/7/other.jpg").status_code == 404


@pytest.mark.asyncio
async def test_description_written(db_session: Session, media: Path) -> None:
    await metadata.enrich_file(db_session, Path("/media/The.Matrix.1999.mkv"), tmdb=FakeTMDb())
    text = (media / "_Fichas/Peliculas/The Matrix (1999) [603]/descripcion.txt").read_text()
    assert text == "A hacker discovers reality is a simulation.\n"


@pytest.mark.asyncio
async def test_duplicate_tmdb_id_both_enriched(db_session: Session) -> None:
    fake = FakeTMDb()
    await metadata.enrich_file(db_session, Path("/media/The.Matrix.1999.mkv"), tmdb=fake)
    await metadata.enrich_file(db_session, Path("/media/Matrix.avi"), tmdb=fake)
    assert [m.tmdb_id for m in db_session.query(Movie)] == [603, 603]


def _broken_tmdb(status: int) -> FakeTMDb:
    class Broken(FakeTMDb):
        async def search_movie(self, query: str, year: int | None = None):
            if "boom" in query.lower():
                request = httpx.Request("GET", "https://tmdb.test")
                raise httpx.HTTPStatusError(
                    "x", request=request, response=httpx.Response(status, request=request)
                )
            return await super().search_movie(query, year)

    return Broken()


@pytest.mark.asyncio
async def test_one_failure_does_not_abort_scan(db_session: Session, monkeypatch) -> None:
    fake = _broken_tmdb(500)
    monkeypatch.setattr(metadata, "_tmdb_client", lambda db: fake)
    created, _ = await metadata.scan_and_enrich(
        db_session, [Path("/media/Boom.mkv"), Path("/media/The.Matrix.1999.mkv")]
    )
    assert created == 2
    assert {m.title for m in db_session.query(Movie)} == {"Boom", "The Matrix"}


@pytest.mark.asyncio
async def test_bad_key_stops_scan(db_session: Session, monkeypatch) -> None:
    fake = _broken_tmdb(401)
    monkeypatch.setattr(metadata, "_tmdb_client", lambda db: fake)
    with pytest.raises(TMDbError):
        await metadata.scan_and_enrich(db_session, [Path("/media/Boom.mkv")])


def _tmdb_with(monkeypatch, answers) -> list[dict]:
    calls: list[dict] = []

    async def _get(self, path, params=None):
        calls.append(dict(params or {}))
        return answers(params or {})

    monkeypatch.setattr(TMDbClient, "_get", _get)
    return calls


@pytest.mark.asyncio
async def test_search_retries_without_year(monkeypatch) -> None:
    _tmdb_with(monkeypatch, lambda p: [] if "year" in p else [{"id": 1, "title": "A"}])
    assert (await TMDbClient("k").search_movie("A", year=2026))["tmdb_id"] == 1


@pytest.mark.asyncio
async def test_trailer_falls_back_to_original(monkeypatch) -> None:
    video = {"site": "YouTube", "type": "Trailer", "key": "abc123"}
    calls = _tmdb_with(monkeypatch, lambda p: [] if "language" in p else [video])
    assert await TMDbClient("k").movie_videos(1) == URL
    assert calls[0] == {"language": "es-ES"}


def test_existing_trailer_marked_ready(db_session: Session) -> None:
    movie = _movie(db_session, "A", tmdb_id=5, trailer_url=URL)
    twin = _movie(db_session, "B", tmdb_id=5, trailer_url=URL)
    dest = downloader.trailer_path("movie", 5)
    dest.parent.mkdir(parents=True)
    dest.write_bytes(b"x")
    assert downloader.enqueue_trailer("movie", 5, URL, "A", db=db_session) is False
    assert (movie.trailer_status, twin.trailer_status) == ("ready", "ready")


def test_trailer_not_queued_twice(db_session: Session) -> None:
    _movie(db_session, "A", tmdb_id=5, trailer_url=URL)
    assert downloader.enqueue_trailer("movie", 5, URL, "A", db=db_session) is True
    assert downloader.enqueue_trailer("movie", 5, URL, "A", db=db_session) is False


def test_scanner_ignores_fichas(media: Path) -> None:
    (media / "_Fichas/Peliculas/A [1]").mkdir(parents=True)
    (media / "_Fichas/Peliculas/A [1]/trailer.mp4").write_bytes(b"x")
    (media / "Real.mp4").write_bytes(b"x")
    assert scanner.video_files(media) == [media / "Real.mp4"]
    assert scanner.series_structure(media) == []


def test_report_lists_missing(db_session: Session, media: Path) -> None:
    _movie(db_session, "Desconocida")
    _movie(db_session, "Sin", tmdb_id=1)
    _movie(db_session, "Falla", tmdb_id=2, trailer_url=URL, trailer_status="failed")
    _movie(db_session, "Espera", tmdb_id=3, trailer_url=URL)
    fichas.write_report(db_session)
    text = (media / "_Fichas/informe.txt").read_text()
    sections = dict(
        (block.split("\n")[0], block) for block in text.strip().split("\n\n")
    )
    assert "Desconocida.mkv" in sections["Sin reconocer (1)"]
    assert "Sin.mkv" in sections["Sin tráiler (1)"]
    assert "Falla.mkv" in sections["Tráiler fallido (1)"]
    assert "Espera.mkv" in sections["Tráiler pendiente (1)"]
    assert "Sin.mkv → Sin" in sections["Asignados, revisa que sean correctos (3)"]
