"""Tests for the library scanner."""

from __future__ import annotations

from pathlib import Path

from app.services.scanner import (
    derive_series_title,
    parse_episode_filename,
    series_structure,
    video_files,
)


def test_video_files_finds_media_recursively(tmp_path: Path) -> None:
    (tmp_path / "movies").mkdir()
    (tmp_path / "movies" / "Inception.2010.mkv").write_bytes(b"x")
    (tmp_path / "movies" / "readme.txt").write_text("not video")
    (tmp_path / "series").mkdir()
    (tmp_path / "series" / "Dune.2021.mp4").write_bytes(b"x")

    found = video_files(tmp_path)

    names = {p.name for p in found}
    assert names == {"Inception.2010.mkv", "Dune.2021.mp4"}


def test_video_files_missing_root_returns_empty(tmp_path: Path) -> None:
    assert video_files(tmp_path / "does-not-exist") == []


def test_parse_episode_filename_folder_with_cap_no_extension() -> None:
    """A folder name ending in 'Cap.NNN' must keep the marker intact.

    Regression: ``Path('Silo [HDTV][Cap.104]').stem`` truncated at the last
    dot to ``'Silo [HDTV][Cap'``, so the episode marker was lost and the
    folder fell through to the plain-title layout instead of grouping under
    the show.
    """
    assert parse_episode_filename("Silo [HDTV][Cap.104]") == (1, 4, "Silo")
    assert parse_episode_filename("Silo -Temporada 1 [HDTV][Cap.105]") == (
        1,
        5,
        "Silo",
    )


def test_parse_episode_filename_file_still_strips_extension() -> None:
    assert parse_episode_filename("Breaking.Bad.S01E01.Pilot.mkv") == (
        1,
        1,
        "Pilot",
    )


def test_derive_series_title_normalizes_tag_variants() -> None:
    assert derive_series_title("Silo - Temporada 1 [HDTV][Cap.104]") == "silo"
    assert derive_series_title("Silo -Temporada 1 [HDTV][Cap.105]") == "silo"
    assert derive_series_title("Silo [HDTV 720p][Cap.302]") == "silo"


def test_series_structure_groups_tag_variant_folders(tmp_path: Path) -> None:
    """All Silo release variants consolidate into ONE series entry.

    Mirrors the real library: flat folders per episode with different tag
    spellings must group under a single derived title.
    """
    root = tmp_path / "Series"
    variants = [
        "Silo - Temporada 1 [HDTV][Cap.101][Castellano][www.AtomoHD.CARE]",
        "Silo - Temporada 1 [HDTV][Cap.104]",
        "Silo -Temporada 1 [HDTV][Cap.105]",
        "Silo [HDTV][Cap.108]",
    ]
    for folder in variants:
        (root / folder).mkdir(parents=True)
        (root / folder / f"{folder}.avi").write_bytes(b"x")

    entries = series_structure(root)

    assert len(entries) == 1
    assert entries[0]["folder"] == "Silo"
    assert len(entries[0]["episodes"]) == 4
