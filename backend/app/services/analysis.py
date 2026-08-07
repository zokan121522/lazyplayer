"""Media naming analysis: detect typos, duplicates and malformed names.

Scans the configured movies and series folders and compares what is on disk
against the database to surface problems the user can fix from Settings:

* Series
    - ``typo``      : derived title matches no known series, but is fuzzy-close
                      to one (e.g. ``Invansion`` -> ``Invasion``). Accent-only
                      differences (``Invasion`` vs ``Invasión``) are ignored.
    - ``duplicate`` : the same (season, episode) exists in two different paths.
    - ``no_marker`` : a folder that does not parse as an episode (lost Cap/S/E
                      marker) and falls through to the plain-title layout.
* Movies
    - ``title_mismatch`` : the name on disk differs from the stored title only
                           by accents/case (e.g. ``Agarralo`` -> ``Agárralo``).
                           Alternative TMDB titles (``Inception`` vs ``Origen``)
                           are intentional and never flagged.
    - ``site_token``     : a release-site token (DivxTotal, Okmadrid) is glued
                           to the file name.
    - ``junk``           : stray ``.url`` / non-video files inside the folder.

Every issue carries a ``path`` (what to rename) and, when applicable, a
``suggested_name`` the user can apply from the UI.
"""

from __future__ import annotations

import difflib
import unicodedata
from pathlib import Path

from sqlalchemy.orm import Session

from app.repositories import movies as repo_movies
from app.repositories import series as repo_series
from app.services.scanner import (
    _SITE_TOKEN_RE,
    VIDEO_EXTENSIONS,
    derive_series_title,
    parse_episode_filename,
    parse_filename,
    video_files,
)

# Non-video junk left behind by Spanish release sites.
_JUNK_EXTENSIONS: frozenset[str] = frozenset({".url", ".txt", ".nfo"})

# Fuzzy-match threshold: high enough to avoid merging "Silo" and "Silo Run".
_FUZZY_RATIO = 0.85


def _issue(
    kind: str,
    type_: str,
    path: Path,
    detail: str,
    suggested_name: str | None = None,
    matches: list[str] | None = None,
) -> dict:
    return {
        "kind": kind,
        "type": type_,
        "path": str(path),
        "current_name": path.name,
        "suggested_name": suggested_name,
        "detail": detail,
        "matches": matches or [],
    }


def _normalize(s: str) -> str:
    """Lowercase and strip diacritics so ``'Invasión' == 'Invasion'``.

    Accent-only differences (tildes) are not typos the user wants to rename:
    the download folders use unaccented names on purpose while TMDB titles
    carry tildes. Matching and the ``typo`` / ``title_mismatch`` checks
    compare normalized forms.
    """
    return "".join(
        c for c in unicodedata.normalize("NFD", s.lower())
        if not unicodedata.combining(c)
    )


def _strip_residual_extensions(name: str) -> str:
    """Drop a trailing video-extension word glued to a folder title.

    Ghost series created by the scanner store ``folder_name`` like
    ``'Invansion mkv'`` (the extension word ends up inside the title). The
    parser keeps it, which drops the fuzzy ratio below the threshold; strip it
    so the typo is compared against the show title only.
    """
    head, _, tail = name.rpartition(" ")
    if tail.lower() in VIDEO_EXTENSIONS:
        return head
    return name


def _fuzzy_close(a: str, b: str) -> bool:
    """True when ``a`` is fuzzy-close to ``b``.

    A single high similarity threshold (``_FUZZY_RATIO``) is used, comparing
    accent/case-normalized forms. A containment requirement would wrongly
    reject transposition typos like ``Invansion`` vs ``Invasion`` (0.94 ratio,
    no substring relation). Distinct shows like ``Silo`` vs ``Silo Run`` stay
    below the threshold (0.67), so they are never merged.
    """
    return difflib.SequenceMatcher(None, _normalize(a), _normalize(b)).ratio() >= _FUZZY_RATIO


def _series_targets(db: Session) -> list[tuple[str, str]]:
    """Known series as (derived_title, title) pairs for fuzzy matching."""
    return [
        (derive_series_title(s.title or ""), s.title or "")
        for s in repo_series.list_series(db)
    ]


def _suggest_series_rename(current: str, targets: list[tuple[str, str]]) -> str | None:
    """Correct the show title inside ``current`` using the best fuzzy match.

    Preserves the trailing tags/quality markers; only the title portion is
    replaced (``Invansion [HDTV 720p][Cap.203]`` -> ``Invasion ...``).
    Returns ``None`` when the only difference is accents/case — renaming to
    add tildes (``Invasion`` -> ``Invasión``) is noise, not a typo.
    """
    stem = Path(current).stem if Path(current).suffix.lower() in VIDEO_EXTENSIONS else current
    parsed = _strip_residual_extensions(parse_filename(stem)[0])
    best: tuple[str, str] | None = None
    best_ratio = _FUZZY_RATIO
    for derived, title in targets:
        if derived and _fuzzy_close(parsed, derived):
            ratio = difflib.SequenceMatcher(
                None, _normalize(parsed), _normalize(derived)
            ).ratio()
            if ratio >= best_ratio:
                best = (derived, title)
                best_ratio = ratio
    if best is None:
        return None
    corrected = best[1] if best[1] else best[0]
    if _normalize(parsed) == _normalize(corrected):
        return None
    return current.replace(parsed, corrected, 1)


def analyze_series(db: Session, series_root: Path) -> list[dict]:
    """Analyze the series folder and return a list of issues."""
    issues: list[dict] = []
    if not series_root.exists():
        return issues

    targets = _series_targets(db)
    seen_episodes: dict[tuple[str, int, int], list[Path]] = {}

    for entry in sorted(series_root.iterdir()):
        name = entry.name
        season, episode, _ = parse_episode_filename(name)

        # A registered ghost series must not validate its own typo name: the
        # scanner stored folder_name="Invansion mkv", so without this the
        # folder fuzzy-matches itself (ratio 1.0) and the typo is hidden.
        self_series = repo_series.get_series_by_folder(db, name)
        if self_series is not None:
            self_derived = derive_series_title(self_series.title or "")
            self_title = self_series.title or ""
            targets_for = [t for t in targets if t != (self_derived, self_title)]
        else:
            targets_for = targets

        # Loose video file at the root (flat layout without folder).
        if entry.is_file() and entry.suffix.lower() in {".mkv", ".avi", ".mp4", ".mov", ".m4v", ".wmv"}:
            if season is not None and episode is not None:
                key = (derive_series_title(name), season, episode)
                seen_episodes.setdefault(key, []).append(entry)
            suggestion = _suggest_series_rename(name, targets_for)
            if suggestion and suggestion != name:
                issues.append(
                    _issue(
                        "series",
                        "typo",
                        entry,
                        f"El título no coincide con ninguna serie. "
                        f"¿Querías decir '{suggestion}'?",
                        suggestion,
                    )
                )
            continue

        if not entry.is_dir():
            continue

        # Folder that does not parse as an episode -> lost marker.
        if season is None or episode is None:
            suggestion = _suggest_series_rename(name, targets_for)
            if suggestion and suggestion != name:
                issues.append(
                    _issue(
                        "series",
                        "typo",
                        entry,
                        f"El título no coincide con ninguna serie. "
                        f"¿Querías decir '{suggestion}'?",
                        suggestion,
                    )
                )
            continue

        key = (derive_series_title(name), season, episode)
        seen_episodes.setdefault(key, []).append(entry)

        # A folder that parses as an episode but whose title matches no known
        # series is likely a typo (ghost series on the next scan).
        suggestion = _suggest_series_rename(name, targets_for)
        if suggestion and suggestion != name:
            issues.append(
                _issue(
                    "series",
                    "typo",
                    entry,
                    f"El título no coincide con ninguna serie. "
                    f"¿Querías decir '{suggestion}'?",
                    suggestion,
                )
            )

    # Duplicates: same (series, season, episode) on two different paths.
    for key, paths in seen_episodes.items():
        if len(paths) > 1:
            series_title, season_num, episode_num = key
            issues.append(
                _issue(
                    "series",
                    "duplicate",
                    paths[1],
                    f"Duplicado: '{series_title}' T{season_num}E{episode_num} "
                    f"existe también en '{paths[0].parent.name or paths[0].name}'.",
                )
            )
    return issues


def _suggest_movie_rename(path: Path, movie: object) -> str:
    """Canonical file name from the enriched DB title/year + extension.

    ``movie`` is a ``Movie`` row; only ``title`` and ``year`` are used so
    callers can pass any object exposing them.
    """
    title = (movie.title or "").strip()
    base = f"{title} ({movie.year})" if movie.year else title
    return f"{base}{path.suffix.lower()}"


def analyze_movies(db: Session, movies_root: Path) -> list[dict]:
    """Analyze the movies folder and return a list of issues."""
    issues: list[dict] = []
    if not movies_root.exists():
        return issues

    # Join by file path: the only reliable link between a disk file and its
    # enriched DB row (the DB title may differ from the disk name on purpose).
    by_path = {movie.file_path: movie for movie in repo_movies.list_movies(db)}

    for path in video_files(movies_root):
        movie = by_path.get(str(path))
        if movie is None:
            continue

        stem = path.stem if path.suffix.lower() in VIDEO_EXTENSIONS else path.name
        parsed_title, _ = parse_filename(stem)
        suggestion = _suggest_movie_rename(path, movie)

        # Title mismatch: reported ONLY when the difference is accents/case
        # (e.g. 'Agarralo' -> 'Agárralo'). Alternative TMDB titles on disk
        # ('Inception' vs 'Origen', 'The Matrix' vs 'Matrix') are intentional
        # user choices, not typos.
        if (
            parsed_title.strip().lower() != (movie.title or "").strip().lower()
            and _normalize(parsed_title) == _normalize(movie.title or "")
        ):
            issues.append(
                _issue(
                    "movie",
                    "title_mismatch",
                    path,
                    f"El nombre en disco es '{parsed_title}' pero en la "
                    f"biblioteca figura '{movie.title}'.",
                    suggestion,
                )
            )
        # Site tokens not stripped (e.g. DivxTotal, Okmadrid) in the name.
        # Match against the stem: the regex anchors at the end of the string,
        # and the extension (".mkv") would break the match.
        if _SITE_TOKEN_RE.search(path.stem):
            issues.append(
                _issue(
                    "movie",
                    "site_token",
                    path,
                    "El nombre conserva tokens del sitio de descarga "
                    "(DivxTotal, Okmadrid, ...).",
                    suggestion,
                )
            )

    # Junk files (never media) inside the movies folder.
    if movies_root.is_dir():
        for entry in sorted(movies_root.iterdir()):
            if entry.is_file() and entry.suffix.lower() in _JUNK_EXTENSIONS:
                issues.append(
                    _issue(
                        "movie",
                        "junk",
                        entry,
                        "Archivo basura que no es media (.url/.txt/.nfo).",
                    )
                )
    return issues


def analyze_media(db: Session, movies_root: Path, series_root: Path) -> list[dict]:
    """Analyze both folders; series issues first, then movie issues."""
    return analyze_series(db, series_root) + analyze_movies(db, movies_root)


class RenameError(ValueError):
    """Raised when a rename cannot be performed (validation failure)."""


def rename_media(db: Session, media_root: Path, path: str, new_name: str) -> dict:
    """Rename a file or folder on disk and keep the database in sync.

    ``path`` is the current absolute path (as reported by the analysis),
    ``new_name`` the new base name. Validates the target stays inside the
    media root and does not collide with an existing entry. Updates movie /
    episode / series rows whose ``file_path`` or ``folder_name`` changed.
    """
    old_path = Path(path)
    root = media_root.resolve()

    # Path safety: the target must live under the media root.
    if root not in old_path.resolve().parents:
        raise RenameError("La ruta está fuera del directorio de medios.")
    if not old_path.exists():
        raise RenameError("El archivo o carpeta ya no existe.")
    if not new_name or new_name in {".", ".."} or "/" in new_name or "\\" in new_name:
        raise RenameError("Nombre de destino no válido.")

    new_path = old_path.parent / new_name
    if new_path.exists():
        raise RenameError(f"Ya existe '{new_path.name}'.")

    old_str, new_str = str(old_path), str(new_path)
    old_folder = old_path.name
    was_dir = old_path.is_dir()

    old_path.rename(new_path)

    # Movie file.
    movie = repo_movies.get_by_file_path(db, old_str)
    if movie is not None:
        repo_movies.update(db, movie, file_path=new_str, file_name=new_path.name)

    # Episode file (loose file at the series root).
    episode = repo_series.get_episode_by_file_path(db, old_str)
    if episode is not None:
        episode.file_path = new_str
        episode.file_name = new_path.name
        db.commit()

    # Series folder: update the folder_name and all episode paths under it.
    series = repo_series.get_series_by_folder(db, old_folder)
    if series is not None and was_dir:
        series.folder_name = new_path.name
        prefix = old_str + "/"
        for ep in repo_series.list_episodes(db, series.id):
            if ep.file_path.startswith(prefix):
                ep.file_path = new_str + "/" + ep.file_path[len(prefix) :]
        db.commit()

    return {
        "path": old_str,
        "new_path": new_str,
        "movie_updated": movie is not None,
        "episode_updated": episode is not None,
        "series_updated": series is not None,
    }
