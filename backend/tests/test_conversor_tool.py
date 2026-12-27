"""The batch MP4 converter: an original only goes when its copy is good."""

from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from app.core.config import get_settings
from app.models.movie import Movie
from app.models.series import Episode, Series
from app.services import converter
from app.tools import conversor


@pytest.fixture()
def media(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(get_settings(), "media_path", str(tmp_path))
    monkeypatch.setattr(get_settings(), "hls_cache_dir", str(tmp_path / ".hls_cache"))
    return tmp_path


def _file(path: Path, size: int = 100) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x" * size)
    return path


def _movie(db, path: Path) -> Movie:
    movie = Movie(title="Primate", file_path=str(path), file_name=path.name, duration_sec=5400)
    db.add(movie)
    db.commit()
    return movie


def _episode(db, path: Path) -> Episode:
    series = Series(title="Silo", folder_name="Silo")
    db.add(series)
    db.commit()
    episode = Episode(series_id=series.id, season_number=1, episode_number=2, title="E2",
                      file_path=str(path), file_name=path.name)
    db.add(episode)
    db.commit()
    return episode


@pytest.fixture()
def fake_ffmpeg(monkeypatch: pytest.MonkeyPatch) -> dict:
    """Transcoding writes a file; the review answers whatever the test says."""
    verdict: dict = {"problem": None}

    def transcode(source: Path, part: Path, key: int, total: float | None) -> None:
        part.write_bytes(b"mp4")

    monkeypatch.setattr(converter, "_transcode_to_mp4", transcode)
    monkeypatch.setattr(converter, "_probe_duration", lambda path: 5400.0)
    monkeypatch.setattr(conversor, "review", lambda source, copy: verdict["problem"])
    monkeypatch.setattr(conversor, "_enough_space", lambda source: True)
    monkeypatch.setattr(conversor.hls, "cache_dir_for", lambda path: path.parent / "no-cache")
    return verdict


def test_lists_films_and_episodes_without_mp4(db_session, media) -> None:
    movie = _movie(db_session, _file(media / "Peliculas" / "Primate.mkv", 700))
    _movie(db_session, _file(media / "Peliculas" / "Listo.mp4"))
    _movie(db_session, media / "Peliculas" / "no-esta.mkv")
    episode = _episode(db_session, _file(media / "Series" / "Silo" / "E2.avi", 300))

    items = conversor.list_items(db_session)

    assert [(i["key"], i["bytes"], i["ext"]) for i in items] == [
        (f"m{movie.id}", 700, "MKV"), (f"e{episode.id}", 300, "AVI"),
    ]
    assert (items[1]["series"], items[1]["season"], items[1]["episode"]) == ("Silo", 1, 2)
    assert all(i["estimate_sec"] > 0 for i in items)


def test_a_good_copy_replaces_the_original(db_session, media, fake_ffmpeg) -> None:
    source = _file(media / "Peliculas" / "Primate.mkv")
    movie = _movie(db_session, source)

    conversor.convert(db_session, f"m{movie.id}", delete_original=True)

    assert not source.exists() and source.with_suffix(".mp4").read_bytes() == b"mp4"
    assert movie.file_path.endswith("Primate.mp4") and movie.file_name == "Primate.mp4"


def test_a_bad_copy_is_thrown_away_and_nothing_changes(db_session, media, fake_ffmpeg) -> None:
    fake_ffmpeg["problem"] = "le faltan pistas de audio"
    source = _file(media / "Peliculas" / "Primate.mkv")
    movie = _movie(db_session, source)

    with pytest.raises(RuntimeError, match="pistas"):
        conversor.convert(db_session, f"m{movie.id}", delete_original=True)

    assert source.is_file() and movie.file_path == str(source)
    assert [p.name for p in source.parent.iterdir()] == ["Primate.mkv"]


def test_without_deleting_the_original_is_set_aside(db_session, media, fake_ffmpeg) -> None:
    source = _file(media / "Series" / "Silo" / "E2.avi")
    episode = _episode(db_session, source)

    conversor.convert(db_session, f"e{episode.id}", delete_original=False)

    assert not source.exists()
    assert (media / "_Originales" / "Series" / "Silo" / "E2.avi").is_file()
    assert episode.file_path.endswith("E2.mp4")


def test_an_existing_mp4_is_never_overwritten(db_session, media, fake_ffmpeg) -> None:
    source = _file(media / "Peliculas" / "Primate.mkv")
    other = _file(media / "Peliculas" / "Primate.mp4", 9)
    movie = _movie(db_session, source)

    with pytest.raises(RuntimeError, match="Ya hay un MP4"):
        conversor.convert(db_session, f"m{movie.id}", delete_original=True)

    assert source.is_file() and other.stat().st_size == 9


def test_nothing_starts_without_room_on_disk(db_session, media, fake_ffmpeg, monkeypatch) -> None:
    monkeypatch.setattr(conversor, "_enough_space", lambda source: False)
    source = _file(media / "Peliculas" / "Primate.mkv")
    movie = _movie(db_session, source)

    with pytest.raises(RuntimeError, match="sitio"):
        conversor.convert(db_session, f"m{movie.id}", delete_original=True)
    assert source.is_file()


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_the_review_catches_a_short_copy(tmp_path: Path) -> None:
    def clip(name: str, seconds: int) -> Path:
        path = tmp_path / name
        subprocess.run(
            ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"testsrc=d={seconds}:s=64x64",
             "-f", "lavfi", "-i", f"sine=d={seconds}", "-c:v", "libx264", "-c:a", "aac", str(path)],
            check=True,
        )
        return path

    original = clip("original.mkv", 40)

    assert conversor.review(original, clip("igual.mp4", 40)) is None
    assert "dura" in conversor.review(original, clip("corta.mp4", 10))


def test_a_batch_reports_each_result_and_goes_on_after_a_failure(
    db_session, media, fake_ffmpeg, monkeypatch
) -> None:
    good = _movie(db_session, _file(media / "Peliculas" / "Buena.mkv", 500))
    bad = _movie(db_session, _file(media / "Peliculas" / "Mala.mkv", 900))
    monkeypatch.setattr(
        conversor, "review",
        lambda source, copy: "le faltan pistas de audio" if source.stem == "Mala" else None,
    )
    monkeypatch.setattr(conversor, "SessionLocal", lambda: db_session)
    work = media / ".conversor"
    work.mkdir()
    (work / "job.json").write_text(
        json.dumps({"items": [f"m{good.id}", f"m{bad.id}"], "delete_originals": True})
    )

    conversor.run()

    state = json.loads((work / "state.json").read_text())
    assert [(i["key"], i["status"]) for i in state["items"]] == [
        (f"m{bad.id}", "fallida"), (f"m{good.id}", "hecha"),
    ]
    assert state["freed"] == 500 and state["finished"]
    assert (media / "Peliculas" / "Mala.mkv").is_file()
    assert not (media / "Peliculas" / "Buena.mkv").exists()


@pytest.mark.parametrize(
    ("stderr", "rejected"),
    [
        ("[null @ 0x1] Application provided invalid, non monotonically increasing dts\n", False),
        ("[null @ 0x1] non monotonically increasing dts\n[h264 @ 0x2] error while decoding MB\n", True),
    ],
)
def test_only_complaints_about_the_copy_count(monkeypatch, stderr: str, rejected: bool) -> None:
    monkeypatch.setattr(
        conversor.subprocess, "run",
        lambda *a, **k: subprocess.CompletedProcess(a, 0, "", stderr),
    )

    assert (conversor._decodes(["-i", "x.mp4"]) is not None) is rejected


# ─── The web server that drives it (runs on the Mac, outside the backend) ───


def _server():
    path = Path(__file__).resolve().parents[2] / "scripts" / "conversor" / "server.py"
    spec = importlib.util.spec_from_file_location("conversor_server", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_only_the_listed_devices_get_in() -> None:
    server = _server()
    server.DEVICES = {"100.64.0.2", "100.64.0.3"}  # made-up addresses
    for ip in ("127.0.0.1", "100.64.0.2", "100.64.0.3", "100.64.0.1"):
        assert server.allowed_client(ip, "100.64.0.1")
    for ip in ("100.64.0.9", "192.0.2.10", "8.8.8.8"):
        assert not server.allowed_client(ip, "100.64.0.1")


def test_other_websites_cannot_give_orders() -> None:
    server = _server()
    ours = {"Host": "100.64.0.1:8795", "X-Conversor": "1"}

    assert server.trusted_order(ours, "100.64.0.1")
    assert server.trusted_order({"Host": "127.0.0.1:8795", "X-Conversor": "1"}, None)
    assert not server.trusted_order({"Host": "100.64.0.1:8795"}, "100.64.0.1")
    assert not server.trusted_order({**ours, "Host": "malo.example:8795"}, "100.64.0.1")
