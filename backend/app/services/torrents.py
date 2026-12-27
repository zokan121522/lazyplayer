"""Torrent downloads through qBittorrent, and their move into the library.

qBittorrent is only reachable from the Docker network and only writes to
``<media>/_Torrents``. Nothing reaches the library until the user says whether
it is a movie or a series.
"""

from __future__ import annotations

import base64
import binascii
import shutil
from pathlib import Path

import httpx

from app.core.config import get_settings
from app.services import scanner

TORRENTS_DIR = "_Torrents"
#: Never fill the drive to the last byte.
_FREE_MARGIN = 5 * 10**9
_UNKNOWN_ETA = 8640000


class TorrentError(RuntimeError):
    """A problem to show the user, with its HTTP status."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


def torrents_dir() -> Path:
    return Path(get_settings().media_path) / TORRENTS_DIR


def _request(method: str, path: str, **kwargs) -> httpx.Response:
    base = get_settings().qbittorrent_url
    return httpx.request(method, f"{base}/api/v2{path}", timeout=15, **kwargs)


def _call(method: str, path: str, **kwargs) -> httpx.Response:
    try:
        response = _request(method, path, **kwargs)
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise TorrentError(503, "No llego al gestor de torrents") from exc
    return response


def _info(torrent_hash: str | None = None) -> list[dict]:
    params = {"hashes": torrent_hash} if torrent_hash else None
    return _call("GET", "/torrents/info", params=params).json()


def _state(item: dict) -> str:
    raw = item["state"]
    if raw in ("error", "missingFiles"):
        return "error"
    if item["progress"] >= 1:
        return "done"
    if raw.startswith(("paused", "stopped")):
        return "paused"
    if raw == "downloading" or raw == "forcedDL":
        return "downloading"
    return "waiting"


def _free_bytes() -> int | None:
    try:
        return shutil.disk_usage(torrents_dir()).free - _FREE_MARGIN
    except OSError:
        return None


def list_torrents() -> list[dict]:
    """Current downloads; anything that no longer fits on disk is stopped."""
    items = _info()
    free = _free_bytes()
    rows = []
    for item in items:
        state = _state(item)
        if state != "done" and free is not None and item["amount_left"] > free:
            if state != "paused":
                _call("POST", "/torrents/stop", data={"hashes": item["hash"]})
            state = "no_space"
        eta = item["eta"]
        rows.append(
            {
                "hash": item["hash"],
                "name": item["name"],
                "size_bytes": item["size"],
                "percent": round(item["progress"] * 100, 1),
                "download_speed": item["dlspeed"],
                "upload_speed": item["upspeed"],
                "eta_sec": eta if state == "downloading" and eta < _UNKNOWN_ETA else None,
                "state": state,
            }
        )
    return rows


def add(magnet: str | None, torrent_base64: str | None) -> None:
    """Queue a magnet link or a .torrent file. Web addresses are not accepted."""
    options = {"savepath": str(torrents_dir())}
    if magnet:
        link = magnet.strip()
        # qBittorrent reads one address per line: a space or a newline would
        # smuggle a second (web) address into the request.
        if len(link.split()) != 1 or not link.startswith("magnet:?") or "xt=urn:bt" not in link:
            raise TorrentError(422, "Ese enlace magnet no es válido")
        response = _call("POST", "/torrents/add", data={**options, "urls": link})
    elif torrent_base64:
        try:
            content = base64.b64decode(torrent_base64, validate=True)
        except (binascii.Error, ValueError):
            content = b""
        if not content.startswith(b"d") or b"4:info" not in content:
            raise TorrentError(422, "Ese archivo no es un .torrent")
        files = {"torrents": ("upload.torrent", content, "application/x-bittorrent")}
        response = _call("POST", "/torrents/add", data=options, files=files)
    else:
        raise TorrentError(422, "Pega un enlace magnet o sube un .torrent")
    if response.text.strip() == "Fails.":
        raise TorrentError(422, "El gestor no ha aceptado ese torrent")


def pause(torrent_hash: str) -> None:
    _call("POST", "/torrents/stop", data={"hashes": torrent_hash})


def resume(torrent_hash: str) -> None:
    _call("POST", "/torrents/start", data={"hashes": torrent_hash})


def remove(torrent_hash: str, delete_files: bool) -> None:
    data = {"hashes": torrent_hash, "deleteFiles": "true" if delete_files else "false"}
    _call("POST", "/torrents/delete", data=data)


def move_to_library(torrent_hash: str, root: Path, kind: str) -> Path:
    """Stop sharing a finished torrent and move its files into ``root``."""
    found = _info(torrent_hash)
    if not found:
        raise TorrentError(404, "Ese torrent ya no existe")
    item = found[0]
    if item["progress"] < 1:
        raise TorrentError(409, "Todavía no ha terminado de descargarse")

    base = torrents_dir().resolve()
    source = Path(item["content_path"]).resolve()
    if base not in source.parents:
        raise TorrentError(400, "Los archivos no están en la carpeta de torrents")
    if source.is_dir():
        has_video = bool(scanner.video_files(source))
    else:
        has_video = source.is_file() and source.suffix.lower() in scanner.VIDEO_EXTENSIONS
    if not has_video:
        raise TorrentError(422, "No hay ningún vídeo en esta descarga")
    if not root.is_dir():
        raise TorrentError(503, "No encuentro la carpeta de destino: ¿está el disco conectado?")

    target = root / source.name
    # The series scanner expects one folder per release.
    if kind == "series" and source.is_file():
        target = root / source.stem / source.name
    if target.exists():
        raise TorrentError(409, f"Ya hay algo llamado «{source.name}» en la biblioteca")

    remove(torrent_hash, delete_files=False)
    try:
        target.parent.mkdir(exist_ok=True)
        shutil.move(str(source), str(target))
    except OSError as exc:
        raise TorrentError(500, "No se pudo mover: los archivos siguen en _Torrents") from exc
    return target
