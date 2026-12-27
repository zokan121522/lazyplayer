"""Local 'fichas': one folder per title, next to the media, with everything about it.

``<media>/_Fichas/{Peliculas|Series}/Title (Year) [tmdb_id]/`` holds the
poster, backdrop, description and trailer. The scanner ignores ``_Fichas``.
"""

from __future__ import annotations

import re
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.movie import Movie
from app.models.series import Series

FICHAS_DIR = "_Fichas"

_KIND_DIRS = {"movie": "Peliculas", "series": "Series"}
_UNSAFE_RE = re.compile(r'[/\\:*?"<>|\x00-\x1f]+')


def folder(
    media_kind: str, tmdb_id: int, title: str | None = None, year: int | None = None
) -> Path:
    """Folder for a title; an existing one with the same TMDB id is reused."""
    base = Path(get_settings().media_path) / FICHAS_DIR / _KIND_DIRS[media_kind]
    suffix = f"[{tmdb_id}]"
    if base.is_dir():
        for path in sorted(base.iterdir()):
            if path.name.endswith(suffix) and path.is_dir():
                return path
    name = " ".join(_UNSAFE_RE.sub(" ", title or "").split())[:120].rstrip(". ")
    if year and name:
        name = f"{name} ({year})"
    return base / f"{name} {suffix}".strip()


def _media_available() -> bool:
    """False when the media drive is not mounted: never recreate it by hand."""
    return Path(get_settings().media_path).is_dir()


def write_description(target: Path, overview: str | None) -> None:
    """Create the title folder and store its description as plain text."""
    if not _media_available():
        return
    target.mkdir(parents=True, exist_ok=True)
    if overview:
        (target / "descripcion.txt").write_text(f"{overview}\n", encoding="utf-8")


def write_report(db: Session) -> None:
    """Write ``_Fichas/informe.txt``: what is missing and what was matched."""
    if not _media_available():
        return
    items = [*db.scalars(select(Movie)), *db.scalars(select(Series))]

    def name(item: Movie | Series) -> str:
        return getattr(item, "file_name", None) or getattr(item, "folder_name")

    matched = [i for i in items if i.tmdb_id is not None]
    pending = [i for i in matched if i.trailer_url and i.trailer_status != "ready"]
    sections = {
        "Sin reconocer": [name(i) for i in items if i.tmdb_id is None],
        "Sin tráiler": [name(i) for i in matched if not i.trailer_url],
        "Tráiler fallido": [name(i) for i in pending if i.trailer_status == "failed"],
        "Tráiler pendiente": [name(i) for i in pending if i.trailer_status != "failed"],
        "Asignados, revisa que sean correctos": [
            f"{name(i)} → {i.title}" for i in matched
        ],
    }
    text = "\n\n".join(
        "\n".join([f"{heading} ({len(rows)})", *(f"- {row}" for row in sorted(rows))])
        for heading, rows in sections.items()
    )
    base = Path(get_settings().media_path) / FICHAS_DIR
    base.mkdir(exist_ok=True)
    (base / "informe.txt").write_text(f"{text}\n", encoding="utf-8")
