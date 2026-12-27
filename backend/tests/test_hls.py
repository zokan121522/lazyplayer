"""Tests for the HLS cache (hls.py): manifest readiness, background
generation, segment safety and playlist rendering.

ffprobe/ffmpeg are mocked away so the tests stay deterministic and fast.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from app.core import hls


class _FakeSettings:
    def __init__(self, cache_dir: str) -> None:
        self.hls_cache_dir = cache_dir


@pytest.fixture(autouse=True)
def _isolate_cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Point the cache at a temp dir and never leak generation state."""
    monkeypatch.setattr(hls, "get_settings", lambda: _FakeSettings(str(tmp_path)))
    monkeypatch.setattr(hls, "_GENERATING", set())


def _fake_source(tmp_path: Path, name: str = "clip.mkv") -> Path:
    path = tmp_path / name
    path.write_bytes(b"fake-video-bytes")
    return path


def _publish_manifest(source: Path) -> Path:
    """Simulate a completed generation: manifest at/after the source mtime."""
    manifest = hls.manifest_path_for(source)
    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_text("#EXTM3U\n#EXT-X-ENDLIST\n")
    src_mtime = int(source.stat().st_mtime)
    os.utime(manifest, (src_mtime, src_mtime))
    return manifest


def test_cache_dir_for_is_hashed_and_stable(tmp_path: Path) -> None:
    source = _fake_source(tmp_path)

    first = hls.cache_dir_for(source)
    second = hls.cache_dir_for(source)

    assert first == second
    assert str(tmp_path) in str(first)
    assert len(first.name) == 16


def test_manifest_is_ready_false_when_missing(tmp_path: Path) -> None:
    source = _fake_source(tmp_path)

    assert hls.manifest_is_ready(source) is False


def test_manifest_is_ready_true_when_published(tmp_path: Path) -> None:
    source = _fake_source(tmp_path)
    _publish_manifest(source)

    assert hls.manifest_is_ready(source) is True


def test_ensure_returns_manifest_when_ready(tmp_path: Path) -> None:
    source = _fake_source(tmp_path)
    manifest = _publish_manifest(source)

    assert hls.ensure_hls_manifest(source) == manifest


def test_ensure_starts_generation_and_returns_none_when_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = _fake_source(tmp_path)
    started: list[tuple[object, tuple]] = []

    class _FakeThread:
        def __init__(self, target: object, args: tuple, **_: object) -> None:
            self.target = target
            self.args = args

        def start(self) -> None:
            started.append((self.target, self.args))

    monkeypatch.setattr(hls.threading, "Thread", _FakeThread)

    assert hls.ensure_hls_manifest(source) is None
    assert hls.ensure_hls_manifest(source) is None  # second call: no duplicate
    assert len(started) == 1
    assert started[0][0] is hls._generate
    assert started[0][1] == (source,)


def test_hls_command_copies_video_when_browser_safe(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = _fake_source(tmp_path)
    out_dir = tmp_path / "out"
    monkeypatch.setattr(hls, "_needs_video_transcode", lambda _p, _m: False)

    cmd = hls._hls_command(source, out_dir)

    video_idx = cmd.index("-c:v")
    assert cmd[video_idx : video_idx + 2] == ["-c:v", "copy"]
    assert "libx264" not in cmd


def test_hls_command_encodes_video_when_legacy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = _fake_source(tmp_path)
    out_dir = tmp_path / "out"
    monkeypatch.setattr(hls, "_needs_video_transcode", lambda _p, _m: True)

    cmd = hls._hls_command(source, out_dir)

    video_idx = cmd.index("-c:v")
    assert cmd[video_idx : video_idx + 6] == [
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "23",
    ]


def test_hls_command_uses_vod_fmp4_playlist(tmp_path: Path) -> None:
    source = _fake_source(tmp_path)
    out_dir = tmp_path / "out"

    cmd = hls._hls_command(source, out_dir)

    assert "-f" in cmd and "hls" in cmd
    assert "-hls_playlist_type" in cmd and "vod" in cmd
    assert "-hls_segment_type" in cmd and "fmp4" in cmd
    assert "-c:a" in cmd and "aac" in cmd
    # Downmixed to stereo — AAC 5.1 plays silent in Safari/iPad.
    assert "-ac" in cmd and "2" in cmd
    assert str(out_dir / "index.m3u8") in cmd


def test_is_segment_name_allows_ffmpeg_outputs() -> None:
    assert hls.is_segment_name("seg_00000.m4s")
    assert hls.is_segment_name("seg_12345.m4s")
    assert hls.is_segment_name("init.mp4")


def test_is_segment_name_rejects_traversal() -> None:
    for bad in ("../index.m3u8", "..%2f..", "index.m3u8", "seg_x.m4s", "seg_000000.m4s"):
        assert hls.is_segment_name(bad) is False


def test_segment_path_resolves_only_safe_names(tmp_path: Path) -> None:
    source = _fake_source(tmp_path)

    good = hls.segment_path(source, "seg_00000.m4s")
    assert good is not None
    assert good.name == "seg_00000.m4s"

    assert hls.segment_path(source, "../index.m3u8") is None


def test_render_manifest_rewrites_uris_with_token(tmp_path: Path) -> None:
    source = _fake_source(tmp_path)
    manifest = _publish_manifest(source)
    manifest.write_text(
        "#EXTM3U\n"
        '#EXT-X-MAP:URI="init.mp4"\n'
        "#EXTINF:6.000000,\n"
        "seg_00000.m4s\n"
        "#EXTINF:6.000000,\n"
        "seg_00001.m4s\n"
        "#EXT-X-ENDLIST\n"
    )

    body = hls.render_manifest(
        manifest, "/api/movies/5/stream/hls", token="abc123"
    )

    assert '#EXT-X-MAP:URI="/api/movies/5/stream/hls/init.mp4?token=abc123"' in body
    assert "/api/movies/5/stream/hls/seg_00000.m4s?token=abc123" in body
    assert "/api/movies/5/stream/hls/seg_00001.m4s?token=abc123" in body
    assert "#EXTINF:6.000000," in body


def test_render_manifest_without_token_keeps_plain_urls(tmp_path: Path) -> None:
    source = _fake_source(tmp_path)
    manifest = _publish_manifest(source)
    manifest.write_text("#EXTM3U\n#EXTINF:6.000000,\nseg_00000.m4s\n")

    body = hls.render_manifest(manifest, "/api/episodes/9/stream/hls", None)

    assert "/api/episodes/9/stream/hls/seg_00000.m4s" in body
    assert "?token=" not in body


def test_generate_publishes_atomically_when_successful(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = _fake_source(tmp_path)
    # The fake subprocess below must not be hit by the codec probe.
    monkeypatch.setattr(hls, "_needs_video_transcode", lambda _p, _m: False)
    monkeypatch.setattr(hls, "preferred_audio", lambda _p: 0)

    def _fake_run(cmd: list[str], **_: object) -> object:
        out_dir = Path(cmd[-2]).parent
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "index.m3u8").write_text("#EXTM3U\n#EXT-X-ENDLIST\n")
        return type("Proc", (), {"returncode": 0})()

    monkeypatch.setattr(hls.subprocess, "run", _fake_run)

    hls._generate(source)

    assert hls.manifest_is_ready(source) is True
    # The temp dir must be gone (renamed away), no leftovers.
    assert not (hls.cache_dir_for(source).parent / f"{hls.cache_dir_for(source).name}.tmp").exists()


def test_generate_cleans_up_on_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = _fake_source(tmp_path)

    class _Proc:
        returncode = 1
        stderr = "boom"

    monkeypatch.setattr(hls.subprocess, "run", lambda *_a, **_k: _Proc())

    hls._generate(source)

    assert hls.manifest_is_ready(source) is False
    assert hls._GENERATING == set()
