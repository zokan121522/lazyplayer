"""El audio en castellano va primero, al reproducir y al convertir."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from app.core import hls, streaming
from app.services import converter


def _fake_probe(monkeypatch: pytest.MonkeyPatch, *tracks: tuple) -> None:
    """ffprobe answers with these (language, title) audio tracks."""
    streams = []
    for language, title in tracks:
        tags = {}
        if language:
            tags["language"] = language
        if title:
            tags["title"] = title
        streams.append({"tags": tags})

    def run(cmd, **_kwargs):
        return subprocess.CompletedProcess(cmd, 0, json.dumps({"streams": streams}), "")

    monkeypatch.setattr(streaming.subprocess, "run", run)
    streaming.audio_order.cache_clear()
    for module in (streaming, hls, converter):
        monkeypatch.setattr(module, "_needs_video_transcode", lambda *_: False)


def _source(tmp_path: Path) -> Path:
    source = tmp_path / "movie.mkv"
    source.write_bytes(b"x")
    return source


def _audio_maps(cmd: list[str]) -> list[str]:
    return [cmd[i + 1] for i, arg in enumerate(cmd) if arg == "-map" and ":a" in cmd[i + 1]]


@pytest.mark.parametrize(
    ("tracks", "expected"),
    [
        ((("eng", "Inglés [Original]"), ("spa", "Español (España)")), (1, 0)),
        ((("spa", "AC3 Latino"), ("eng", None), ("spa", "AC3 Castellano")), (2, 0, 1)),
        ((("spa", None), ("spa", None), ("eng", None)), (0, 1, 2)),
        (((None, None), (None, None)), (0, 1)),
        (((None, "English"), (None, "Castellano")), (1, 0)),
    ],
)
def test_audio_order_puts_castilian_first(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, tracks: tuple, expected: tuple
) -> None:
    _fake_probe(monkeypatch, *tracks)
    assert streaming.audio_order(str(_source(tmp_path)), 1) == expected


def test_playback_uses_the_castilian_track(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _fake_probe(monkeypatch, ("eng", None), ("spa", None))
    source = _source(tmp_path)
    assert _audio_maps(streaming._transcode_command(source)) == ["0:a:1"]
    assert _audio_maps(hls._hls_command(source, tmp_path)) == ["0:a:1"]


def test_conversion_keeps_every_track_castilian_first(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _fake_probe(monkeypatch, ("eng", None), ("spa", None))
    source = _source(tmp_path)
    cmd = converter._convert_command(source, tmp_path / "out.mp4.part")
    assert _audio_maps(cmd) == ["0:a:1", "0:a:0"]
    assert cmd[cmd.index("-disposition:a:0") + 1] == "default"
    assert cmd[cmd.index("-disposition:a") + 1] == "0"


def test_conversion_keeps_all_tracks_when_the_probe_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _fake_probe(monkeypatch)
    cmd = converter._convert_command(_source(tmp_path), tmp_path / "out.mp4.part")
    assert _audio_maps(cmd) == ["0:a"]


def test_cache_is_rebuilt_only_when_the_track_changes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = _source(tmp_path)
    _fake_probe(monkeypatch, ("spa", None), ("eng", None))
    unchanged = hls.cache_dir_for(source)
    assert unchanged.name == hls._cache_key(source)
    _fake_probe(monkeypatch, ("eng", None), ("spa", None))
    assert hls.cache_dir_for(source) != unchanged


def test_converting_removes_the_cache_of_the_original(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _fake_probe(monkeypatch, ("eng", None), ("spa", None))
    monkeypatch.setattr(hls.get_settings(), "hls_cache_dir", str(tmp_path / "cache"))
    source = _source(tmp_path)
    cache = hls.cache_dir_for(source)
    cache.mkdir(parents=True)
    converter._delete_source(source)
    assert not source.exists()
    assert not cache.exists()
