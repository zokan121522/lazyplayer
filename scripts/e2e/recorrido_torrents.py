#!/usr/bin/env python3
"""Recorrido de usuario: torrent → biblioteca → reproducir, y «Mis webs».

App aislada: base de datos en memoria, carpetas temporales y un qBittorrent
de mentira. No toca datos reales ni usa la red.

    backend/.venv-test/bin/python scripts/e2e/recorrido_torrents.py
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

from app import main  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.core.database import Base, get_db  # noqa: E402
from app.services import torrents  # noqa: E402

HASH = "c" * 40
failures = 0


def check(label: str, ok: bool) -> None:
    global failures
    failures += not ok
    print(f"{'OK   ' if ok else 'FALLA'} {label}")


def run(media: Path) -> None:
    items: list[dict] = []

    def qbit(method: str, path: str, **kwargs) -> httpx.Response:
        request = httpx.Request(method, f"http://qbit{path}")
        if path == "/torrents/info":
            return httpx.Response(200, json=items, request=request)
        if path == "/torrents/add":
            items.append({"hash": HASH, "name": "Corto", "size": 3, "amount_left": 3,
                          "progress": 0.0, "dlspeed": 100, "upspeed": 0, "eta": 60,
                          "state": "downloading", "content_path": ""})
        if path == "/torrents/stop":
            items[0]["state"] = "stoppedDL"
        if path == "/torrents/start":
            items[0]["state"] = "downloading"
        if path == "/torrents/delete":
            items.clear()
        return httpx.Response(200, text="Ok.", request=request)

    torrents._request = qbit
    get_settings().media_path = str(media)
    for name in ("_Torrents", "Movies", "Series"):
        (media / name).mkdir()
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, autoflush=False)

    def db():
        with sessions() as session:
            yield session

    main.app.dependency_overrides[get_db] = db
    for name in ("start_worker", "stop_worker", "start_youtube_worker",
                 "stop_youtube_worker", "start_warmup_worker", "stop_warmup_worker",
                 "start_conversion_worker", "stop_conversion_worker"):
        setattr(main, name, lambda: None)

    with TestClient(main.app) as client:
        token = client.post("/api/auth/register",
                            json={"username": "recorrido", "password": "recorrido123"}).json()["token"]
        client.headers["Authorization"] = f"Bearer {token}"

        check("sin descargas al empezar", client.get("/api/torrents").json() == [])
        magnet = f"magnet:?xt=urn:btih:{HASH}"
        check("añadir un magnet", client.post("/api/torrents", json={"magnet": magnet}).status_code == 204)
        client.post(f"/api/torrents/{HASH}/pause")
        check("se puede pausar", client.get("/api/torrents").json()[0]["state"] == "paused")
        client.post(f"/api/torrents/{HASH}/resume")
        check("se puede seguir", client.get("/api/torrents").json()[0]["state"] == "downloading")

        video = media / "_Torrents" / "Corto (2020).mp4"
        video.write_bytes(b"vid")
        items[0].update(progress=1, amount_left=0, state="uploading", content_path=str(video))
        check("aparece terminado", client.get("/api/torrents").json()[0]["state"] == "done")
        moved = client.post(f"/api/torrents/{HASH}/library", json={"kind": "movie"})
        check("pasa a la biblioteca", moved.status_code == 200)
        check("sale de la lista de torrents", client.get("/api/torrents").json() == [])
        movies = client.get("/api/movies").json()
        check("está en el catálogo", [m["title"] for m in movies] == ["Corto"])
        stream = client.get(f"/api/movies/{movies[0]['id']}/stream?token={token}")
        check("se puede reproducir", stream.status_code == 200 and stream.content == b"vid")

        link = client.post("/api/weblinks", json={"name": "Archivo", "url": "https://archive.org"})
        check("añadir una web", link.status_code == 201)
        check("la web queda guardada", len(client.get("/api/weblinks").json()) == 1)
        client.delete(f"/api/weblinks/{link.json()['id']}")
        check("borrarla", client.get("/api/weblinks").json() == [])


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        run(Path(folder))
    print("\nRecorrido completo." if not failures else f"\n{failures} comprobaciones fallan.")
    sys.exit(1 if failures else 0)
