"""Tests for the library scanner."""

from __future__ import annotations

from pathlib import Path

from app.services.scanner import video_files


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
