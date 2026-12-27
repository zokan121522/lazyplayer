"""Tests for on-the-fly streaming transcode decisions (streaming.py).

ffprobe/ffmpeg are mocked away so the tests stay deterministic and fast;
the codec decision logic is what matters here.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.responses import FileResponse, StreamingResponse

from app.core import streaming

# The _codecs helper re-binds these module attributes; keep the real
# implementations so they can be restored after every test (mutations must
# not leak into later test modules in the same suite run).
_REAL_AUDIO_CODECS = streaming._audio_codecs
_REAL_VIDEO_CODECS = streaming._video_codecs


@pytest.fixture(autouse=True)
def _clear_codec_cache(monkeypatch: pytest.MonkeyPatch) -> None:
    """Never leak codec decisions across tests (lru_cache keyed on path+mtime)."""
    streaming._needs_audio_transcode.cache_clear()
    streaming._needs_video_transcode.cache_clear()
    streaming._needs_transcode.cache_clear()
    # Undo any attribute mutation from the _codecs helper: without this,
    # a later test module calling stream_video() would run with the last
    # fake probe lambdas and wrongly transcode (empty output).
    monkeypatch.setattr(streaming, "_audio_codecs", _REAL_AUDIO_CODECS)
    monkeypatch.setattr(streaming, "_video_codecs", _REAL_VIDEO_CODECS)


def _fake_media(tmp_path: Path) -> Path:
    path = tmp_path / "clip.mkv"
    path.write_bytes(b"fake-video-bytes")
    return path


def _codecs(*, audio: set[str], video: set[str]) -> None:
    """Force the probe results used by the cached decision helpers."""
    streaming._audio_codecs = lambda _path: set(audio)  # type: ignore[method-assign]
    streaming._video_codecs = lambda _path: set(video)  # type: ignore[method-assign]


def test_needs_transcode_false_for_browser_safe_codecs(tmp_path: Path) -> None:
    _codecs(audio={"aac"}, video={"h264"})
    path = _fake_media(tmp_path)

    assert streaming._needs_transcode(str(path), 0) is False


def test_needs_transcode_true_for_ac3_audio(tmp_path: Path) -> None:
    _codecs(audio={"ac3"}, video={"h264"})
    path = _fake_media(tmp_path)

    assert streaming._needs_transcode(str(path), 0) is True


def test_needs_transcode_true_for_mp3_audio(tmp_path: Path) -> None:
    _codecs(audio={"mp3"}, video={"h264"})
    path = _fake_media(tmp_path)

    assert streaming._needs_transcode(str(path), 0) is True


def test_needs_transcode_true_for_truehd_audio(tmp_path: Path) -> None:
    # BDRemux audio (e.g. Iron Man 1): Safari cannot decode TrueHD.
    _codecs(audio={"truehd"}, video={"h264"})
    path = _fake_media(tmp_path)

    assert streaming._needs_transcode(str(path), 0) is True


def test_needs_transcode_true_for_dts_audio(tmp_path: Path) -> None:
    _codecs(audio={"dts"}, video={"h264"})
    path = _fake_media(tmp_path)

    assert streaming._needs_transcode(str(path), 0) is True


def test_needs_transcode_true_for_legacy_mpeg4_video(tmp_path: Path) -> None:
    # MPEG-4 Part 2 — what old AVIs (Xvid/DivX) report in ffprobe.
    _codecs(audio={"aac"}, video={"mpeg4"})
    path = _fake_media(tmp_path)

    assert streaming._needs_transcode(str(path), 0) is True


def test_needs_transcode_true_for_msmpeg4_video(tmp_path: Path) -> None:
    _codecs(audio={"aac"}, video={"msmpeg4v3"})
    path = _fake_media(tmp_path)

    assert streaming._needs_transcode(str(path), 0) is True


def test_transcode_command_encodes_video_when_legacy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = _fake_media(tmp_path)
    monkeypatch.setattr(streaming, "_needs_video_transcode", lambda _p, _m: True)

    cmd = streaming._transcode_command(path)

    video_idx = cmd.index("-c:v")
    assert cmd[video_idx : video_idx + 6] == [
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "23",
    ]
    # Audio is always re-encoded to AAC in a fragmented MP4 for the browser.
    assert "-c:a" in cmd
    assert "aac" in cmd
    # Downmixed to stereo — AAC 5.1 plays silent in Safari/iPad.
    assert "-ac" in cmd
    assert "2" in cmd
    assert "frag_keyframe+empty_moov+default_base_moof" in cmd


def test_transcode_command_copies_video_when_audio_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = _fake_media(tmp_path)
    monkeypatch.setattr(streaming, "_needs_video_transcode", lambda _p, _m: False)

    cmd = streaming._transcode_command(path)

    video_idx = cmd.index("-c:v")
    assert cmd[video_idx : video_idx + 2] == ["-c:v", "copy"]
    assert "libx264" not in cmd


def test_stream_video_returns_transcode_stream_when_needed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = _fake_media(tmp_path)
    monkeypatch.setattr(streaming, "_needs_transcode", lambda _p, _m: True)

    async def _fake_transcode(_path: Path) -> None:
        yield b""

    monkeypatch.setattr(streaming, "_transcode_stream", _fake_transcode)

    response = streaming.stream_video(path)

    assert isinstance(response, StreamingResponse)
    assert response.headers["Accept-Ranges"] == "none"
    assert response.headers["Cache-Control"] == "no-cache"


def test_stream_video_serves_file_when_safe(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = _fake_media(tmp_path)
    monkeypatch.setattr(streaming, "_needs_transcode", lambda _p, _m: False)

    response = streaming.stream_video(path)

    assert isinstance(response, FileResponse)
    assert response.media_type == "video/x-matroska"
    # Native codecs keep Starlette's byte-range seek support.
    assert response.headers.get("accept-ranges") != "none"
