"""Tests for library settings (GET/PUT, TMDB key never echoed)."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.repositories import settings as repo


def test_get_settings_defaults(
    client: TestClient, auth_headers: dict[str, str], db_session: Session
) -> None:
    resp = client.get("/api/settings", headers=auth_headers)

    assert resp.status_code == 200
    data = resp.json()
    assert data["movies_dir"] == "Movies"
    assert data["series_dir"] == "Series"
    assert data["language"] == "es-ES"
    assert data["tmdb_key_set"] is False


def test_update_settings_persists_values(
    client: TestClient, auth_headers: dict[str, str], db_session: Session
) -> None:
    resp = client.put(
        "/api/settings",
        headers=auth_headers,
        json={
            "movies_dir": "Peliculas",
            "series_dir": "SeriesTv",
            "language": "en-US",
        },
    )

    assert resp.status_code == 200
    data = resp.json()
    assert data["movies_dir"] == "Peliculas"
    assert data["series_dir"] == "SeriesTv"
    assert data["language"] == "en-US"
    assert data["tmdb_key_set"] is False


def test_update_settings_stores_tmdb_key_without_echoing(
    client: TestClient, auth_headers: dict[str, str], db_session: Session
) -> None:
    resp = client.put(
        "/api/settings",
        headers=auth_headers,
        json={"movies_dir": "Movies", "series_dir": "Series", "tmdb_api_key": "super-secret-key-123"},
    )

    assert resp.status_code == 200
    data = resp.json()
    assert data["tmdb_key_set"] is True
    # The key itself must never be returned.
    assert "tmdb_api_key" not in data
    assert "super-secret-key-123" not in str(data)

    row = repo.get(db_session)
    assert row.tmdb_api_key == "super-secret-key-123"


def test_empty_tmdb_key_keeps_existing(
    client: TestClient, auth_headers: dict[str, str], db_session: Session
) -> None:
    client.put(
        "/api/settings",
        headers=auth_headers,
        json={"movies_dir": "Movies", "series_dir": "Series", "tmdb_api_key": "existing-key"},
    )

    resp = client.put(
        "/api/settings",
        headers=auth_headers,
        json={"movies_dir": "OtraCarpeta", "series_dir": "Series", "tmdb_api_key": None},
    )

    assert resp.status_code == 200
    assert resp.json()["movies_dir"] == "OtraCarpeta"
    assert resp.json()["tmdb_key_set"] is True
    assert repo.get(db_session).tmdb_api_key == "existing-key"
