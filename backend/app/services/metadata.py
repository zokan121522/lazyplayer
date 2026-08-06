"""Metadata enrichment: match video files to TMDB and persist movies."""

from __future__ import annotations

import re
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.tmdb import TMDbClient, get_tmdb_client
from app.models.movie import Movie
from app.repositories import movies as repo

_TITLE_YEAR_RE = re.compile(
    r"^(?P<title>.+?)[.\s(]*(?P<year>(?:19|20)\d{2})?[.\s)]*$"
)


def parse_filename(stem: str) -> tuple[str, int | None]:
    """Extract (title, year) from a video file stem.

    Handles common release-name patterns::

        'The.Matrix.1999'      -> ('The Matrix', 1999)
        'Dune.Part.Two.2024'   -> ('Dune Part Two', 2024)
        'Interstellar'         -> ('Interstellar', None)
    """
    cleaned = re.sub(r"[._]", " ", stem).strip()
    match = _TITLE_YEAR_RE.match(cleaned)
    if not match:
        return cleaned, None
    title = re.sub(r"\s+", " ", match.group("title")).strip(" -")
    year = match.group("year")
    return title, int(year) if year else None


async def enrich_file(
    db: Session,
    path: Path,
    tmdb: TMDbClient | None = None,
) -> tuple[Movie, bool]:
    """Match a video file to TMDB and upsert its Movie; returns (movie, created).

    When TMDB has no match, the movie is stored with the parsed title only.
    """
    title, year = parse_filename(path.stem)
    client = tmdb or get_tmdb_client()
    found = await client.search_movie(title, year=year)
    if not found:
        return repo.upsert_by_file_path(
            db, file_path=str(path), file_name=path.name, title=title, year=year
        )
    return repo.upsert_by_file_path(
        db,
        file_path=str(path),
        file_name=path.name,
        tmdb_id=found["tmdb_id"],
        title=found["title"] or title,
        original_title=found["original_title"],
        year=found["year"] or year,
        overview=found["overview"],
        poster_url=found["poster_url"],
        backdrop_url=found["backdrop_url"],
        genres=found["genres"],
        rating=found["rating"],
    )


async def scan_and_enrich(db: Session, paths: list[Path]) -> tuple[int, int]:
    """Enrich a batch of files; returns (created, updated)."""
    created = updated = 0
    for path in paths:
        _, is_new = await enrich_file(db, path)
        if is_new:
            created += 1
        else:
            updated += 1
    return created, updated
