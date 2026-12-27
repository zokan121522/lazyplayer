"""Batch MP4 conversion of films and episodes, driven by scripts/conversor.

``python -m app.tools.conversor list`` prints what can be converted.
``python -m app.tools.conversor run`` converts what job.json asks for and keeps
state.json up to date. An original is only removed after its MP4 passes
``review``.
"""

from __future__ import annotations

import fcntl
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import hls
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.streaming import _bin
from app.models.movie import Movie
from app.models.series import Episode, Series
from app.services import converter, fichas

ORIGINALS_DIR = "_Originales"
WORK_DIR = ".conversor"
# Seconds of video per second of work, and bytes reviewed per second (this Mac).
_SPEED_COPY, _SPEED_ENCODE, _REVIEW_SPEED = 21.0, 15.0, 70e6


def _media() -> Path:
    return Path(get_settings().media_path)


def _art(kind: str, tmdb_id: int | None) -> str | None:
    if tmdb_id is None:
        return None
    poster = fichas.folder(kind, tmdb_id) / "caratula.jpg"
    return str(poster.relative_to(_media())) if poster.is_file() else None


def _item(key: str, row: Movie | Episode, path: Path, **extra) -> dict:
    size = path.stat().st_size
    ext = path.suffix.lower()
    seconds = row.duration_sec if (row.duration_sec or 0) > 300 else size / 8e5
    speed = _SPEED_COPY if ext == ".mkv" else _SPEED_ENCODE
    return {
        "key": key,
        "bytes": size,
        "ext": ext.lstrip(".").upper(),
        "estimate_sec": int(seconds / speed + size / _REVIEW_SPEED) + 1,
        **extra,
    }


def list_items(db: Session) -> list[dict]:
    """Films (biggest first) and then episodes that are not MP4 yet."""
    items = []
    for movie in db.scalars(select(Movie)):
        path = Path(movie.file_path)
        if path.is_file() and converter.needs_conversion(path):
            items.append(_item(f"m{movie.id}", movie, path, kind="movie",
                               title=movie.title, art=_art("movie", movie.tmdb_id)))
    items.sort(key=lambda item: -item["bytes"])
    shows = {series.id: series for series in db.scalars(select(Series))}
    episodes = db.scalars(
        select(Episode).order_by(Episode.series_id, Episode.season_number, Episode.episode_number)
    )
    for episode in episodes:
        path = Path(episode.file_path)
        show = shows.get(episode.series_id)
        if show and path.is_file() and converter.needs_conversion(path):
            items.append(_item(
                f"e{episode.id}", episode, path, kind="episode",
                title=f"{show.title} · T{episode.season_number} E{episode.episode_number}",
                series=show.title, series_id=show.id, season=episode.season_number,
                episode=episode.episode_number, art=_art("series", show.tmdb_id),
            ))
    return items


def _streams(path: Path) -> tuple[int, int]:
    """(video streams, audio streams)."""
    out = subprocess.run(
        [_bin("ffprobe"), "-v", "error", "-show_entries", "stream=codec_type",
         "-of", "json", str(path)],
        capture_output=True, text=True, timeout=300, check=True,
    ).stdout
    kinds = [stream.get("codec_type") for stream in json.loads(out)["streams"]]
    return kinds.count("video"), kinds.count("audio")


def _decodes(args: list[str]) -> str | None:
    run = subprocess.run(
        [_bin("ffmpeg"), "-v", "error", "-nostdin", *args, "-f", "null", "-"],
        capture_output=True, text=True, check=False,
    )
    # "[null @ …]" is the throwaway output grumbling about timestamps, not the file.
    errors = [line for line in run.stderr.splitlines() if line.strip() and not line.startswith("[null @")]
    if run.returncode or errors:
        return (errors or ["ffmpeg falló"])[0][:120]
    return None


def review(source: Path, copy: Path) -> str | None:
    """Why ``copy`` cannot replace ``source``; None when it can."""
    expected, got = converter._probe_duration(source), converter._probe_duration(copy)
    if not expected or not got or abs(expected - got) > max(3, expected * 0.005):
        return f"no dura lo mismo ({got or 0:.0f} s frente a {expected or 0:.0f} s)"
    video, audio = _streams(copy)
    if not video:
        return "no tiene vídeo"
    if audio < _streams(source)[1]:
        return "le faltan pistas de audio"
    maps = ["-map", "0:v:0", "-map", "0:a?"]
    # Read every packet, then really decode a stretch in the middle and the end.
    problem = _decodes(["-i", str(copy), *maps, "-c", "copy"])
    for start in (got / 2, max(got - 30, 0)):
        problem = problem or _decodes(["-ss", str(start), "-i", str(copy), "-t", "20", *maps])
    return f"tiene errores: {problem}" if problem else None


def _enough_space(source: Path) -> bool:
    return shutil.disk_usage(source.parent).free > source.stat().st_size * 1.2 + 5e9


def _row(db: Session, key: str) -> Movie | Episode | None:
    model = {"m": Movie, "e": Episode}[key[0]]
    return db.get(model, int(key[1:]))


def convert(db: Session, key: str, delete_original: bool, on_review=lambda: None) -> None:
    """Convert one item; raise and leave everything as it was if anything is off."""
    row = _row(db, key)
    if row is None:
        raise RuntimeError("Ya no está en el catálogo")
    source = Path(row.file_path)
    if not source.is_file():
        raise RuntimeError("Falta el archivo de vídeo")
    if not converter.needs_conversion(source):
        raise RuntimeError("Ya es un MP4")
    target = source.with_suffix(".mp4")
    part = target.with_name(f"{target.name}.part")
    if target.exists():
        raise RuntimeError("Ya hay un MP4 con ese nombre")
    if part.exists() and time.time() - part.stat().st_mtime < 120:
        raise RuntimeError("Otro proceso la está convirtiendo")
    # The playback cache weighs almost as much as the MP4 and is useless after.
    shutil.rmtree(hls.cache_dir_for(source), ignore_errors=True)
    if not _enough_space(source):
        raise RuntimeError("No hay sitio suficiente en el disco")
    try:
        converter._transcode_to_mp4(source, part, int(key[1:]), converter._probe_duration(source))
        on_review()
        problem = review(source, part)
        if problem:
            raise RuntimeError(f"No pasó la revisión: {problem}")
        os.replace(part, target)
        row.file_path, row.file_name = str(target), target.name
        db.commit()
        if delete_original:
            source.unlink()
        else:
            keep = _media() / ORIGINALS_DIR / source.relative_to(_media())
            keep.parent.mkdir(parents=True, exist_ok=True)
            os.replace(source, keep)
    finally:
        part.unlink(missing_ok=True)


def _write(path: Path, data: dict) -> None:
    tmp = path.with_name(f"{path.name}.tmp")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    os.replace(tmp, path)


def run() -> None:
    """Convert everything job.json asks for, publishing state.json every second."""
    work = _media() / WORK_DIR
    lock = open("/tmp/conversor.lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        sys.exit("Ya hay una conversión en marcha.")
    job = json.loads((work / "job.json").read_text(encoding="utf-8"))
    db = SessionLocal()
    wanted = set(job["items"])
    items = [dict(item, status="espera", percent=0.0, error=None)
             for item in list_items(db) if item["key"] in wanted]
    state = {"items": items, "started": time.time(), "finished": None, "freed": 0,
             "delete_originals": bool(job["delete_originals"])}
    current: dict = {"item": None}
    done = threading.Event()
    guard = threading.Lock()

    def publish() -> None:
        with guard:
            item = current["item"]
            if item and item["status"] == "convirtiendo":
                item["percent"] = converter.conversion_progress(int(item["key"][1:])) or 0.0
            state["alive"] = time.time()
            _write(work / "state.json", state)

    def ticker() -> None:
        while not done.wait(1):
            publish()

    threading.Thread(target=ticker, daemon=True).start()
    for item in items:
        if (work / "stop").exists():
            item["status"] = "parada"
            continue
        current["item"] = item
        item["status"], item["began"] = "convirtiendo", time.time()
        converter._set_progress(int(item["key"][1:]), 0.0)
        publish()
        try:
            convert(db, item["key"], state["delete_originals"],
                    on_review=lambda item=item: item.update(status="revisando", percent=100.0))
            item["status"], item["percent"] = "hecha", 100.0
            if state["delete_originals"]:
                state["freed"] += item["bytes"]
        except Exception as exc:  # noqa: BLE001 — one failure must not stop the rest
            db.rollback()
            item["status"], item["error"] = "fallida", str(exc)[:200]
        current["item"] = None
    done.set()
    state["finished"] = time.time()
    publish()


if __name__ == "__main__":
    if sys.argv[1:] == ["list"]:
        with SessionLocal() as session:
            print(json.dumps(list_items(session)))
    elif sys.argv[1:] == ["run"]:
        run()
    else:
        sys.exit("uso: python -m app.tools.conversor list|run")
