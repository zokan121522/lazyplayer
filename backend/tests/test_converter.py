"""Tests for the MP4 conversion service (converter.py).

ffmpeg is mocked away so the tests stay deterministic and fast: the fake
``subprocess.run`` writes the expected ``.part`` file and returns 0, or
fails with a non-zero code to exercise the failure path.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base
from app.models.movie import Movie
from app.services import converter


@pytest.fixture(autouse=True)
def _reset_state() -> None:
    converter._STATUS.clear()
    converter._ERRORS.clear()


@pytest.fixture()
def movie_db(tmp_path: Path):
    """In-memory session factory with a ready-to-convert movie row."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = factory()
    source = tmp_path / "Pelicula (2000).mkv"
    source.write_bytes(b"fake-video-bytes")
    movie = Movie(title="Pelicula", file_path=str(source), file_name=source.name)
    session.add(movie)
    session.commit()
    yield factory, movie.id, source
    session.close()
    Base.metadata.drop_all(engine)
    engine.dispose()


def _fake_ffmpeg_success(part: Path):
    def _fake_run(cmd, **kwargs):  # noqa: ANN001, ANN202
        part.parent.mkdir(parents=True, exist_ok=True)
        part.write_bytes(b"converted")
        return type("Proc", (), {"returncode": 0, "stderr": ""})
    return _fake_run


def _fake_ffmpeg_failure(part: Path):
    def _fake_run(cmd, **kwargs):  # noqa: ANN001, ANN202
        return type("Proc", (), {"returncode": 1, "stderr": "boom"})
    return _fake_run


def test_needs_conversion_by_extension() -> None:
    assert converter.needs_conversion(Path("a.mkv")) is True
    assert converter.needs_conversion(Path("a.avi")) is True
    assert converter.needs_conversion(Path("a.MP4")) is False
    assert converter.needs_conversion(Path("a.m4v")) is False


def test_convert_command_copies_h264_video(
    movie_db, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, _, source = movie_db
    monkeypatch.setattr(converter, "_needs_video_transcode", lambda *_: False)
    cmd = converter._convert_command(source, source.with_suffix(".mp4"))
    assert "-c:v" in cmd
    assert cmd[cmd.index("-c:v") + 1] == "copy"
    assert cmd[cmd.index("-c:a") + 1] == "aac"


def test_convert_command_transcodes_legacy_video(
    movie_db, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, _, source = movie_db
    monkeypatch.setattr(converter, "_needs_video_transcode", lambda *_: True)
    cmd = converter._convert_command(source, source.with_suffix(".mp4"))
    assert cmd[cmd.index("-c:v") + 1] == "libx264"


def test_convert_command_forces_mp4_muxer(
    movie_db, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ffmpeg must not guess the container from the ``.mp4.part`` extension."""
    _, _, source = movie_db
    monkeypatch.setattr(converter, "_needs_video_transcode", lambda *_: False)
    out = source.with_suffix(".mp4.part")
    cmd = converter._convert_command(source, out)
    assert "-f" in cmd
    assert cmd[cmd.index("-f") + 1] == "mp4"
    # The forced muxer must appear before the output path.
    assert cmd.index("-f") < cmd.index(str(out))


def test_enqueue_is_idempotent_while_queued(movie_db) -> None:
    factory, movie_id, _ = movie_db
    assert converter.enqueue_conversion(movie_id) is True
    assert converter.enqueue_conversion(movie_id) is False
    assert converter.conversion_status(movie_id) == "queued"
    # Drain the sentinel would never arrive; just verify no double-entry.
    assert converter._queue.qsize() == 1


def test_run_conversion_success(movie_db, monkeypatch: pytest.MonkeyPatch) -> None:
    factory, movie_id, source = movie_db
    target = source.with_suffix(".mp4")
    part = source.with_suffix(".mp4.part")
    monkeypatch.setattr(
        converter, "SessionLocal", factory, raising=False
    )
    monkeypatch.setattr(
        converter, "subprocess", type("S", (), {"run": _fake_ffmpeg_success(part)})
    )

    converter._run_conversion(movie_id)

    session = factory()
    movie = session.get(Movie, movie_id)
    session.close()
    assert converter.conversion_status(movie_id) == "done"
    assert movie.file_path == str(target)
    assert target.is_file()
    assert not source.exists()  # original deleted (user confirmed)


def test_run_conversion_failure_keeps_original(
    movie_db, monkeypatch: pytest.MonkeyPatch
) -> None:
    factory, movie_id, source = movie_db
    monkeypatch.setattr(converter, "SessionLocal", factory, raising=False)
    monkeypatch.setattr(
        converter, "subprocess", type("S", (), {"run": _fake_ffmpeg_failure(source)})
    )

    converter._run_conversion(movie_id)

    session = factory()
    movie = session.get(Movie, movie_id)
    session.close()
    assert converter.conversion_status(movie_id) == "failed"
    assert movie.file_path == str(source)  # DB untouched
    assert source.exists()  # original never deleted
    assert not source.with_suffix(".mp4.part").exists()
