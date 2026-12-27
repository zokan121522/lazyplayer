"""Torrent downloads (fake qBittorrent) and the move into the library."""

from __future__ import annotations

import base64
from pathlib import Path

import httpx
import pytest

from app.core.config import get_settings
from app.services import torrents

HASH = "a" * 40
MAGNET = f"magnet:?xt=urn:btih:{HASH}&dn=Pelicula"


class FakeQbit:
    """Stands in for the qBittorrent Web API."""

    def __init__(self) -> None:
        self.items: list[dict] = []
        self.calls: list[tuple[str, dict]] = []
        self.down = False
        self.add_reply = "Ok."

    def __call__(self, method: str, path: str, **kwargs) -> httpx.Response:
        if self.down:
            raise httpx.ConnectError("refused")
        self.calls.append((path, kwargs))
        request = httpx.Request(method, f"http://qbit{path}")
        if path == "/torrents/info":
            wanted = (kwargs.get("params") or {}).get("hashes")
            found = [i for i in self.items if wanted in (None, i["hash"])]
            return httpx.Response(200, json=found, request=request)
        text = self.add_reply if path == "/torrents/add" else ""
        return httpx.Response(200, text=text, request=request)

    def paths(self) -> list[str]:
        return [path for path, _ in self.calls]


def _item(**over) -> dict:
    item = {
        "hash": HASH,
        "name": "Pelicula",
        "size": 1000,
        "amount_left": 370,
        "progress": 0.63,
        "dlspeed": 500,
        "upspeed": 10,
        "eta": 300,
        "state": "downloading",
        "content_path": "",
    }
    item.update(over)
    return item


@pytest.fixture()
def qbit(monkeypatch: pytest.MonkeyPatch) -> FakeQbit:
    fake = FakeQbit()
    monkeypatch.setattr(torrents, "_request", fake)
    return fake


@pytest.fixture()
def media(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(get_settings(), "media_path", str(tmp_path))
    for name in ("_Torrents", "Movies", "Series"):
        (tmp_path / name).mkdir()
    return tmp_path


def test_requires_authentication(client, qbit) -> None:
    assert client.get("/api/torrents").status_code == 401
    assert client.post("/api/torrents", json={"magnet": MAGNET}).status_code == 401


def test_lists_progress(client, auth_headers, qbit, media) -> None:
    qbit.items = [_item(), _item(hash="b" * 40, progress=1, state="uploading", eta=8640000)]
    first, second = client.get("/api/torrents", headers=auth_headers).json()
    assert (first["state"], first["percent"], first["eta_sec"]) == ("downloading", 63.0, 300)
    assert (second["state"], second["eta_sec"]) == ("done", None)


def test_stops_a_download_that_does_not_fit(client, auth_headers, qbit, media) -> None:
    qbit.items = [_item(amount_left=10**18)]
    [row] = client.get("/api/torrents", headers=auth_headers).json()
    assert row["state"] == "no_space"
    assert "/torrents/stop" in qbit.paths()


def test_manager_off_is_reported(client, auth_headers, qbit) -> None:
    qbit.down = True
    resp = client.get("/api/torrents", headers=auth_headers)
    assert resp.status_code == 503
    assert resp.json()["detail"] == "No llego al gestor de torrents"


def test_adds_a_magnet_and_a_torrent_file(client, auth_headers, qbit, media) -> None:
    assert client.post("/api/torrents", json={"magnet": MAGNET}, headers=auth_headers).status_code == 204
    data = base64.b64encode(b"d4:infod4:name1:aee").decode()
    assert client.post("/api/torrents", json={"torrent_base64": data}, headers=auth_headers).status_code == 204
    assert qbit.paths() == ["/torrents/add", "/torrents/add"]


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"magnet": "http://example.org/a.torrent"},
        {"magnet": f"{MAGNET}\nhttp://127.0.0.1/x"},
        {"torrent_base64": base64.b64encode(b"<html>").decode()},
        {"torrent_base64": "%%%"},
    ],
)
def test_rejects_what_is_not_a_torrent(client, auth_headers, qbit, body) -> None:
    resp = client.post("/api/torrents", json=body, headers=auth_headers)
    assert resp.status_code == 422
    assert qbit.calls == []


def test_refused_torrent_is_reported(client, auth_headers, qbit) -> None:
    qbit.add_reply = "Fails."
    resp = client.post("/api/torrents", json={"magnet": MAGNET}, headers=auth_headers)
    assert resp.status_code == 422


def test_pause_resume_and_remove(client, auth_headers, qbit) -> None:
    for action in ("pause", "resume"):
        assert client.post(f"/api/torrents/{HASH}/{action}", headers=auth_headers).status_code == 204
    assert client.delete(f"/api/torrents/{HASH}?delete_files=true", headers=auth_headers).status_code == 204
    assert qbit.paths() == ["/torrents/stop", "/torrents/start", "/torrents/delete"]
    assert qbit.calls[-1][1]["data"] == {"hashes": HASH, "deleteFiles": "true"}


def test_never_acts_on_every_torrent_at_once(client, auth_headers, qbit) -> None:
    assert client.delete("/api/torrents/all", headers=auth_headers).status_code == 422
    assert qbit.calls == []


def _finished(qbit: FakeQbit, content: Path, **over) -> None:
    qbit.items = [_item(progress=1, amount_left=0, content_path=str(content), **over)]


def _move(client, headers, kind: str):
    return client.post(f"/api/torrents/{HASH}/library", json={"kind": kind}, headers=headers)


def test_moves_a_movie_into_the_library(client, auth_headers, qbit, media) -> None:
    content = media / "_Torrents" / "Pelicula (2020)"
    content.mkdir()
    (content / "Pelicula (2020).mkv").write_bytes(b"x")
    _finished(qbit, content)

    resp = _move(client, auth_headers, "movie")

    assert resp.status_code == 200
    assert resp.json()["warning"] is None
    moved = media / "Movies" / "Pelicula (2020)" / "Pelicula (2020).mkv"
    assert moved.is_file() and not content.exists()
    delete = next(kw for path, kw in qbit.calls if path == "/torrents/delete")
    assert delete["data"]["deleteFiles"] == "false"
    titles = [m["title"] for m in client.get("/api/movies", headers=auth_headers).json()]
    assert titles == ["Pelicula"]


def test_a_single_episode_file_gets_its_own_folder(client, auth_headers, qbit, media) -> None:
    content = media / "_Torrents" / "Serie S01E01.mkv"
    content.write_bytes(b"x")
    _finished(qbit, content)
    assert _move(client, auth_headers, "series").status_code == 200
    assert (media / "Series" / "Serie S01E01" / "Serie S01E01.mkv").is_file()


def test_refuses_to_move_an_unfinished_download(client, auth_headers, qbit, media) -> None:
    qbit.items = [_item(content_path=str(media / "_Torrents" / "a.mkv"))]
    assert _move(client, auth_headers, "movie").status_code == 409


def test_refuses_files_outside_the_torrent_folder(client, auth_headers, qbit, media) -> None:
    outside = media / "Movies" / "propia.mkv"
    outside.write_bytes(b"x")
    for content in (outside, media / "_Torrents", media / "_Torrents" / ".." / "Movies"):
        _finished(qbit, content)
        assert _move(client, auth_headers, "series").status_code == 400
    assert outside.is_file()
    assert "/torrents/delete" not in qbit.paths()


def test_refuses_without_video_or_over_an_existing_title(client, auth_headers, qbit, media) -> None:
    content = media / "_Torrents" / "libro.pdf"
    content.write_bytes(b"x")
    _finished(qbit, content)
    assert _move(client, auth_headers, "movie").status_code == 422

    content = media / "_Torrents" / "a.mkv"
    content.write_bytes(b"new")
    (media / "Movies" / "a.mkv").write_bytes(b"old")
    _finished(qbit, content)
    assert _move(client, auth_headers, "movie").status_code == 409
    assert (media / "Movies" / "a.mkv").read_bytes() == b"old"
    assert "/torrents/delete" not in qbit.paths()
