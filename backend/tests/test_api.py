"""Tests for the movie catalog + streaming API."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.repositories import movies as repo


def _seed_movie(db_session: Session) -> int:
    movie, _ = repo.upsert_by_file_path(
        db_session,
        file_path="/media/Interstellar.2014.mp4",
        file_name="Interstellar.2014.mp4",
        title="Interstellar",
        year=2014,
        genres=["Ciencia ficción"],
        duration_sec=7200,
        progress_sec=3600,
    )
    return movie.id


def test_list_movies(
    client: TestClient, auth_headers: dict[str, str], db_session: Session
) -> None:
    movie_id = _seed_movie(db_session)
    client.post(
        f"/api/movies/{movie_id}/progress",
        headers=auth_headers,
        json={"progress_sec": 3600, "duration_sec": 7200},
    )

    resp = client.get("/api/movies", headers=auth_headers)

    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    assert data[0]["id"] == movie_id
    assert data[0]["title"] == "Interstellar"
    assert data[0]["progress_percent"] == 50.0


def test_get_movie_returns_404_for_unknown(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    resp = client.get("/api/movies/9999", headers=auth_headers)
    assert resp.status_code == 404


def test_continue_watching_row(
    client: TestClient, auth_headers: dict[str, str], db_session: Session
) -> None:
    movie_id = _seed_movie(db_session)
    client.post(
        f"/api/movies/{movie_id}/progress",
        headers=auth_headers,
        json={"progress_sec": 3600, "duration_sec": 7200},
    )

    resp = client.get("/api/movies/continue-watching", headers=auth_headers)

    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    assert data[0]["title"] == "Interstellar"


def test_continue_watching_uses_progress_duration_when_movie_duration_null(
    client: TestClient, auth_headers: dict[str, str], db_session: Session
) -> None:
    """Movies whose duration_sec is NULL (enrichment not run yet) must still
    appear in continue-watching, using the player-reported duration."""
    movie, _ = repo.upsert_by_file_path(
        db_session,
        file_path="/media/Supergirl.2026.mp4",
        file_name="Supergirl.2026.mp4",
        title="Supergirl",
    )  # duration_sec stays NULL on the movie row
    assert movie.duration_sec is None

    client.post(
        f"/api/movies/{movie.id}/progress",
        headers=auth_headers,
        json={"progress_sec": 10, "duration_sec": 6494},
    )

    resp = client.get("/api/movies/continue-watching", headers=auth_headers)

    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    assert data[0]["id"] == movie.id


def test_continue_watching_includes_unknown_duration_progress(
    client: TestClient, auth_headers: dict[str, str], db_session: Session
) -> None:
    """Progress with no duration at all (movie and progress both NULL) should
    not be hidden: progress_sec > 0 is enough to consider it 'in progress'."""
    movie, _ = repo.upsert_by_file_path(
        db_session,
        file_path="/media/Mystery.2026.mp4",
        file_name="Mystery.2026.mp4",
        title="Mystery",
    )
    client.post(
        f"/api/movies/{movie.id}/progress",
        headers=auth_headers,
        json={"progress_sec": 120},
    )

    resp = client.get("/api/movies/continue-watching", headers=auth_headers)

    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    assert data[0]["id"] == movie.id


def test_save_progress_propagates_duration_to_movie(
    client: TestClient, auth_headers: dict[str, str], db_session: Session
) -> None:
    """The player-reported duration must be written back to the movie row so
    future continue-watching queries work even before enrichment runs."""
    movie, _ = repo.upsert_by_file_path(
        db_session,
        file_path="/media/TRON.Ares.2025.mp4",
        file_name="TRON.Ares.2025.mp4",
        title="TRON: Ares",
    )
    assert movie.duration_sec is None

    client.post(
        f"/api/movies/{movie.id}/progress",
        headers=auth_headers,
        json={"progress_sec": 58, "duration_sec": 7198},
    )

    refreshed = repo.get_by_id(db_session, movie.id)
    assert refreshed is not None
    assert refreshed.duration_sec == 7198


def test_save_progress(
    client: TestClient, auth_headers: dict[str, str], db_session: Session
) -> None:
    movie_id = _seed_movie(db_session)

    resp = client.post(
        f"/api/movies/{movie_id}/progress",
        headers=auth_headers,
        json={"progress_sec": 7200, "duration_sec": 7200},
    )

    assert resp.status_code == 200
    assert resp.json()["progress_percent"] == 100.0


def test_stream_movie_serves_file(
    client: TestClient, auth_headers: dict[str, str], db_session: Session, tmp_path
) -> None:
    media = tmp_path / "clip.mp4"
    media.write_bytes(b"fake-video-bytes")
    movie, _ = repo.upsert_by_file_path(
        db_session,
        file_path=str(media),
        file_name=media.name,
        title="Clip",
    )

    resp = client.get(f"/api/movies/{movie.id}/stream", headers=auth_headers)

    assert resp.status_code == 200
    assert resp.content == b"fake-video-bytes"


def test_stream_movie_404_when_file_missing(
    client: TestClient, auth_headers: dict[str, str], db_session: Session
) -> None:
    movie, _ = repo.upsert_by_file_path(
        db_session,
        file_path="/media/Gone.2020.mp4",
        file_name="Gone.2020.mp4",
        title="Gone",
    )

    resp = client.get(f"/api/movies/{movie.id}/stream", headers=auth_headers)

    assert resp.status_code == 404


def test_stream_movie_serves_file_via_query_token(
    client: TestClient, auth_headers: dict[str, str], db_session: Session, tmp_path
) -> None:
    """The <video> element can't send headers — the token must work in the query."""
    media = tmp_path / "clip.mp4"
    media.write_bytes(b"fake-video-bytes")
    movie, _ = repo.upsert_by_file_path(
        db_session,
        file_path=str(media),
        file_name=media.name,
        title="Clip",
    )

    token = auth_headers["Authorization"].removeprefix("Bearer ")

    resp = client.get(f"/api/movies/{movie.id}/stream?token={token}")

    assert resp.status_code == 200
    assert resp.content == b"fake-video-bytes"


def test_stream_movie_rejects_missing_token(
    client: TestClient, db_session: Session, tmp_path
) -> None:
    media = tmp_path / "clip.mp4"
    media.write_bytes(b"fake-video-bytes")
    movie, _ = repo.upsert_by_file_path(
        db_session,
        file_path=str(media),
        file_name=media.name,
        title="Clip",
    )

    resp = client.get(f"/api/movies/{movie.id}/stream")

    assert resp.status_code == 401
