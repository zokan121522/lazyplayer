"""Tests for the catalog search endpoint."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.repositories import movies as movies_repo
from app.repositories import series as series_repo


def _seed_movie(db_session: Session, title: str, year: int = 2014) -> int:
    movie, _ = movies_repo.upsert_by_file_path(
        db_session,
        file_path=f"/media/{title.replace(' ', '.')}.{year}.mp4",
        file_name=f"{title.replace(' ', '.')}.{year}.mp4",
        title=title,
        year=year,
        genres=["Ciencia ficción"],
    )
    return movie.id


def _seed_series(db_session: Session, title: str, year: int = 2008) -> int:
    series, _ = series_repo.upsert_by_folder(
        db_session,
        folder_name=title,
        title=title,
        year=year,
        genres=["Drama"],
    )
    return series.id


def test_search_matches_title_case_insensitive(
    client: TestClient, auth_headers: dict[str, str], db_session: Session
) -> None:
    movie_id = _seed_movie(db_session, "Interstellar")

    resp = client.get("/api/search?q=inter", headers=auth_headers)

    assert resp.status_code == 200
    data = resp.json()
    assert [m["id"] for m in data["movies"]] == [movie_id]
    assert data["series"] == []


def test_search_matches_original_title(
    client: TestClient, auth_headers: dict[str, str], db_session: Session
) -> None:
    movie_id = _seed_movie(db_session, "Inception")
    movie = movies_repo.get_by_id(db_session, movie_id)
    assert movie is not None
    movies_repo.update(db_session, movie, original_title="Origen")

    resp = client.get("/api/search?q=origen", headers=auth_headers)

    assert resp.status_code == 200
    data = resp.json()
    assert [m["id"] for m in data["movies"]] == [movie_id]


def test_search_matches_file_name_before_enrichment(
    client: TestClient, auth_headers: dict[str, str], db_session: Session
) -> None:
    """Search must surface files by their on-disk name, not only TMDB title."""
    _seed_movie(db_session, "Interstellar")
    movie, _ = movies_repo.upsert_by_file_path(
        db_session,
        file_path="/media/backup/Oppenheimer.2023.1080p.mp4",
        file_name="Oppenheimer.2023.1080p.mp4",
        title="Oppenheimer",
    )

    resp = client.get("/api/search?q=1080p", headers=auth_headers)

    assert resp.status_code == 200
    data = resp.json()
    assert [m["id"] for m in data["movies"]] == [movie.id]


def test_search_series_and_movies_together(
    client: TestClient, auth_headers: dict[str, str], db_session: Session
) -> None:
    movie_id = _seed_movie(db_session, "The Matrix")
    series_id = _seed_series(db_session, "The Matrix: Resurrections")

    resp = client.get("/api/search?q=matrix", headers=auth_headers)

    assert resp.status_code == 200
    data = resp.json()
    assert [m["id"] for m in data["movies"]] == [movie_id]
    assert [s["id"] for s in data["series"]] == [series_id]
    assert data["series"][0]["episode_count"] == 0


def test_search_no_results(
    client: TestClient, auth_headers: dict[str, str], db_session: Session
) -> None:
    _seed_movie(db_session, "Interstellar")

    resp = client.get("/api/search?q=zzzznothing", headers=auth_headers)

    assert resp.status_code == 200
    assert resp.json() == {"movies": [], "series": []}


def test_search_requires_auth(
    client: TestClient, db_session: Session
) -> None:
    _seed_movie(db_session, "Interstellar")

    resp = client.get("/api/search?q=inter")

    assert resp.status_code == 401


def test_search_empty_query_rejected(
    client: TestClient, auth_headers: dict[str, str], db_session: Session
) -> None:
    resp = client.get("/api/search?q=", headers=auth_headers)

    assert resp.status_code == 422
