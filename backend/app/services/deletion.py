"""Delete a movie for good: video, kept original, ficha, playback cache, record.

There is no undo, so everything is checked before the first file is touched and
only paths inside the library are ever removed.
"""

from __future__ import annotations

import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core import hls
from app.core.config import get_settings
from app.models.favorite import UserFavorite
from app.models.movie import Movie
from app.models.series import Episode, Series
from app.models.user_progress import UserProgress
from app.repositories import settings as repo_settings
from app.services import converter, fichas, scanner

ORIGINALS_DIR = "_Originales"
# Disc images are films too, although the scanner does not list them.
_OTHER_FILMS = {".iso", ".img"}
# The player saves the position every 5 s.
_PLAYING_WINDOW = timedelta(seconds=15)


class DeletionError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


def _root(folder_name: str, label: str) -> Path:
    root = Path(get_settings().media_path) / folder_name
    if not root.is_dir():
        raise DeletionError(503, f"No encuentro la carpeta de {label}: ¿está el disco conectado?")
    return root


def _video_in(root: Path, file_path: str, label: str) -> tuple[Path, list[Path]]:
    """(video, originals kept by the MP4 conversion), only inside ``root``."""
    media = Path(get_settings().media_path)
    video = Path(file_path)
    if not video.resolve().is_relative_to(root.resolve()) or video.resolve() == root.resolve():
        raise DeletionError(400, f"El archivo no está en la carpeta de {label}")
    kept = media / ORIGINALS_DIR / video.parent.relative_to(media)
    originals = [
        path
        for path in (kept.iterdir() if kept.is_dir() else [])
        if path.is_file()
        and path.stem == video.stem
        and path.suffix.lower() in scanner.VIDEO_EXTENSIONS
    ]
    return video, originals


def _paths(db: Session, movie: Movie) -> tuple[Path, Path, list[Path]]:
    """(movies folder, video, originals) of a movie."""
    root = _root(repo_settings.get(db).movies_dir, "películas")
    return (root, *_video_in(root, movie.file_path, "películas"))


def _size(path: Path) -> int:
    return path.stat().st_size if path.is_file() else 0


def sizes(db: Session, movie: Movie) -> dict:
    _root, video, originals = _paths(db, movie)
    return {"video_bytes": _size(video), "original_bytes": sum(map(_size, originals))}


def _check_idle(db: Session, movie: Movie) -> None:
    if converter.conversion_status(movie.id) in ("queued", "running"):
        raise DeletionError(409, "Se está convirtiendo: espera a que termine")
    last = db.scalars(
        select(UserProgress.updated_at)
        .where(UserProgress.movie_id == movie.id)
        .order_by(UserProgress.updated_at.desc())
    ).first()
    if last is not None:
        if last.tzinfo is None:  # SQLite returns naive UTC
            last = last.replace(tzinfo=timezone.utc)
        if datetime.now(timezone.utc) - last < _PLAYING_WINDOW:
            raise DeletionError(409, "Se está reproduciendo: ciérrala y vuelve a probar")


def _only_film_in(folder: Path, video: Path, db: Session, movie: Movie) -> bool:
    for path in folder.rglob("*"):
        if path == video or not path.is_file():
            continue
        if path.suffix.lower() in scanner.VIDEO_EXTENSIONS | _OTHER_FILMS:
            return False
    others = db.scalars(select(Movie.file_path).where(Movie.id != movie.id))
    return not any(Path(other).is_relative_to(folder) for other in others)


def delete_movie(db: Session, movie: Movie) -> None:
    root, video, originals = _paths(db, movie)
    _check_idle(db, movie)
    # Needs the file (it picks the audio track), so ask before deleting it.
    caches = [hls.cache_dir_for(path) for path in [video, *originals] if path.is_file()]
    folder = video.parent
    whole_folder = (
        folder.resolve() != root.resolve()
        and folder.is_dir()
        and _only_film_in(folder, video, db, movie)
    )
    try:
        for path in [video, *originals]:
            path.unlink(missing_ok=True)
    except OSError as exc:
        raise DeletionError(500, "No se ha podido borrar el archivo; no quito nada del catálogo") from exc

    if whole_folder:
        shutil.rmtree(folder, ignore_errors=True)
    for cache in caches:
        shutil.rmtree(cache, ignore_errors=True)

    tmdb_id = movie.tmdb_id
    db.execute(delete(UserProgress).where(UserProgress.movie_id == movie.id))
    db.execute(delete(UserFavorite).where(UserFavorite.movie_id == movie.id))
    db.delete(movie)
    db.commit()

    if tmdb_id is not None and not db.scalars(select(Movie).where(Movie.tmdb_id == tmdb_id)).first():
        shutil.rmtree(fichas.folder("movie", tmdb_id), ignore_errors=True)
    fichas.write_report(db)


# ─── Episodes and whole series ───


def _episode_files(db: Session, episodes: list[Episode]) -> tuple[Path, list[tuple[Path, list[Path]]]]:
    root = _root(repo_settings.get(db).series_dir, "series")
    return root, [_video_in(root, episode.file_path, "series") for episode in episodes]


def _episodes_of(db: Session, series: Series) -> list[Episode]:
    return list(db.scalars(select(Episode).where(Episode.series_id == series.id)))


def episode_sizes(db: Session, episodes: list[Episode]) -> dict:
    _root_dir, files = _episode_files(db, episodes)
    return {
        "video_bytes": sum(_size(video) for video, _ in files),
        "original_bytes": sum(_size(path) for _, originals in files for path in originals),
    }


def series_sizes(db: Session, series: Series) -> dict:
    episodes = _episodes_of(db, series)
    return {**episode_sizes(db, episodes), "episodes": len(episodes)}


def _prune(folder: Path, root: Path) -> None:
    """Remove ``folder`` and its parents, up to ``root``, while no film is left inside."""
    while folder.resolve() != root.resolve() and folder.resolve().is_relative_to(root.resolve()):
        if folder.is_dir():
            if any(
                path.suffix.lower() in scanner.VIDEO_EXTENSIONS | _OTHER_FILMS
                for path in folder.rglob("*")
                if path.is_file()
            ):
                return
            shutil.rmtree(folder, ignore_errors=True)
        folder = folder.parent


def delete_episodes(db: Session, series: Series, episodes: list[Episode]) -> None:
    """Delete some episodes of ``series``; the series goes with its last one."""
    root, files = _episode_files(db, episodes)
    ids = [episode.id for episode in episodes]
    # Check all of them before touching the first file.
    last = db.scalars(
        select(UserProgress.updated_at)
        .where(UserProgress.episode_id.in_(ids))
        .order_by(UserProgress.updated_at.desc())
    ).first()
    if last is not None:
        if last.tzinfo is None:
            last = last.replace(tzinfo=timezone.utc)
        if datetime.now(timezone.utc) - last < _PLAYING_WINDOW:
            raise DeletionError(409, "Se está reproduciendo: ciérrala y vuelve a probar")

    for episode, (video, originals) in zip(episodes, files):
        # Needs the file (it picks the audio track), so ask before deleting it.
        caches = [hls.cache_dir_for(path) for path in [video, *originals] if path.is_file()]
        try:
            for path in [video, *originals]:
                path.unlink(missing_ok=True)
        except OSError as exc:
            db.commit()  # keep the catalog in step with what is already gone
            raise DeletionError(500, "No se ha podido borrar el archivo") from exc
        for cache in caches:
            shutil.rmtree(cache, ignore_errors=True)
        db.execute(delete(UserProgress).where(UserProgress.episode_id == episode.id))
        db.delete(episode)
        _prune(video.parent, root)
    db.commit()

    if _episodes_of(db, series):
        return
    tmdb_id = series.tmdb_id
    db.execute(delete(UserFavorite).where(UserFavorite.series_id == series.id))
    db.delete(series)
    db.commit()
    if tmdb_id is not None and not db.scalars(select(Series).where(Series.tmdb_id == tmdb_id)).first():
        shutil.rmtree(fichas.folder("series", tmdb_id), ignore_errors=True)
    fichas.write_report(db)


def delete_series(db: Session, series: Series) -> None:
    delete_episodes(db, series, _episodes_of(db, series))
