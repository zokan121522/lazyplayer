"""Deleting a movie for good: its video, original, ficha, cache and record."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import get_settings
from app.models.favorite import UserFavorite
from app.models.movie import Movie
from app.models.user_progress import UserProgress
from app.services import converter, fichas


@pytest.fixture()
def media(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    (tmp_path / "Movies").mkdir()
    monkeypatch.setattr(get_settings(), "media_path", str(tmp_path))
    monkeypatch.setattr(get_settings(), "hls_cache_dir", str(tmp_path / ".hls_cache"))
    return tmp_path


def _file(path: Path, size: int = 100) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x" * size)
    return path


def _movie(db, path: Path, tmdb_id: int | None = 7) -> Movie:
    movie = Movie(tmdb_id=tmdb_id, title="Ant-Man", file_path=str(path), file_name=path.name)
    db.add(movie)
    db.commit()
    return movie


def _ficha(tmdb_id: int = 7) -> Path:
    folder = fichas.folder("movie", tmdb_id, "Ant-Man", 2015)
    _file(folder / "trailer.mp4")
    return folder


def test_a_late_trailer_leaves_nothing_behind(db_session, media, monkeypatch) -> None:
    from app.services import downloader

    def fake_download(url: str, dest: Path) -> bool:
        _file(dest)  # the movie was deleted while this was downloading
        return True

    monkeypatch.setattr(downloader, "_download", fake_download)
    downloader._process_job(("movie", 7, "https://example.test/v", "Ant-Man"), db_session)

    assert not fichas.folder("movie", 7).exists()


def test_delete_needs_a_session(client: TestClient) -> None:
    assert client.delete("/api/movies/1").status_code == 401


def test_delete_removes_everything(client, auth_headers, db_session, media) -> None:
    video = _file(media / "Movies" / "Ant-Man (2015)" / "Ant-Man.mp4", 500)
    _file(video.with_name("subs.srt"), 5)
    original = _file(media / "_Originales" / "Movies" / "Ant-Man (2015)" / "Ant-Man.avi", 900)
    movie = _movie(db_session, video)
    ficha = _ficha()
    movie_id = movie.id
    user_id = client.get("/api/auth/me", headers=auth_headers).json()["id"]
    db_session.add_all(
        [
            UserFavorite(user_id=user_id, movie_id=movie_id),
            UserProgress(
                user_id=user_id,
                movie_id=movie_id,
                progress_sec=60,
                updated_at=datetime.now(timezone.utc) - timedelta(hours=1),
            ),
        ]
    )
    db_session.commit()

    sizes = client.get(f"/api/movies/{movie_id}/deletion", headers=auth_headers).json()
    assert (sizes["video_bytes"], sizes["original_bytes"]) == (500, 900)

    assert client.delete(f"/api/movies/{movie_id}", headers=auth_headers).status_code == 204
    assert not video.parent.exists()
    assert not original.exists()
    assert not ficha.exists()
    db_session.expire_all()
    assert db_session.get(Movie, movie_id) is None
    assert db_session.scalars(select(UserFavorite)).all() == []
    assert db_session.scalars(select(UserProgress)).all() == []


@pytest.mark.parametrize("neighbour", ["Ant-Man 2.mkv", "Otra.iso"])
def test_a_shared_folder_only_loses_that_file(
    client, auth_headers, db_session, media, neighbour
) -> None:
    video = _file(media / "Movies" / "Saga" / "Ant-Man.mp4")
    other = _file(media / "Movies" / "Saga" / neighbour)
    movie = _movie(db_session, video)

    assert client.delete(f"/api/movies/{movie.id}", headers=auth_headers).status_code == 204
    assert not video.exists()
    assert other.exists()


def test_a_shared_ficha_is_kept(client, auth_headers, db_session, media) -> None:
    movie = _movie(db_session, _file(media / "Movies" / "a.mp4"))
    other = _file(media / "Movies" / "b.mp4")
    _movie(db_session, other)
    ficha = _ficha()

    assert client.delete(f"/api/movies/{movie.id}", headers=auth_headers).status_code == 204
    assert ficha.exists() and other.exists() and (media / "Movies").is_dir()


def test_nothing_is_removed_without_the_disk(
    client, auth_headers, db_session, media, monkeypatch
) -> None:
    movie = _movie(db_session, media / "Movies" / "a.mp4")
    monkeypatch.setattr(get_settings(), "media_path", str(media / "unplugged"))

    assert client.delete(f"/api/movies/{movie.id}", headers=auth_headers).status_code == 503
    assert db_session.get(Movie, movie.id) is not None


def test_a_record_without_file_can_be_removed(client, auth_headers, db_session, media) -> None:
    movie = _movie(db_session, media / "Movies" / "gone.mkv", tmdb_id=None)
    assert client.delete(f"/api/movies/{movie.id}", headers=auth_headers).status_code == 204


def test_files_outside_the_library_are_never_touched(
    client, auth_headers, db_session, media
) -> None:
    stray = _file(media / "Series" / "episode.mkv")
    movie = _movie(db_session, stray)

    assert client.delete(f"/api/movies/{movie.id}", headers=auth_headers).status_code == 400
    assert stray.exists()


def test_busy_movies_are_not_deleted(
    client, auth_headers, db_session, media, monkeypatch
) -> None:
    video = _file(media / "Movies" / "a.mp4")
    movie = _movie(db_session, video)
    user_id = client.get("/api/auth/me", headers=auth_headers).json()["id"]

    monkeypatch.setattr(converter, "conversion_status", lambda _: "running")
    assert client.delete(f"/api/movies/{movie.id}", headers=auth_headers).status_code == 409

    monkeypatch.setattr(converter, "conversion_status", lambda _: "idle")
    db_session.add(
        UserProgress(
            user_id=user_id,
            movie_id=movie.id,
            progress_sec=5,
            updated_at=datetime.now(timezone.utc),
        )
    )
    db_session.commit()
    assert client.delete(f"/api/movies/{movie.id}", headers=auth_headers).status_code == 409
    assert video.exists()
