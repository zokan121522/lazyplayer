"""Tests for favorite endpoints (movies and series)."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.movie import Movie
from app.models.series import Series
from app.repositories import movies as movie_repo
from app.repositories import series as series_repo


def _add_movie(db: Session, title: str = "The Matrix") -> Movie:
    movie, _ = movie_repo.upsert_by_file_path(
        db,
        file_path=f"/media/{title}.mkv",
        file_name=f"{title}.mkv",
        title=title,
        year=1999,
        genres=["Ciencia ficción"],
    )
    return movie


def _add_series(db: Session, title: str = "Silo") -> Series:
    series, _ = series_repo.upsert_by_folder(
        db, folder_name=title, title=title, year=2023, genres=["Ciencia ficción"]
    )
    series_repo.upsert_episode(
        db,
        file_path=f"/media/{title}/S01E01.mkv",
        file_name="S01E01.mkv",
        series_id=series.id,
        season_number=1,
        episode_number=1,
        title=f"{title} Pilot",
    )
    return series


def test_favorite_movie_toggle_and_list(
    client: TestClient, auth_headers: dict[str, str], db_session: Session
) -> None:
    movie = _add_movie(db_session)

    # Not favorite by default
    resp = client.get("/api/movies", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()[0]["is_favorite"] is False

    # Toggle on
    resp = client.post(f"/api/movies/{movie.id}/favorite", headers=auth_headers)
    assert resp.status_code == 204

    # List now shows it as favorite
    resp = client.get("/api/movies", headers=auth_headers)
    assert resp.json()[0]["is_favorite"] is True

    # Appears in /favorites
    resp = client.get("/api/favorites", headers=auth_headers)
    assert resp.status_code == 200
    favs = resp.json()
    assert len(favs["movies"]) == 1
    assert favs["movies"][0]["id"] == movie.id
    assert favs["movies"][0]["is_favorite"] is True
    assert favs["movies"][0]["media_type"] == "movie"

    # Toggle off
    resp = client.delete(f"/api/movies/{movie.id}/favorite", headers=auth_headers)
    assert resp.status_code == 204
    resp = client.get("/api/favorites", headers=auth_headers)
    assert resp.json()["movies"] == []


def test_favorite_series_toggle(
    client: TestClient, auth_headers: dict[str, str], db_session: Session
) -> None:
    series = _add_series(db_session)

    resp = client.post(f"/api/series/{series.id}/favorite", headers=auth_headers)
    assert resp.status_code == 204

    resp = client.get("/api/favorites", headers=auth_headers)
    assert resp.status_code == 200
    favs = resp.json()
    assert len(favs["series"]) == 1
    assert favs["series"][0]["id"] == series.id
    assert favs["series"][0]["media_type"] == "series"

    resp = client.delete(f"/api/series/{series.id}/favorite", headers=auth_headers)
    assert resp.status_code == 204
    resp = client.get("/api/favorites", headers=auth_headers)
    assert resp.json()["series"] == []


def test_favorite_unknown_movie_404(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    resp = client.post("/api/movies/99999/favorite", headers=auth_headers)
    assert resp.status_code == 404


def test_favorite_per_user_isolation(
    client: TestClient, db_session: Session
) -> None:
    movie = _add_movie(db_session)

    # User A registers and favorites
    resp = client.post(
        "/api/auth/register",
        json={"username": "alice", "password": "supersecret123"},
    )
    assert resp.status_code == 201
    headers_a = {"Authorization": f"Bearer {resp.json()['token']}"}
    assert (
        client.post(f"/api/movies/{movie.id}/favorite", headers=headers_a).status_code
        == 204
    )

    # User B does not see the favorite
    resp = client.post(
        "/api/auth/register",
        json={"username": "bob", "password": "supersecret123"},
    )
    headers_b = {"Authorization": f"Bearer {resp.json()['token']}"}
    resp = client.get("/api/movies", headers=headers_b)
    assert resp.json()[0]["is_favorite"] is False
