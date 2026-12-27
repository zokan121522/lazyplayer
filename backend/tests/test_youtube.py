"""Tests for the YouTube downloads API (network calls mocked)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.api import youtube as youtube_api
from app.repositories import youtube_downloads as repo

_DESCRIPTION = (
    "Curso desde cero.\n\n"
    "00:00:00 | Introducción\n"
    "00:05:22 | 2 - Historia\n"
    "01:18:53 | 18 - Ejercicios: primeros pasos"
)


@pytest.fixture()
def _no_youtube_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Mock metadata extraction + queueing so tests never hit YouTube."""

    def fake_extract(url: str) -> dict | None:
        return {
            "title": "Curso COMPLETO de JavaScript",
            "description": _DESCRIPTION,
            "thumbnail_url": "https://i.ytimg.com/vi/x/0.jpg",
            "uploader": "MoureDev by Brais Moure",
            "duration_sec": 22830,
        }

    monkeypatch.setattr(youtube_api, "extract_metadata", fake_extract)
    monkeypatch.setattr(youtube_api, "enqueue_download", lambda *_: None)


def _create(client: TestClient, auth_headers: dict[str, str], **overrides: str) -> dict:
    body = {"url": "https://www.youtube.com/watch?v=1glVfFxj8a4", **overrides}
    resp = client.post("/api/youtube/downloads", json=body, headers=auth_headers)
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_create_captures_description(
    client: TestClient, auth_headers: dict[str, str], _no_youtube_network
) -> None:
    """POST stores the metadata — including the description with checkpoints."""
    payload = _create(client, auth_headers)

    assert payload["title"] == "Curso COMPLETO de JavaScript"
    assert payload["description"] == _DESCRIPTION
    assert payload["uploader"] == "MoureDev by Brais Moure"
    assert payload["duration_sec"] == 22830
    assert payload["status"] == "pending"
    assert payload["quality"] == "maxima"
    assert payload["progress_percent"] == 0


def test_create_honours_quality(
    client: TestClient, auth_headers: dict[str, str], _no_youtube_network
) -> None:
    """A non-default quality preset is stored."""
    payload = _create(client, auth_headers, quality="720p")
    assert payload["quality"] == "720p"


def test_create_rejects_unknown_quality(
    client: TestClient, auth_headers: dict[str, str], _no_youtube_network
) -> None:
    """An unsupported quality preset is a 422."""
    resp = client.post(
        "/api/youtube/downloads",
        json={"url": "https://youtu.be/abc", "quality": "4k"},
        headers=auth_headers,
    )
    assert resp.status_code == 422


def test_create_rejects_unresolvable_url(
    client: TestClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """When yt-dlp cannot read the URL we return 422, not 500."""
    monkeypatch.setattr(youtube_api, "extract_metadata", lambda url: None)
    resp = client.post(
        "/api/youtube/downloads",
        json={"url": "https://www.youtube.com/watch?v=invalid"},
        headers=auth_headers,
    )
    assert resp.status_code == 422


def test_list_returns_newest_first(
    client: TestClient, auth_headers: dict[str, str], _no_youtube_network
) -> None:
    """GET lists downloads, newest first."""
    first = _create(client, auth_headers, url="https://youtu.be/aaa")
    second = _create(client, auth_headers, url="https://youtu.be/bbb")

    resp = client.get("/api/youtube/downloads", headers=auth_headers)
    assert resp.status_code == 200
    rows = resp.json()
    assert [r["id"] for r in rows] == [second["id"], first["id"]]


def test_delete_removes_row_and_returns_204(
    client: TestClient,
    auth_headers: dict[str, str],
    db_session,
    _no_youtube_network,
) -> None:
    """DELETE removes the row; subsequent GET lists it as gone."""
    payload = _create(client, auth_headers)

    resp = client.delete(f"/api/youtube/downloads/{payload['id']}", headers=auth_headers)
    assert resp.status_code == 204
    assert repo.get_by_id(db_session, payload["id"]) is None


def test_delete_missing_returns_404(
    client: TestClient, auth_headers: dict[str, str], _no_youtube_network
) -> None:
    """Deleting a download that does not exist is a 404."""
    resp = client.delete("/api/youtube/downloads/9999", headers=auth_headers)
    assert resp.status_code == 404


def test_stream_pending_returns_404(
    client: TestClient,
    auth_headers: dict[str, str],
    _no_youtube_network,
) -> None:
    """A download that is not ready cannot be streamed yet."""
    payload = _create(client, auth_headers)
    resp = client.get(
        f"/api/youtube/downloads/{payload['id']}/stream", headers=auth_headers
    )
    assert resp.status_code == 404


def test_stream_ready_serves_file(
    client: TestClient,
    auth_headers: dict[str, str],
    db_session,
    tmp_path,
    _no_youtube_network,
) -> None:
    """A ready download with an existing file is served (Range-capable)."""
    payload = _create(client, auth_headers)
    video = tmp_path / "video.mp4"
    video.write_bytes(b"fake-mp4-content")

    repo.update_status(
        db_session, payload["id"], "ready", file_path=str(video)
    )

    resp = client.get(
        f"/api/youtube/downloads/{payload['id']}/stream", headers=auth_headers
    )
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("video/mp4")
    assert resp.content == b"fake-mp4-content"


def _fake_session_factory(session):
    """Context manager yielding a fixed session (stands in for SessionLocal)."""

    class _FakeSession:
        def __enter__(self):
            return session

        def __exit__(self, *exc) -> None:
            return None

    return _FakeSession()


def test_progress_hook_persists_throttled_and_never_decreases(
    monkeypatch: pytest.MonkeyPatch, db_session
) -> None:
    """Progress writes are throttled to 1/s and floored at the max seen."""
    from app.services import youtube_downloader as downloader

    monkeypatch.setattr(downloader, "SessionLocal", lambda: _fake_session_factory(db_session))

    row = repo.create(
        db_session,
        url="https://youtu.be/hook-test",
        title="Hook test",
        quality="maxima",
        description=None,
        thumbnail_url=None,
        uploader=None,
        duration_sec=None,
    )

    clock = {"now": 0.0}
    monkeypatch.setattr(downloader.time, "monotonic", lambda: clock["now"])
    hook = downloader._progress_hook(row.id)

    def download_event(downloaded: int, total: int = 1000) -> dict:
        return {
            "status": "downloading",
            "downloaded_bytes": downloaded,
            "total_bytes": total,
        }

    clock["now"] = 0.0
    hook(download_event(500))  # 50% — first event always persists
    assert repo.get_by_id(db_session, row.id).progress_percent == 50

    clock["now"] = 0.5
    hook(download_event(200))  # 20% — inside the throttle window: skipped
    assert repo.get_by_id(db_session, row.id).progress_percent == 50

    clock["now"] = 1.0
    hook(download_event(300))  # 30% — throttle passes, floor keeps 50
    assert repo.get_by_id(db_session, row.id).progress_percent == 50

    clock["now"] = 2.0
    hook(download_event(700))  # 70% — new high-water mark
    assert repo.get_by_id(db_session, row.id).progress_percent == 70

    clock["now"] = 3.0
    hook(download_event(650))  # 65% — floor holds 70
    assert repo.get_by_id(db_session, row.id).progress_percent == 70


def test_progress_hook_ignores_non_download_events(
    monkeypatch: pytest.MonkeyPatch, db_session
) -> None:
    """'finished' events or unknown total sizes never write (or crash)."""
    from app.services import youtube_downloader as downloader

    monkeypatch.setattr(downloader, "SessionLocal", lambda: _fake_session_factory(db_session))

    row = repo.create(
        db_session,
        url="https://youtu.be/hook-test-2",
        title="Hook test 2",
        quality="720p",
        description=None,
        thumbnail_url=None,
        uploader=None,
        duration_sec=None,
    )

    hook = downloader._progress_hook(row.id)

    hook({"status": "finished", "downloaded_bytes": 1000, "total_bytes": 1000})
    hook({"status": "downloading", "downloaded_bytes": 1000, "total_bytes": None})
    assert repo.get_by_id(db_session, row.id).progress_percent == 0

    # A missing row never crashes the download thread.
    downloader._progress_hook(99999)(
        {"status": "downloading", "downloaded_bytes": 500, "total_bytes": 1000}
    )


def _create_category(
    client: TestClient, auth_headers: dict[str, str], **overrides: str
) -> dict:
    body = {"name": "Curso", "color": "#e50914", **overrides}
    resp = client.post("/api/youtube/categories", json=body, headers=auth_headers)
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_category_create_list_and_payload(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """POST stores the category; GET lists it; payload carries id/name/color."""
    created = _create_category(client, auth_headers)
    assert created["name"] == "Curso"
    assert created["color"] == "#e50914"
    assert created["id"] > 0

    resp = client.get("/api/youtube/categories", headers=auth_headers)
    assert resp.status_code == 200
    assert [c["id"] for c in resp.json()] == [created["id"]]


def test_category_create_duplicate_name_409(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """A second category with the same name is a 409."""
    _create_category(client, auth_headers)
    resp = client.post(
        "/api/youtube/categories",
        json={"name": "Curso", "color": "#22c55e"},
        headers=auth_headers,
    )
    assert resp.status_code == 409


def test_category_rename_recolor(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """PATCH renames and recolors a category."""
    created = _create_category(client, auth_headers)
    resp = client.patch(
        f"/api/youtube/categories/{created['id']}",
        json={"name": "Desarrollo", "color": "#3b82f6"},
        headers=auth_headers,
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["name"] == "Desarrollo"
    assert body["color"] == "#3b82f6"


def test_category_rename_duplicate_409(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """Renaming a category onto an existing name is a 409."""
    first = _create_category(client, auth_headers, name="Curso")
    _create_category(client, auth_headers, name="Música")
    resp = client.patch(
        f"/api/youtube/categories/{first['id']}",
        json={"name": "Música", "color": "#e50914"},
        headers=auth_headers,
    )
    assert resp.status_code == 409


def test_category_delete_missing_404(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """Deleting a category that does not exist is a 404."""
    resp = client.delete("/api/youtube/categories/9999", headers=auth_headers)
    assert resp.status_code == 404


def test_assign_category_to_download(
    client: TestClient, auth_headers: dict[str, str], _no_youtube_network
) -> None:
    """PUT assigns a category; the payload then exposes category_id."""
    category = _create_category(client, auth_headers)
    download = _create(client, auth_headers)
    assert download["category_id"] is None

    resp = client.put(
        f"/api/youtube/downloads/{download['id']}/category",
        json={"category_id": category["id"]},
        headers=auth_headers,
    )
    assert resp.status_code == 200
    assert resp.json()["category_id"] == category["id"]

    listed = client.get("/api/youtube/downloads", headers=auth_headers).json()
    assert listed[0]["category_id"] == category["id"]


def test_assign_category_clears_with_null(
    client: TestClient, auth_headers: dict[str, str], _no_youtube_network
) -> None:
    """PUT with category_id=None clears the assignment."""
    category = _create_category(client, auth_headers)
    download = _create(client, auth_headers)
    client.put(
        f"/api/youtube/downloads/{download['id']}/category",
        json={"category_id": category["id"]},
        headers=auth_headers,
    )
    resp = client.put(
        f"/api/youtube/downloads/{download['id']}/category",
        json={"category_id": None},
        headers=auth_headers,
    )
    assert resp.status_code == 200
    assert resp.json()["category_id"] is None


def test_assign_category_missing_download_404(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """Assigning a category to a missing download is a 404."""
    category = _create_category(client, auth_headers)
    resp = client.put(
        "/api/youtube/downloads/9999/category",
        json={"category_id": category["id"]},
        headers=auth_headers,
    )
    assert resp.status_code == 404


def test_assign_missing_category_404(
    client: TestClient, auth_headers: dict[str, str], _no_youtube_network
) -> None:
    """Assigning a non-existent category is a 404."""
    download = _create(client, auth_headers)
    resp = client.put(
        f"/api/youtube/downloads/{download['id']}/category",
        json={"category_id": 9999},
        headers=auth_headers,
    )
    assert resp.status_code == 404


def test_delete_category_sets_downloads_to_null(
    client: TestClient,
    auth_headers: dict[str, str],
    db_session,
    _no_youtube_network,
) -> None:
    """Deleting a category clears it from downloads (SET NULL), keeps rows."""
    category = _create_category(client, auth_headers)
    download = _create(client, auth_headers)
    client.put(
        f"/api/youtube/downloads/{download['id']}/category",
        json={"category_id": category["id"]},
        headers=auth_headers,
    )

    resp = client.delete(f"/api/youtube/categories/{category['id']}", headers=auth_headers)
    assert resp.status_code == 204

    # The shared session caches the download row; force a re-read so the
    # ON DELETE SET NULL (applied by the DB) is visible.
    db_session.expire_all()
    row = repo.get_by_id(db_session, download["id"])
    assert row is not None
    assert row.category_id is None


def test_watch_progress_save_and_list(
    client: TestClient, auth_headers: dict[str, str], _no_youtube_network
) -> None:
    """POST progress persists watch_sec; list/get expose watch_sec/percent."""
    download = _create(client, auth_headers)
    download_id = download["id"]

    assert download["watch_sec"] == 0
    assert download["watch_percent"] == 0.0

    resp = client.post(
        f"/api/youtube/downloads/{download_id}/progress",
        json={"progress_sec": 11415, "duration_sec": 22830},
        headers=auth_headers,
    )
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["watch_sec"] == 11415
    assert payload["watch_percent"] == 50.0

    listed = client.get("/api/youtube/downloads", headers=auth_headers).json()
    row = next(r for r in listed if r["id"] == download_id)
    assert row["watch_sec"] == 11415
    assert row["watch_percent"] == 50.0

    got = client.get(
        f"/api/youtube/downloads/{download_id}", headers=auth_headers
    ).json()
    assert got["watch_sec"] == 11415


def test_watch_progress_is_per_user(
    client: TestClient,
    auth_headers: dict[str, str],
    other_auth_headers: dict[str, str],
    _no_youtube_network,
) -> None:
    """Progress is scoped to the caller; another user sees 0."""
    download = _create(client, auth_headers)
    download_id = download["id"]

    client.post(
        f"/api/youtube/downloads/{download_id}/progress",
        json={"progress_sec": 500, "duration_sec": 22830},
        headers=auth_headers,
    )

    other = client.get(
        f"/api/youtube/downloads/{download_id}", headers=other_auth_headers
    ).json()
    assert other["watch_sec"] == 0


def test_watch_progress_updates_existing(
    client: TestClient, auth_headers: dict[str, str], _no_youtube_network
) -> None:
    """Repeated saves update the same row (no duplicates)."""
    download = _create(client, auth_headers)
    download_id = download["id"]

    client.post(
        f"/api/youtube/downloads/{download_id}/progress",
        json={"progress_sec": 100, "duration_sec": 22830},
        headers=auth_headers,
    )
    client.post(
        f"/api/youtube/downloads/{download_id}/progress",
        json={"progress_sec": 200, "duration_sec": 22830},
        headers=auth_headers,
    )

    got = client.get(
        f"/api/youtube/downloads/{download_id}", headers=auth_headers
    ).json()
    assert got["watch_sec"] == 200


def test_watch_progress_missing_download_404(
    client: TestClient, auth_headers: dict[str, str], _no_youtube_network
) -> None:
    """Saving progress for a missing download is a 404."""
    resp = client.post(
        "/api/youtube/downloads/9999/progress",
        json={"progress_sec": 10, "duration_sec": 100},
        headers=auth_headers,
    )
    assert resp.status_code == 404


def test_delete_download_clears_watch_progress(
    client: TestClient,
    auth_headers: dict[str, str],
    db_session,
    _no_youtube_network,
) -> None:
    """Deleting a download removes its progress rows (FK CASCADE)."""
    from sqlalchemy import select

    from app.models.user_progress import UserProgress

    download = _create(client, auth_headers)
    download_id = download["id"]
    client.post(
        f"/api/youtube/downloads/{download_id}/progress",
        json={"progress_sec": 500, "duration_sec": 22830},
        headers=auth_headers,
    )

    # Sanity: the progress row exists before deletion.
    stmt = select(UserProgress).where(
        UserProgress.download_id == download_id
    )
    assert db_session.scalar(stmt) is not None

    resp = client.delete(
        f"/api/youtube/downloads/{download_id}", headers=auth_headers
    )
    assert resp.status_code == 204

    db_session.expire_all()
    assert db_session.scalar(stmt) is None


def _use_youtube_dir(monkeypatch: pytest.MonkeyPatch, directory) -> None:
    """Point the import endpoint at a temp dir and stub ffprobe probing."""
    monkeypatch.setattr(
        youtube_api,
        "get_settings",
        lambda: SimpleNamespace(youtube_dir=str(directory)),
    )
    monkeypatch.setattr(youtube_api, "_probe_duration", lambda _path: 1234)


def test_import_creates_ready_rows_for_new_files(
    client: TestClient, auth_headers: dict[str, str], tmp_path, monkeypatch
) -> None:
    """New flat video files become ready imported rows."""
    _use_youtube_dir(monkeypatch, tmp_path)
    (tmp_path / "9.mp4").write_bytes(b"a")
    (tmp_path / "10.MKV").write_bytes(b"b")
    (tmp_path / "notes.txt").write_text("ignore me")

    resp = client.post("/api/youtube/import", headers=auth_headers)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["imported"] == 2
    assert body["skipped"] == 0

    by_title = {item["title"]: item for item in body["items"]}
    assert set(by_title) == {"Vídeo 9", "Vídeo 10"}
    nine = by_title["Vídeo 9"]
    assert nine["status"] == "ready"
    assert nine["progress_percent"] == 100
    assert nine["quality"] == "unknown"
    assert nine["duration_sec"] == 1234
    assert nine["url"] == "reimportado://9.mp4"


def test_import_skips_existing_files(
    client: TestClient, auth_headers: dict[str, str], tmp_path, monkeypatch
) -> None:
    """A second import run skips files already tracked in the DB."""
    _use_youtube_dir(monkeypatch, tmp_path)
    (tmp_path / "42.mp4").write_bytes(b"x")

    first = client.post("/api/youtube/import", headers=auth_headers).json()
    assert first["imported"] == 1
    assert first["skipped"] == 0

    second = client.post("/api/youtube/import", headers=auth_headers).json()
    assert second["imported"] == 0
    assert second["skipped"] == 1
    assert second["items"] == []


def test_import_missing_dir_returns_zero(
    client: TestClient, auth_headers: dict[str, str], tmp_path, monkeypatch
) -> None:
    """A non-existent youtube_dir yields an empty result, never a crash."""
    _use_youtube_dir(monkeypatch, tmp_path / "does-not-exist")

    resp = client.post("/api/youtube/import", headers=auth_headers)
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"imported": 0, "skipped": 0, "items": []}
