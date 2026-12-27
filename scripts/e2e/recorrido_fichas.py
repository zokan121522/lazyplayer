"""User journey for the local fichas, on an empty throwaway app.

TMDB and the image server are fake; database (SQLite in memory) and media folder
(temporary) are disposable. Run from the repo root:
    backend/.venv-test/bin/python scripts/e2e/recorrido_fichas.py
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

import httpx  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app import main  # noqa: E402
from app.core import hls  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.core.database import Base, get_db  # noqa: E402
from app.core.tmdb import TMDbClient  # noqa: E402
from app.services import downloader, metadata  # noqa: E402


async def fake_tmdb(self, path, params=None):
    if path.endswith("/videos"):
        return [{"site": "YouTube", "type": "Trailer", "key": "abc"}]
    if "desconocida" in params["query"].lower():
        return []
    name = "Silo" if path == "/search/tv" else "Matrix"
    return [{"id": 1, "title": name, "overview": f"Sinopsis de {name}.",
             "release_date": "1999-01-01", "poster_path": "/p.jpg",
             "backdrop_path": "/b.jpg"}]


class FakeImages:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def get(self, url):
        return httpx.Response(200, content=b"imagen", request=httpx.Request("GET", url))


def check(label: str, condition: bool) -> None:
    print(("OK   " if condition else "FALLA"), label)
    if not condition:
        sys.exit(1)


def run(media: Path) -> None:
    get_settings().media_path = str(media)
    for name in ("Movies/Matrix (1999).mp4", "Movies/Matrix copia.mp4",
                 "Movies/Desconocida.mp4", "Series/Silo/Silo S01E01.mp4"):
        (media / name).parent.mkdir(parents=True, exist_ok=True)
        (media / name).write_bytes(b"video")
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, autoflush=False)
    db = sessions()
    main.app.dependency_overrides[get_db] = lambda: db
    for worker in ("start_worker", "stop_worker", "start_youtube_worker",
                   "stop_youtube_worker", "start_conversion_worker",
                   "stop_conversion_worker"):
        setattr(main, worker, lambda: None)
    hls.enqueue_warmup = lambda path: False
    TMDbClient._get = fake_tmdb
    metadata._tmdb_client = lambda db: TMDbClient("clave-falsa")
    httpx.AsyncClient = lambda **kwargs: FakeImages()

    def fake_download(url: str, dest: Path) -> bool:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(b"trailer")
        return True

    downloader._download = fake_download

    with TestClient(main.app) as client:
        token = client.post("/api/auth/register", json={
            "username": "prueba", "password": "prueba-larga-123"}).json()["token"]
        auth = {"Authorization": f"Bearer {token}"}
        first = client.post("/api/library/scan", headers=auth)
        check("el escaneo termina con una película repetida", first.status_code == 200)
        while not downloader._queue.empty():
            job = downloader._queue.get()
            downloader._process_job(job, db=db)

        movies = client.get("/api/movies", headers=auth).json()
        movies = movies["items"] if isinstance(movies, dict) else movies
        matrix = [m for m in movies if m["title"] == "Matrix"]
        check("las dos copias tienen carátula local",
              len(matrix) == 2 and all(m["poster_url"].startswith("/api/artwork/") for m in matrix))
        check("la carátula se sirve", client.get(matrix[0]["poster_url"]).content == b"imagen")
        check("la ficha trae descripción", matrix[0]["overview"] == "Sinopsis de Matrix.")
        check("el tráiler queda listo", matrix[0]["trailer_status"] == "ready")
        trailer = client.get(f"/api/movies/{matrix[0]['id']}/trailer", headers=auth)
        check("el tráiler se reproduce desde el disco", trailer.content == b"trailer")

        ficha = media / "_Fichas/Peliculas/Matrix (1999) [1]"
        check("la carpeta tiene los cuatro archivos",
              sorted(p.name for p in ficha.iterdir())
              == ["caratula.jpg", "descripcion.txt", "fondo.jpg", "trailer.mp4"])
        check("la serie tiene su carpeta aparte",
              (media / "_Fichas/Series/Silo (1999) [1]/trailer.mp4").is_file())
        report = (media / "_Fichas/informe.txt").read_text()
        check("el informe nombra la no reconocida",
              "Sin reconocer (1)\n- Desconocida.mp4" in report)

        second = client.post("/api/library/scan", headers=auth).json()
        check("reescanear no crea películas nuevas",
              second["created"] == 0 and second["scanned"] == 3)
        check("reescanear no vuelve a descargar", downloader._queue.empty())


with tempfile.TemporaryDirectory() as folder:
    run(Path(folder))
print("\nRecorrido completo.")
