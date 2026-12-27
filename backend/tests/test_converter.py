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
    converter._PROGRESS.clear()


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


class _FakeStream:
    """Stand-in for a Popen pipe with a ``read()``."""

    def __init__(self, data: str = "") -> None:
        self._data = data

    def read(self) -> str:
        return self._data


def _fake_ffmpeg_success(part: Path):
    """Fake ffmpeg: probes duration, then writes the ``.part`` via Popen and
    reports progress (``-progress pipe:1`` lines) before finishing cleanly."""

    def _fake_run(cmd, **kwargs):  # noqa: ANN001, ANN202
        return type("Proc", (), {"returncode": 0, "stdout": '{"format": {"duration": "12"}}'})

    def _fake_popen(cmd, **kwargs):  # noqa: ANN001, ANN202
        part.parent.mkdir(parents=True, exist_ok=True)
        part.write_bytes(b"converted")
        return type(
            "Proc",
            (),
            {
                "returncode": 0,
                # Mirror real ffmpeg 7.x output: BOTH out_time_us and
                # out_time_ms carry microseconds, and ms comes after us.
                "stdout": iter(
                    [
                        "out_time_us=3000000",
                        "out_time_ms=3000000",
                        "out_time_us=12000000",
                        "out_time_ms=12000000",
                    ]
                ),
                "stderr": _FakeStream(),
                "wait": lambda: 0,
            },
        )

    return type(
        "S", (), {"run": _fake_run, "Popen": _fake_popen, "PIPE": -1}
    )


def _fake_ffmpeg_failure(source: Path):
    """Fake ffmpeg that fails: probe fails too (no duration available)."""

    def _fake_run(cmd, **kwargs):  # noqa: ANN001, ANN202
        return type("Proc", (), {"returncode": 1, "stdout": ""})

    def _fake_popen(cmd, **kwargs):  # noqa: ANN001, ANN202
        return type(
            "Proc",
            (),
            {
                "returncode": 1,
                "stdout": iter([]),
                "stderr": _FakeStream("boom"),
                "wait": lambda: 1,
            },
        )

    return type(
        "S", (), {"run": _fake_run, "Popen": _fake_popen, "PIPE": -1}
    )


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
    # Audio must be downmixed to stereo (AAC 5.1 is silent in Safari/iPad).
    assert "-ac" in cmd
    assert cmd[cmd.index("-ac") + 1] == "2"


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
        converter,
        "subprocess",
        _fake_ffmpeg_success(part),
    )

    converter._run_conversion(movie_id)

    session = factory()
    movie = session.get(Movie, movie_id)
    session.close()
    assert converter.conversion_status(movie_id) == "done"
    assert converter.conversion_progress(movie_id) == 100.0
    assert movie.file_path == str(target)
    assert target.is_file()
    assert not source.exists()  # original deleted (user confirmed)


def test_run_conversion_failure_keeps_original(
    movie_db, monkeypatch: pytest.MonkeyPatch
) -> None:
    factory, movie_id, source = movie_db
    monkeypatch.setattr(converter, "SessionLocal", factory, raising=False)
    monkeypatch.setattr(
        converter,
        "subprocess",
        _fake_ffmpeg_failure(source),
    )

    converter._run_conversion(movie_id)

    session = factory()
    movie = session.get(Movie, movie_id)
    session.close()
    assert converter.conversion_status(movie_id) == "failed"
    assert movie.file_path == str(source)  # DB untouched
    assert source.exists()  # original never deleted
    assert not source.with_suffix(".mp4.part").exists()


def test_progress_tracking_while_running() -> None:
    """Progress reflects ffmpeg's out_time while converting and pins at 100 on done."""
    assert converter.conversion_progress(99) is None
    converter._set_progress(99, 42.5)
    assert converter.conversion_progress(99) == 42.5
    converter._set_status(99, "done")
    assert converter.conversion_progress(99) == 100.0


def test_progress_line_ignores_ffmpeg_ms_us_bug() -> None:
    """ffmpeg 7.x writes microseconds in out_time_ms too (ms comes after us
    per block). Both must divide by 1_000_000 so progress is not inflated
    1000x, which used to pin the bar at 100% within seconds."""
    movie_id = 7
    converter._set_progress(movie_id, 0.0)
    # 12 s movie: 3 s tick → 25%, even with out_time_ms carrying us.
    converter._handle_progress_line(movie_id, "out_time_us=3000000", 12.0)
    converter._handle_progress_line(movie_id, "out_time_ms=3000000", 12.0)
    assert converter.conversion_progress(movie_id) == 25.0


def test_enqueue_resets_progress(movie_db) -> None:
    """Re-queuing a failed movie must not show stale progress."""
    factory, movie_id, _ = movie_db
    converter._set_progress(movie_id, 33.0)
    assert converter.enqueue_conversion(movie_id) is True
    assert converter.conversion_progress(movie_id) is None


def test_run_conversion_ignores_corrupt_duration_sec(
    movie_db, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Regression: a corrupt ``movie.duration_sec`` (e.g. 6 s for a 100-min
    movie, as seen in production) must NOT become the progress denominator.
    The fresh ffprobe duration (12 s in the fake) always wins."""
    factory, movie_id, source = movie_db

    # Simulate the corrupt DB row found in production (Toy Story 4, id 30).
    session = factory()
    movie = session.get(Movie, movie_id)
    movie.duration_sec = 6
    session.commit()
    session.close()

    captured: dict[str, float | None] = {}

    def _fake_transcode(source, part, mid, total_sec):  # noqa: ANN001, ANN202
        captured["total_sec"] = total_sec
        part.parent.mkdir(parents=True, exist_ok=True)
        part.write_bytes(b"converted")

    monkeypatch.setattr(converter, "SessionLocal", factory, raising=False)
    monkeypatch.setattr(
        converter,
        "subprocess",
        _fake_ffmpeg_success(source.with_suffix(".mp4.part")),
    )
    monkeypatch.setattr(converter, "_transcode_to_mp4", _fake_transcode)

    converter._run_conversion(movie_id)

    # Denominator comes from the probe (12 s), not the corrupt DB row (6 s).
    assert captured["total_sec"] == 12.0

    # One ffmpeg tick at 3 s of a 12 s movie: 25%, never 50% (3/6).
    converter._handle_progress_line(movie_id, "out_time_us=3000000", captured["total_sec"])
    assert converter.conversion_progress(movie_id) == 25.0
