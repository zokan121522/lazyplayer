"""Storage summary: where everything lives and how much room is left."""

from __future__ import annotations

from collections import namedtuple
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings

Usage = namedtuple("Usage", "total used free")


def _write(path: Path, size: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x" * size)


def test_storage_needs_a_session(client: TestClient) -> None:
    assert client.get("/api/storage").status_code == 401


def test_storage_breaks_down_the_disk(
    client: TestClient,
    auth_headers: dict[str, str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _write(tmp_path / "Movies" / "A" / "a.mp4", 500)
    _write(tmp_path / "Series" / "S" / "e.mkv", 300)
    _write(tmp_path / "_Originales" / "a.mkv", 200)
    _write(tmp_path / ".hls_cache" / "k" / "seg.m4s", 40)
    _write(tmp_path / "_Fichas" / "p.jpg", 10)
    monkeypatch.setattr(get_settings(), "media_path", str(tmp_path))
    monkeypatch.setattr(get_settings(), "host_media_path", "/Volumes/Disco/cine")
    monkeypatch.setattr("shutil.disk_usage", lambda _: Usage(10_000, 4_000, 6_000))

    body = client.get("/api/storage", headers=auth_headers).json()

    assert body["path"] == "/Volumes/Disco/cine"
    assert (body["total"], body["used"], body["free"]) == (10_000, 4_000, 6_000)
    assert {p["label"]: p["bytes"] for p in body["parts"]} == {
        "Películas": 500,
        "Series": 300,
        "Originales": 200,
        "Caché y fichas": 50,
        "Otras cosas": 4_000 - 1_050,
    }


def test_storage_without_the_disk(
    client: TestClient,
    auth_headers: dict[str, str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(get_settings(), "media_path", str(tmp_path / "nope"))
    response = client.get("/api/storage", headers=auth_headers)
    assert response.status_code == 503
