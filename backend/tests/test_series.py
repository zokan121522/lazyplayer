"""Tests for the series catalog, episodes and per-user progress."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.repositories import series as repo
from app.repositories.series import Series
from app.services import metadata


def _seed_series(db_session: Session) -> tuple[Series, list[int]]:
    """Create a show with two episodes (S1E1, S1E2) and return (series, ep_ids)."""
    series, _ = repo.upsert_by_folder(
        db_session,
        folder_name="Breaking Bad",
        title="Breaking Bad",
        year=2008,
        genres=["Drama"],
        rating=9.5,
    )
    ep_ids: list[int] = []
    for ep_num, name in [(1, "Pilot"), (2, "Cat's in the Bag")]:
        episode, _ = repo.upsert_episode(
            db_session,
            file_path=f"/media/Series/Breaking Bad/Season 1/S01E{ep_num:02d}.mp4",
            file_name=f"S01E{ep_num:02d}.mp4",
            series_id=series.id,
            season_number=1,
            episode_number=ep_num,
            title=name,
            duration_sec=3600,
        )
        ep_ids.append(episode.id)
    return series, ep_ids


def test_list_series(
    client: TestClient, auth_headers: dict[str, str], db_session: Session
) -> None:
    series, _ = _seed_series(db_session)

    resp = client.get("/api/series", headers=auth_headers)

    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    assert data[0]["id"] == series.id
    assert data[0]["title"] == "Breaking Bad"
    assert data[0]["episode_count"] == 2


def test_get_series_detail_groups_seasons(
    client: TestClient, auth_headers: dict[str, str], db_session: Session
) -> None:
    series, ep_ids = _seed_series(db_session)

    resp = client.get(f"/api/series/{series.id}", headers=auth_headers)

    assert resp.status_code == 200
    data = resp.json()
    assert data["episode_count"] == 2
    assert len(data["seasons"]) == 1
    assert data["seasons"][0]["season_number"] == 1
    assert [e["id"] for e in data["seasons"][0]["episodes"]] == ep_ids
    # Fresh user has no progress.
    for episode in data["seasons"][0]["episodes"]:
        assert episode["progress_percent"] == 0.0


def test_get_series_404_for_unknown(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    resp = client.get("/api/series/9999", headers=auth_headers)

    assert resp.status_code == 404


def test_get_episode_with_progress(
    client: TestClient, auth_headers: dict[str, str], db_session: Session
) -> None:
    _, ep_ids = _seed_series(db_session)

    resp = client.get(f"/api/episodes/{ep_ids[0]}", headers=auth_headers)

    assert resp.status_code == 200
    data = resp.json()
    assert data["id"] == ep_ids[0]
    assert data["title"] == "Pilot"
    assert data["season_number"] == 1
    assert data["episode_number"] == 1
    assert data["progress_percent"] == 0.0


def test_save_episode_progress(
    client: TestClient, auth_headers: dict[str, str], db_session: Session
) -> None:
    _, ep_ids = _seed_series(db_session)

    resp = client.post(
        f"/api/episodes/{ep_ids[0]}/progress",
        headers=auth_headers,
        json={"progress_sec": 1800, "duration_sec": 3600},
    )

    assert resp.status_code == 200
    assert resp.json()["progress_percent"] == 50.0

    # Persisted: a subsequent GET returns it.
    detail = client.get(f"/api/episodes/{ep_ids[0]}", headers=auth_headers)
    assert detail.json()["progress_percent"] == 50.0


def test_progress_is_isolated_per_user(
    client: TestClient, auth_headers: dict[str, str], db_session: Session
) -> None:
    _, ep_ids = _seed_series(db_session)

    client.post(
        f"/api/episodes/{ep_ids[0]}/progress",
        headers=auth_headers,
        json={"progress_sec": 1800, "duration_sec": 3600},
    )

    # A second user registers and must see zero progress.
    second = client.post(
        "/api/auth/register",
        json={"username": "second_user", "password": "anotherpassword"},
    )
    assert second.status_code == 201
    other_headers = {
        "Authorization": f"Bearer {second.json()['token']}"
    }

    detail = client.get(f"/api/episodes/{ep_ids[0]}", headers=other_headers)
    assert detail.status_code == 200
    assert detail.json()["progress_percent"] == 0.0


def test_episode_stream_404_when_file_missing(
    client: TestClient, auth_headers: dict[str, str], db_session: Session
) -> None:
    _, ep_ids = _seed_series(db_session)

    resp = client.get(f"/api/episodes/{ep_ids[0]}/stream", headers=auth_headers)

    assert resp.status_code == 404


def test_episode_stream_serves_file_via_query_token(
    client: TestClient, auth_headers: dict[str, str], db_session: Session, tmp_path
) -> None:
    media = tmp_path / "S01E01.mp4"
    media.write_bytes(b"fake-episode-bytes")
    series, _ = repo.upsert_by_folder(
        db_session, folder_name="Show", title="Show"
    )
    ep, _ = repo.upsert_episode(
        db_session,
        file_path=str(media),
        file_name=media.name,
        series_id=series.id,
        season_number=1,
        episode_number=1,
        title="First",
    )

    token = auth_headers["Authorization"].removeprefix("Bearer ")

    resp = client.get(f"/api/episodes/{ep.id}/stream?token={token}")

    assert resp.status_code == 200
    assert resp.content == b"fake-episode-bytes"


def test_episode_stream_rejects_missing_token(
    client: TestClient, db_session: Session
) -> None:
    _, ep_ids = _seed_series(db_session)

    resp = client.get(f"/api/episodes/{ep_ids[0]}/stream")

    assert resp.status_code == 401


def test_episode_404_for_unknown(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    resp = client.get("/api/episodes/9999", headers=auth_headers)

    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_enrich_series_folder_without_tmdb(db_session: Session) -> None:
    """Regression: enrich_series_folder must not crash when TMDB is not configured.

    ``folder_name`` was passed both inside ``fields`` and positionally, which
    raised ``TypeError: upsert_by_folder() got multiple values for 'folder_name'``.
    """
    series = await metadata.enrich_series_folder(
        db_session,
        folder="Invasion",
        title="Invasion",
        year=None,
    )

    assert series.id is not None
    assert series.folder_name == "Invasion"
