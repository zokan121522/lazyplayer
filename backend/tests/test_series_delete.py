"""Deleting episodes and whole series for good."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import get_settings
from app.models.favorite import UserFavorite
from app.models.series import Episode, Series
from app.models.user_progress import UserProgress
from app.services import fichas


@pytest.fixture()
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    (tmp_path / "Series").mkdir()
    monkeypatch.setattr(get_settings(), "media_path", str(tmp_path))
    monkeypatch.setattr(get_settings(), "hls_cache_dir", str(tmp_path / ".hls_cache"))
    return tmp_path / "Series"


def _file(path: Path, size: int = 100) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x" * size)
    return path


def _series(db, *paths: Path, tmdb_id: int = 9) -> tuple[Series, list[Episode]]:
    series = Series(tmdb_id=tmdb_id, title="Silo", folder_name="Silo")
    db.add(series)
    db.commit()
    episodes = [
        Episode(series_id=series.id, season_number=1, episode_number=n, title=f"E{n}",
                file_path=str(path), file_name=path.name)
        for n, path in enumerate(paths, 1)
    ]
    db.add_all(episodes)
    db.commit()
    return series, episodes


def _ficha() -> Path:
    folder = fichas.folder("series", 9, "Silo", 2023)
    _file(folder / "trailer.mp4")
    return folder


def test_delete_needs_a_session(client: TestClient) -> None:
    assert client.delete("/api/episodes/1").status_code == 401
    assert client.delete("/api/series/1").status_code == 401


def test_deleting_one_episode_keeps_the_rest(client, auth_headers, db_session, root) -> None:
    one = _file(root / "Silo cap 101" / "Silo 101.mkv", 300)
    two = _file(root / "Silo cap 102" / "Silo 102.mkv", 400)
    series, (first, second) = _series(db_session, one, two)
    ficha = _ficha()
    url = f"/api/episodes/{first.id}"

    assert client.get(f"{url}/deletion", headers=auth_headers).json() == {
        "video_bytes": 300, "original_bytes": 0,
    }
    assert client.delete(url, headers=auth_headers).status_code == 204

    assert not one.parent.exists()
    assert two.is_file() and ficha.is_dir()
    assert db_session.scalars(select(Episode.title)).all() == ["E2"]
    assert db_session.scalars(select(Series)).one().title == "Silo"


def test_the_last_episode_takes_the_series_with_it(client, auth_headers, db_session, root) -> None:
    video = _file(root / "Silo" / "Season 01" / "E01.mkv")
    series, (episode,) = _series(db_session, video)
    ficha = _ficha()
    user_id = client.get("/api/auth/me", headers=auth_headers).json()["id"]
    db_session.add(UserFavorite(user_id=user_id, series_id=series.id))
    db_session.commit()

    assert client.delete(f"/api/episodes/{episode.id}", headers=auth_headers).status_code == 204

    assert not (root / "Silo").exists() and root.is_dir()
    assert not ficha.exists()
    assert db_session.scalars(select(Series)).all() == []
    assert db_session.scalars(select(UserFavorite)).all() == []


def test_deleting_the_whole_series(client, auth_headers, db_session, root) -> None:
    one = _file(root / "Silo" / "Season 01" / "E01.mkv", 100)
    two = _file(root / "Silo" / "Season 02" / "E01.mkv", 200)
    other = _file(root / "Other show" / "E01.mkv")
    series, _episodes = _series(db_session, one, two)
    ficha = _ficha()
    url = f"/api/series/{series.id}"

    assert client.get(f"{url}/deletion", headers=auth_headers).json() == {
        "video_bytes": 300, "original_bytes": 0, "episodes": 2,
    }
    assert client.delete(url, headers=auth_headers).status_code == 204

    assert not (root / "Silo").exists()
    assert other.is_file() and not ficha.exists()
    assert db_session.scalars(select(Episode)).all() == []
    assert db_session.scalars(select(Series)).all() == []


def test_videos_that_are_not_episodes_survive(client, auth_headers, db_session, root) -> None:
    video = _file(root / "Silo" / "E01.mkv")
    extra = _file(root / "Silo" / "extra sin numero.mkv")
    series, _ = _series(db_session, video)

    assert client.delete(f"/api/series/{series.id}", headers=auth_headers).status_code == 204
    assert not video.exists() and extra.is_file()


def test_nothing_is_deleted_while_one_episode_plays(client, auth_headers, db_session, root) -> None:
    one = _file(root / "Silo" / "E01.mkv")
    two = _file(root / "Silo" / "E02.mkv")
    series, (_first, second) = _series(db_session, one, two)
    user_id = client.get("/api/auth/me", headers=auth_headers).json()["id"]
    db_session.add(UserProgress(user_id=user_id, episode_id=second.id, progress_sec=5,
                                updated_at=datetime.now(timezone.utc)))
    db_session.commit()

    response = client.delete(f"/api/series/{series.id}", headers=auth_headers)

    assert response.status_code == 409
    assert one.is_file() and two.is_file()


def test_nothing_is_deleted_without_the_disk(client, auth_headers, db_session, root) -> None:
    series, (episode,) = _series(db_session, root / "Silo" / "E01.mkv")
    root.rmdir()

    assert client.delete(f"/api/episodes/{episode.id}", headers=auth_headers).status_code == 503
    assert db_session.scalars(select(Episode)).all() != []


def test_files_outside_the_series_folder_are_never_touched(client, auth_headers, db_session, root) -> None:
    outside = _file(root.parent / "Fotos" / "boda.mkv")
    series, (episode,) = _series(db_session, outside)

    assert client.delete(f"/api/episodes/{episode.id}", headers=auth_headers).status_code == 400
    assert outside.is_file()
