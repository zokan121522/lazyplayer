"""Tests for the series catalog, episodes and per-user progress."""

from __future__ import annotations

from pathlib import Path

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


# ─── Series consolidation (tag-variant folders → one canonical row) ─────────


def test_upsert_by_folder_consolidates_tag_variant(db_session: Session) -> None:
    """A tag/season variant of an existing show must reuse the canonical row.

    'Silo - Temporada 1 [HDTV][Cap.104]' and 'Silo' share the same derived
    title, so the second upsert must NOT create a duplicate series.
    """
    canonical, first_created = repo.upsert_by_folder(
        db_session, folder_name="Silo", title="Silo"
    )
    variant, second_created = repo.upsert_by_folder(
        db_session,
        folder_name="Silo - Temporada 1 [HDTV][Cap.104]",
        title="Silo - Temporada 1 [HDTV][Cap.104]",
    )

    assert first_created is True
    assert second_created is False
    assert variant.id == canonical.id
    assert repo.list_series(db_session) == [canonical]


def test_upsert_by_folder_normalizes_legacy_ghost_row(db_session: Session) -> None:
    """A legacy row with a variant folder name becomes the canonical one.

    Production ghosts were created by the old exact-folder matching. The
    scanner emits the derived title as the folder, so upserting 'Silo' must
    reuse the existing variant row and normalize its folder name.
    """
    ghost, _ = repo.upsert_by_folder(
        db_session,
        folder_name="Silo - Temporada 1 [HDTV][Cap.104]",
        title="Silo - Temporada 1 [HDTV][Cap.104]",
    )

    canonical, created = repo.upsert_by_folder(
        db_session, folder_name="Silo", title="Silo"
    )

    assert created is False
    assert canonical.id == ghost.id
    assert canonical.folder_name == "Silo"
    assert repo.list_series(db_session) == [canonical]


def test_upsert_by_folder_keeps_distinct_shows_separate(db_session: Session) -> None:
    """Shows whose titles merely share a word must not be merged."""
    silo, _ = repo.upsert_by_folder(db_session, folder_name="Silo", title="Silo")
    silo_run, _ = repo.upsert_by_folder(
        db_session, folder_name="Silo Run", title="Silo Run"
    )

    assert silo.id != silo_run.id
    assert len(repo.list_series(db_session)) == 2


def test_delete_series_without_episodes_removes_only_orphans(
    db_session: Session,
) -> None:
    """Series left with zero episodes (after a rescan) are deleted, others kept."""
    canonical, _ = repo.upsert_by_folder(
        db_session, folder_name="Silo", title="Silo"
    )
    repo.upsert_episode(
        db_session,
        file_path="/media/Silo/S01E01.mkv",
        file_name="S01E01.mkv",
        series_id=canonical.id,
        season_number=1,
        episode_number=1,
        title="Pilot",
    )
    # Ghost rows in production were created by the OLD exact-matching code and
    # coexist with the canonical row — insert directly to simulate a leftover.
    ghost = Series(
        folder_name="Silo - Temporada 1 [HDTV][Cap.104]",
        title="Silo - Temporada 1 [HDTV][Cap.104]",
    )
    db_session.add(ghost)
    db_session.commit()
    db_session.refresh(ghost)

    removed = repo.delete_series_without_episodes(db_session)

    assert removed == 1
    assert repo.get_series_by_id(db_session, ghost.id) is None
    assert repo.get_series_by_id(db_session, canonical.id) is not None


@pytest.mark.asyncio
async def test_scan_and_enrich_series_consolidates_and_reports_removed(
    db_session: Session,
) -> None:
    """A rescan reassigns episodes by file path and deletes the ghost series.

    Seeds the exact mess seen in production: a canonical 'Silo' series and a
    ghost 'Silo - Temporada 1 [HDTV][Cap.104]' series holding episodes. After
    enriching the scan entries, every episode lands on the canonical series,
    the ghost is removed, and the 4-tuple reports it.
    """
    canonical, _ = repo.upsert_by_folder(
        db_session, folder_name="Silo", title="Silo"
    )
    ghost = Series(
        folder_name="Silo - Temporada 1 [HDTV][Cap.104]",
        title="Silo - Temporada 1 [HDTV][Cap.104]",
    )
    db_session.add(ghost)
    db_session.commit()
    db_session.refresh(ghost)
    ep_canonical_path = "/media/Silo/S01E01.mkv"
    ep_ghost_path = "/media/Silo - Temporada 1 [HDTV][Cap.104]/Cap.104.mkv"
    repo.upsert_episode(
        db_session,
        file_path=ep_canonical_path,
        file_name="S01E01.mkv",
        series_id=canonical.id,
        season_number=1,
        episode_number=1,
        title="Cap.101",
    )
    repo.upsert_episode(
        db_session,
        file_path=ep_ghost_path,
        file_name="Cap.104.mkv",
        series_id=ghost.id,
        season_number=1,
        episode_number=4,
        title="Cap.104",
    )

    entries = [
        {
            "folder": "Silo",
            "title": "Silo",
            "year": None,
            "episodes": [
                {
                    "path": Path(ep_canonical_path),
                    "season": 1,
                    "episode": 1,
                    "title": "Cap.101",
                },
                {
                    "path": Path(ep_ghost_path),
                    "season": 1,
                    "episode": 4,
                    "title": "Cap.104",
                },
            ],
        }
    ]

    series_count, created, updated, removed = await metadata.scan_and_enrich_series(
        db_session, entries
    )

    assert series_count == 1
    assert created == 0
    assert updated == 2
    assert removed == 1
    assert repo.episode_count(db_session, canonical.id) == 2
    assert repo.get_series_by_id(db_session, ghost.id) is None
    # The episode that lived on the ghost series now belongs to the canonical one.
    assert (
        repo.get_episode_by_file_path(db_session, ep_ghost_path).series_id
        == canonical.id
    )
