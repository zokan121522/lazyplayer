"""Library scanner: locate video files under the media root.

Movies live directly under ``<root>/<movies_dir>`` (any depth). Series
follow either a ``ShowName/Season 01/Episode 01.mkv`` structure or the
flat "one folder per episode" layout common in Spanish releases::

    Series/Invasion - Temporada 1 [HDTV][Cap.105][Castellano][www.x.com]/
        Invasion - Temporada 1 [HDTV][Cap.105][Castellano][www.x.com].avi
"""

from __future__ import annotations

import re
from pathlib import Path

from mutagen import File, MutagenError

VIDEO_EXTENSIONS: frozenset[str] = frozenset(
    {".mp4", ".mkv", ".avi", ".mov", ".m4v", ".wmv"}
)

# Tags torrent/quality/release groups that pollute Spanish release names,
# e.g. [Bluray 720p], [HDTV], [Esp], [Castellano], (HDRip), (EliteTorrent.net),
# (wolfmax4k.com), [www.AtomixHQ.one], [TAquillaSPa.com], [WwW.DivxTotaL.CoM].
# ``(Inside Out)`` style parentheticals WITHOUT a tag are preserved.
_TAG_RE = re.compile(
    r"\[[^\]]*\]"
    r"|\([^)]*(?:rip|hd|dvd|web|blu|xvid|divx|ac3|5\.1|720p|1080p|"
    r"torrent|telegram|www\.|\.com|\.net|\.org|\.one)[^)]*\)",
    re.IGNORECASE,
)

# Trailing site tokens appended without brackets, e.g. "DivxTotal", "Okmadrid".
_SITE_TOKEN_RE = re.compile(
    r"(?i)(?:\s*[-.]?\s*(?:divxtotal|elitetorrent|atomixhq|pctmix|pctnew|"
    r"nucleohd|taquillaspa|wolfmax4k|okmadrid|descargas2020|espo|tdt)\b\s*)+$"
)

_TITLE_YEAR_RE = re.compile(
    r"^(?P<title>.+?)[.\s(]*(?P<year>(?:19|20)\d{2})?[.\s)]*$"
)
_EPISODE_RE = re.compile(
    r"(?i)(?:\bs(\d{1,2})[.\s_-]*e(\d{1,3})\b|\b(\d{1,2})x(\d{1,3})\b)"
)
_SEASON_RE = re.compile(r"(?i)(?:season|temporada|s)[\s._-]*(\d{1,2})")
_CAP_RE = re.compile(r"(?i)\bcap(?:\.|\s*ítulo|\s*itulo|\.)?\s*(\d{1,4})\b")
_TEMPORADA_RE = re.compile(r"(?i)\btemporada\s*(\d{1,2})\b")


def _strip_tags(name: str) -> str:
    """Remove torrent tags from a name while keeping real parentheticals."""
    cleaned = _TAG_RE.sub(" ", name)
    cleaned = re.sub(r"[._]", " ", cleaned)
    cleaned = _SITE_TOKEN_RE.sub(" ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip(" -")


def parse_filename(stem: str) -> tuple[str, int | None]:
    """Extract (title, year) from a video file or folder stem.

    Handles common release-name patterns::

        'The.Matrix.1999'                       -> ('The Matrix', 1999)
        'Dune.Part.Two.2024'                    -> ('Dune Part Two', 2024)
        'Ballerina (2025) [Bluray 720p][Esp]'   -> ('Ballerina', 2025)
        'Interstellar'                          -> ('Interstellar', None)
        'Del.reves.(Inside.Out).(HDRip)...avi'  -> ('Del reves (Inside Out)', None)
    """
    cleaned = _strip_tags(stem)
    match = _TITLE_YEAR_RE.match(cleaned)
    if not match:
        return cleaned, None
    title = re.sub(r"\s+", " ", match.group("title")).strip(" -")
    year = match.group("year")
    return title, int(year) if year else None


def parse_episode_filename(name: str) -> tuple[int | None, int | None, str]:
    """Return (season, episode, title) from an episode file name.

    Recognizes ``S01E02``, ``1x02`` and the Spanish ``Cap.105`` pattern::

        'Breaking.Bad.S01E01.Pilot.mkv'                    -> (1, 1, 'Pilot')
        'The.Office.1x02.Interview.mp4'                    -> (1, 2, 'Interview')
        'Invasion.T1E05.Castellano.mkv'                    -> (1, 5, 'Invasion')
        'Invasion - Temporada 1 [HDTV][Cap.105]...avi'     -> (1, 5, 'Invasion')
        'My.Clip.mp4'                                      -> (None, None, 'My Clip')

    ``name`` may be a file name or a folder name. The trailing extension is
    stripped only for real video files; folder names (e.g. ``Silo [HDTV]
    [Cap.104]``) are kept whole so the ``Cap.104`` marker survives.
    """
    path = Path(name)
    stem = path.stem if path.suffix.lower() in VIDEO_EXTENSIONS else name
    match = _EPISODE_RE.search(stem)
    if match:
        season = int(match.group(1) or match.group(3))
        episode = int(match.group(2) or match.group(4))
        # The show title lives in the parent folder for the traditional
        # layout, so the episode title is the text AFTER the S/E marker
        # ('Breaking.Bad.S01E01.Pilot.mkv' -> 'Pilot').
        title = _strip_tags(stem[match.end() :])
        return season, episode, title

    cap = _CAP_RE.search(stem)
    if cap:
        digits = cap.group(1)
        season, episode = _cap_to_season_episode(digits)
        explicit = _TEMPORADA_RE.search(stem)
        if explicit:
            season = int(explicit.group(1))
            if len(digits) >= 2:
                episode = int(digits[-2:])
        title = _strip_tags(_TEMPORADA_RE.sub(" ", stem))
        title = _CAP_RE.sub(" ", title)
        title = re.sub(r"\s+", " ", title).strip(" -")
        return season, episode, title

    return None, None, _clean_title(stem)


def _cap_to_season_episode(digits: str) -> tuple[int, int]:
    """Interpret a Spanish ``Cap.XXX`` number.

    Convention: the first digit is the season, the rest the episode, so
    Cap.105 -> season 1, episode 5; Cap.201 -> season 2, episode 1; Cap.302
    -> season 3, episode 2. Single digits default to season 1.
    """
    if len(digits) >= 3:
        return int(digits[0]), int(digits[1:])
    if len(digits) == 2:
        return int(digits[0]), int(digits[1])
    return 1, int(digits)


def parse_season_number(name: str) -> int | None:
    """Extract the season number from a folder name like 'Season 01'."""
    match = _SEASON_RE.search(name)
    if not match:
        return None
    return int(match.group(1))


def duration_seconds(path: str | Path) -> int | None:
    """Return the media duration in whole seconds, or None when unknown.

    Uses mutagen to read container metadata; never raises on malformed files.
    """
    try:
        media = File(path)
        if media is None or media.info is None:
            return None
        return round(media.info.length)
    except (MutagenError, OSError, ValueError):
        return None


def video_files(root: str | Path) -> list[Path]:
    """Return every video file under ``root``, sorted by path."""
    root_path = Path(root)
    if not root_path.exists():
        return []
    return [
        p
        for p in sorted(root_path.rglob("*"))
        if p.is_file()
        and p.suffix.lower() in VIDEO_EXTENSIONS
        # Downloaded trailers live in _Fichas: they are not movies.
        and "_Fichas" not in p.relative_to(root_path).parts
    ]


def _videos_in(directory: Path) -> list[Path]:
    """Video files directly inside a directory (non-recursive), sorted."""
    return [
        p
        for p in sorted(directory.iterdir())
        if p.is_file() and p.suffix.lower() in VIDEO_EXTENSIONS
    ]


def _clean_title(stem: str) -> str:
    cleaned = re.sub(r"[._]", " ", stem)
    return re.sub(r"\s+", " ", cleaned).strip(" -")


def _series_title_from_episode(stem: str) -> tuple[str, int | None]:
    """Derive the show title from a flat 'one folder per episode' entry.

    Returns (title, year). Drops season/episode markers and torrent tags::

        'Invasion - Temporada 1 [HDTV][Cap.105]...'  -> ('Invasion', None)
        'Invasion [HDTV 720p][Cap.201]'              -> ('Invasion', None)
    """
    cleaned = _strip_tags(stem)
    cleaned = _TEMPORADA_RE.sub(" ", cleaned)
    cleaned = _CAP_RE.sub(" ", cleaned)
    cleaned = _EPISODE_RE.sub(" ", cleaned)
    cleaned = re.sub(r"\s*-\s*", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" -")
    title, year = parse_filename(cleaned)
    return title, year


def derive_series_title(stem: str) -> str:
    """Canonical, lower-cased show title used to consolidate series entries.

    Two releases of the same show that differ only in tags/season markers
    ("Silo - Temporada 1 [HDTV][Cap.104]" vs "Silo -Temporada 1") share
    the same derived key, so they map onto a single series row.
    """
    title, _ = _series_title_from_episode(stem)
    return title.strip().lower()


def series_structure(root: str | Path) -> list[dict]:
    """Parse media entries into series descriptors.

    Supports two layouts under ``root``:

    1. Flat "one folder per episode" (Spanish releases)::

        root/Invasion - Temporada 1 [HDTV][Cap.105][Castellano].../
            Invasion - Temporada 1 [HDTV][Cap.105][Castellano]....avi

       Episodes sharing the same show title are grouped into one series.

    2. Traditional layout::

        root/ShowName/Season 01/Episode 01.mkv
        root/ShowName/Episode 01.mkv

    Returns ``[{folder, title, year, episodes}]`` where each episode is
    ``{path, season, episode, title}``. Episodes without a parsable
    season/episode number are skipped (they cannot be ordered).
    """
    root_path = Path(root)
    if not root_path.exists():
        return []

    grouped: dict[str, dict] = {}
    order: list[str] = []

    def add_episode(show_title: str, year: int | None, ep: dict) -> None:
        if ep["season"] is None or ep["episode"] is None:
            return
        if show_title not in grouped:
            grouped[show_title] = {
                "folder": show_title,
                "title": show_title,
                "year": year,
                "episodes": [],
            }
            order.append(show_title)
        grouped[show_title]["episodes"].append(ep)

    for entry in sorted(root_path.iterdir()):
        if entry.name == "_Fichas":
            continue
        if entry.is_dir():
            # Layout 1: is this folder a single episode (Cap.XXX / SxxExx)?
            season, episode, _ = parse_episode_filename(entry.name)
            if season is not None and episode is not None:
                title, year = _series_title_from_episode(entry.name)
                for path in _videos_in(entry):
                    _, _, ep_title = parse_episode_filename(path.name)
                    add_episode(
                        title,
                        year,
                        {
                            "path": path,
                            "season": season,
                            "episode": episode,
                            "title": ep_title,
                        },
                    )
                continue

            # Layout 2: traditional ShowName/[Season NN]/episodes structure.
            show_title, year = parse_filename(entry.name)
            season_folders = [p for p in entry.iterdir() if p.is_dir()]
            if season_folders:
                for season_dir in sorted(season_folders):
                    season_num = parse_season_number(season_dir.name)
                    for path in _videos_in(season_dir):
                        s, e, ep_title = parse_episode_filename(path.name)
                        add_episode(
                            show_title,
                            year,
                            {
                                "path": path,
                                "season": season_num if season_num is not None else s,
                                "episode": e,
                                "title": ep_title,
                            },
                        )
            else:
                for path in _videos_in(entry):
                    s, e, ep_title = parse_episode_filename(path.name)
                    add_episode(
                        show_title,
                        year,
                        {"path": path, "season": s, "episode": e, "title": ep_title},
                    )
        elif entry.is_file() and entry.suffix.lower() in VIDEO_EXTENSIONS:
            # Loose episode files at the root (flat layout without folders).
            season, episode, _ = parse_episode_filename(entry.name)
            if season is not None and episode is not None:
                title, year = _series_title_from_episode(entry.name)
                _, _, ep_title = parse_episode_filename(entry.name)
                add_episode(
                    title,
                    year,
                    {
                        "path": entry,
                        "season": season,
                        "episode": episode,
                        "title": ep_title,
                    },
                )

    series = []
    for show_title in order:
        show = grouped[show_title]
        show["episodes"].sort(key=lambda ep: (ep["season"], ep["episode"]))
        series.append(show)
    return series
