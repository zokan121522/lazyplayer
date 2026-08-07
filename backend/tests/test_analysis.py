"""Tests for the media analysis service (naming issues + renames)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api import library
from app.core.config import Settings
from app.repositories import movies as repo_movies
from app.repositories import series as repo_series
from app.services import analysis


def _seed_series(db: Session, folder: str, title: str | None = None) -> int:
    series, _ = repo_series.upsert_by_folder(
        db, folder_name=folder, title=title or folder
    )
    return series.id


def _seed_movie(db: Session, file_path: str, title: str, year: int | None) -> int:
    movie, _ = repo_movies.upsert_by_file_path(
        db, file_path=file_path, file_name=Path(file_path).name, title=title, year=year
    )
    return movie.id


# ─── analyze_series ──────────────────────────────────────────────────────────


def test_analyze_series_flags_transposition_typo(db_session: Session, tmp_path) -> None:
    """'Invansion' must be suggested as 'Invasion' (production case).

    Regression: a containment requirement rejected transposition typos
    ('Invansion' does not contain 'Invasion'), and the file extension was
    left glued to the parsed title, dropping the ratio below the threshold.
    """
    _seed_series(db_session, "Invasion")
    series_root = tmp_path / "Series"
    bad = series_root / "Invansion [HDTV 720p][Cap.203](wolfmax4k.com).mkv"
    bad.parent.mkdir(parents=True)
    bad.write_bytes(b"x")

    issues = analysis.analyze_series(db_session, series_root)

    assert len(issues) == 1
    issue = issues[0]
    assert issue["kind"] == "series"
    assert issue["type"] == "typo"
    assert issue["suggested_name"] == (
        "Invasion [HDTV 720p][Cap.203](wolfmax4k.com).mkv"
    )


def test_analyze_series_flags_typo_folder(db_session: Session, tmp_path) -> None:
    """A typo folder (not a loose file) also gets a rename suggestion."""
    _seed_series(db_session, "Invasion")
    series_root = tmp_path / "Series"
    bad = series_root / "Invansion [HDTV 720p][Cap.203]"
    bad.mkdir(parents=True)
    (bad / "ep.mkv").write_bytes(b"x")

    issues = analysis.analyze_series(db_session, series_root)

    assert len(issues) == 1
    assert issues[0]["type"] == "typo"
    assert issues[0]["suggested_name"] == "Invasion [HDTV 720p][Cap.203]"


def test_analyze_series_flags_duplicate_episode(db_session: Session, tmp_path) -> None:
    """Two folders for the same (show, season, episode) are a duplicate."""
    _seed_series(db_session, "Silo")
    series_root = tmp_path / "Series"
    a = series_root / "Silo [HDTV][Cap.104]"
    b = series_root / "Silo -Temporada 1 [HDTV][Cap.104]"
    a.mkdir(parents=True)
    b.mkdir()
    (a / "a.mkv").write_bytes(b"x")
    (b / "b.mkv").write_bytes(b"x")

    issues = analysis.analyze_series(db_session, series_root)

    assert [i["type"] for i in issues] == ["duplicate"]
    dup = issues[0]
    assert dup["kind"] == "series"
    # The duplicate is reported on the second path (sorted order).
    assert dup["path"] in {str(a), str(b)}


def test_analyze_series_clean_folder_no_issues(db_session: Session, tmp_path) -> None:
    """A folder matching a known series produces no issues."""
    _seed_series(db_session, "Silo")
    series_root = tmp_path / "Series"
    good = series_root / "Silo [HDTV][Cap.101]"
    good.mkdir(parents=True)
    (good / "ep.mkv").write_bytes(b"x")

    assert analysis.analyze_series(db_session, series_root) == []


def test_analyze_series_keeps_distinct_shows_separate(
    db_session: Session, tmp_path
) -> None:
    """Shows sharing a word ('Silo' / 'Silo Run') must not be flagged."""
    _seed_series(db_session, "Silo")
    _seed_series(db_session, "Silo Run")
    series_root = tmp_path / "Series"
    good = series_root / "Silo Run [HDTV][Cap.101]"
    good.mkdir(parents=True)
    (good / "ep.mkv").write_bytes(b"x")

    assert analysis.analyze_series(db_session, series_root) == []


# ─── analyze_movies ──────────────────────────────────────────────────────────


def test_analyze_movies_flags_title_mismatch(db_session: Session, tmp_path) -> None:
    """An accent-only difference in the disk name is flagged as fixable."""
    movie_path = tmp_path / "Movies" / "Agarralo como puedas (2025).mkv"
    movie_path.parent.mkdir(parents=True)
    movie_path.write_bytes(b"x")
    _seed_movie(db_session, str(movie_path), "Agárralo como puedas", 2025)

    issues = analysis.analyze_movies(db_session, tmp_path / "Movies")

    assert len(issues) == 1
    issue = issues[0]
    assert issue["type"] == "title_mismatch"
    assert issue["kind"] == "movie"
    assert issue["suggested_name"] == "Agárralo como puedas (2025).mkv"


def test_analyze_movies_ignores_year_difference(db_session: Session, tmp_path) -> None:
    """A year differing from the DB row is NOT flagged (TMDB years are not
    release years on disk; e.g. Hellboy (2026) vs 2024)."""
    movie_path = tmp_path / "Movies" / "Toy Story 4 (2019).avi"
    movie_path.parent.mkdir(parents=True)
    movie_path.write_bytes(b"x")
    _seed_movie(db_session, str(movie_path), "Toy Story 4", 2020)

    assert analysis.analyze_movies(db_session, tmp_path / "Movies") == []


def test_analyze_movies_ignores_alternative_title(
    db_session: Session, tmp_path
) -> None:
    """An alternative TMDB title on disk (Inception vs Origen) is intentional
    and must never be flagged as a mismatch."""
    movie_path = tmp_path / "Movies" / "Inception (2010).mp4"
    movie_path.parent.mkdir(parents=True)
    movie_path.write_bytes(b"x")
    _seed_movie(db_session, str(movie_path), "Origen", 2010)

    assert analysis.analyze_movies(db_session, tmp_path / "Movies") == []


def test_analyze_movies_flags_site_token(db_session: Session, tmp_path) -> None:
    """A release-site token in the name is flagged."""
    movie_path = tmp_path / "Movies" / "Dune.2021.DivxTotal.mkv"
    movie_path.parent.mkdir(parents=True)
    movie_path.write_bytes(b"x")
    _seed_movie(db_session, str(movie_path), "Dune", 2021)

    issues = analysis.analyze_movies(db_session, tmp_path / "Movies")

    assert [i["type"] for i in issues] == ["site_token"]
    assert issues[0]["kind"] == "movie"


def test_analyze_movies_flags_junk_files(db_session: Session, tmp_path) -> None:
    """Non-media junk left in the movies folder is flagged."""
    junk = tmp_path / "Movies" / "logo.url"
    junk.parent.mkdir(parents=True)
    junk.write_text("url\n")

    issues = analysis.analyze_movies(db_session, tmp_path / "Movies")

    assert len(issues) == 1
    assert issues[0]["type"] == "junk"
    assert issues[0]["path"] == str(junk)


def test_analyze_movies_clean_file_no_issues(db_session: Session, tmp_path) -> None:
    """A correctly named movie matching the DB produces no issues."""
    movie_path = tmp_path / "Movies" / "Toy Story 4 (2019).avi"
    movie_path.parent.mkdir(parents=True)
    movie_path.write_bytes(b"x")
    _seed_movie(db_session, str(movie_path), "Toy Story 4", 2019)

    assert analysis.analyze_movies(db_session, tmp_path / "Movies") == []


# ─── rename_media ────────────────────────────────────────────────────────────


def test_rename_media_updates_movie_row(db_session: Session, tmp_path) -> None:
    """Renaming a movie file updates its DB row (path + name)."""
    root = tmp_path
    old = root / "Movies" / "Toy Story 4.avi"
    old.parent.mkdir(parents=True)
    old.write_bytes(b"x")
    _seed_movie(db_session, str(old), "Toy Story 4", 2019)

    result = analysis.rename_media(db_session, root, str(old), "Toy Story 4 (2019).avi")

    assert not old.exists()
    assert (root / "Movies" / "Toy Story 4 (2019).avi").exists()
    movie = repo_movies.get_by_file_path(
        db_session, str(root / "Movies" / "Toy Story 4 (2019).avi")
    )
    assert movie is not None
    assert movie.file_name == "Toy Story 4 (2019).avi"
    assert result["movie_updated"] is True


def test_rename_media_updates_episode_row(db_session: Session, tmp_path) -> None:
    """Renaming a loose episode file updates its episode row."""
    root = tmp_path
    _seed_series(db_session, "Show")
    series = repo_series.get_series_by_folder(db_session, "Show")
    old = root / "Series" / "Show -T1.mkv"
    old.parent.mkdir(parents=True)
    old.write_bytes(b"x")
    repo_series.upsert_episode(
        db_session,
        file_path=str(old),
        file_name=old.name,
        series_id=series.id,
        season_number=1,
        episode_number=1,
        title="Show",
    )

    result = analysis.rename_media(db_session, root, str(old), "Show S01E01.mkv")

    assert not old.exists()
    ep = repo_series.get_episode_by_file_path(
        db_session, str(root / "Series" / "Show S01E01.mkv")
    )
    assert ep is not None
    assert ep.file_name == "Show S01E01.mkv"
    assert result["episode_updated"] is True


def test_rename_media_updates_series_folder_and_episodes(
    db_session: Session, tmp_path
) -> None:
    """Renaming a series folder updates folder_name and child episode paths."""
    root = tmp_path
    old_folder = root / "Series" / "Invansion [HDTV 720p][Cap.203]"
    episode = old_folder / "ep.mkv"
    episode.parent.mkdir(parents=True)
    episode.write_bytes(b"x")
    series, _ = repo_series.upsert_by_folder(
        db_session, folder_name=old_folder.name, title="Invansion [HDTV 720p][Cap.203]"
    )
    repo_series.upsert_episode(
        db_session,
        file_path=str(episode),
        file_name=episode.name,
        series_id=series.id,
        season_number=2,
        episode_number=3,
        title="Invansion",
    )

    result = analysis.rename_media(
        db_session, root, str(old_folder), "Invasion [HDTV 720p][Cap.203]"
    )

    new_folder = root / "Series" / "Invasion [HDTV 720p][Cap.203]"
    assert not old_folder.exists()
    assert new_folder.is_dir()
    assert (new_folder / "ep.mkv").exists()
    series = repo_series.get_series_by_id(db_session, series.id)
    assert series.folder_name == "Invasion [HDTV 720p][Cap.203]"
    ep = repo_series.get_episode_by_file_path(
        db_session, str(new_folder / "ep.mkv")
    )
    assert ep is not None
    assert result["series_updated"] is True


def test_rename_media_rejects_path_outside_root(db_session: Session, tmp_path) -> None:
    """A path outside the media root is rejected before any disk change."""
    outside = tmp_path.parent / "Escape.mkv"
    outside.write_bytes(b"x")

    with pytest.raises(analysis.RenameError, match="fuera del directorio"):
        analysis.rename_media(db_session, tmp_path, str(outside), "ok.mkv")


def test_rename_media_rejects_invalid_names(db_session: Session, tmp_path) -> None:
    """Empty, relative and slash-containing names are rejected."""
    src = tmp_path / "Movie.avi"
    src.write_bytes(b"x")

    for bad in ("", ".", "..", "a/b.mkv", r"a\b.mkv"):
        with pytest.raises(analysis.RenameError, match="Nombre de destino"):
            analysis.rename_media(db_session, tmp_path, str(src), bad)


def test_rename_media_rejects_missing_file(db_session: Session, tmp_path) -> None:
    """A path that does not exist is rejected."""
    missing = tmp_path / "Ghost.mkv"

    with pytest.raises(analysis.RenameError, match="ya no existe"):
        analysis.rename_media(db_session, tmp_path, str(missing), "ok.mkv")


def test_rename_media_rejects_collision(db_session: Session, tmp_path) -> None:
    """Renaming onto an existing path is rejected."""
    src = tmp_path / "Movie.avi"
    src.write_bytes(b"x")
    (tmp_path / "Other.avi").write_bytes(b"x")

    with pytest.raises(analysis.RenameError, match="Ya existe"):
        analysis.rename_media(db_session, tmp_path, str(src), "Other.avi")


# ─── API endpoints ───────────────────────────────────────────────────────────


def _patch_media_path(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> Settings:
    """Point get_settings().media_path at tmp_path for library endpoints."""
    settings = Settings(media_path=str(tmp_path))
    monkeypatch.setattr(library, "get_settings", lambda: settings)
    return settings


def test_analysis_endpoint_reports_issues(
    client: TestClient,
    auth_headers: dict[str, str],
    db_session: Session,
    tmp_path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """GET /api/library/analysis surfaces the typo found on disk."""
    _patch_media_path(monkeypatch, tmp_path)
    _seed_series(db_session, "Invasion")
    bad = tmp_path / "Series" / "Invansion [HDTV 720p][Cap.203](wolfmax4k.com).mkv"
    bad.parent.mkdir(parents=True)
    bad.write_bytes(b"x")

    resp = client.get("/api/library/analysis", headers=auth_headers)

    assert resp.status_code == 200
    data = resp.json()
    assert data["count"] == 1
    assert data["issues"][0]["type"] == "typo"
    assert "Invasion" in data["issues"][0]["suggested_name"]


def test_analysis_endpoint_requires_auth(
    client: TestClient, tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """GET /api/library/analysis without a token is rejected."""
    _patch_media_path(monkeypatch, tmp_path)

    resp = client.get("/api/library/analysis")

    assert resp.status_code == 401


def test_rename_endpoint_moves_movie_and_updates_db(
    client: TestClient,
    auth_headers: dict[str, str],
    db_session: Session,
    tmp_path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """POST /api/library/rename renames on disk and syncs the movie row."""
    _patch_media_path(monkeypatch, tmp_path)
    old = tmp_path / "Movies" / "Toy Story 4.avi"
    old.parent.mkdir(parents=True)
    old.write_bytes(b"x")
    _seed_movie(db_session, str(old), "Toy Story 4", 2019)

    resp = client.post(
        "/api/library/rename",
        headers=auth_headers,
        json={"path": str(old), "new_name": "Toy Story 4 (2019).avi"},
    )

    assert resp.status_code == 200
    data = resp.json()
    assert data["movie_updated"] is True
    assert data["new_path"].endswith("Toy Story 4 (2019).avi")
    assert not old.exists()
    assert (tmp_path / "Movies" / "Toy Story 4 (2019).avi").exists()


def test_rename_endpoint_rejects_invalid_target(
    client: TestClient,
    auth_headers: dict[str, str],
    db_session: Session,
    tmp_path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """POST /api/library/rename maps RenameError to HTTP 422."""
    _patch_media_path(monkeypatch, tmp_path)
    old = tmp_path / "Movie.avi"
    old.write_bytes(b"x")

    resp = client.post(
        "/api/library/rename",
        headers=auth_headers,
        json={"path": str(old), "new_name": "../escape.mkv"},
    )

    assert resp.status_code == 422
    assert "Nombre de destino" in resp.json()["detail"]


def test_rename_endpoint_rejects_outside_root(
    client: TestClient,
    auth_headers: dict[str, str],
    db_session: Session,
    tmp_path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A path outside the media root yields 422 without touching disk."""
    _patch_media_path(monkeypatch, tmp_path)
    outside = tmp_path.parent / "Escape.mkv"
    outside.write_bytes(b"x")

    resp = client.post(
        "/api/library/rename",
        headers=auth_headers,
        json={"path": str(outside), "new_name": "ok.mkv"},
    )

    assert resp.status_code == 422
    assert "fuera del directorio" in resp.json()["detail"]
