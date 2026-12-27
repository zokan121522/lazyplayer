"""A Chromecast fetches the video from another origin: only playback routes allow it."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

RECEIVER = {"Origin": "https://www.gstatic.com"}


@pytest.mark.parametrize(
    "path",
    [
        "/api/movies/1/stream",
        "/api/movies/1/stream/hls/index.m3u8",
        "/api/episodes/2/stream/hls/seg_00001.m4s",
    ],
)
def test_playback_routes_allow_the_tv(client: TestClient, path: str) -> None:
    preflight = client.options(
        path,
        headers={
            **RECEIVER,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "range",
        },
    )
    assert preflight.status_code == 204
    assert preflight.headers["access-control-allow-origin"] == "*"
    assert "range" in preflight.headers["access-control-allow-headers"].lower()

    # Without a session it is still rejected, but the TV may read the answer.
    response = client.get(path, headers=RECEIVER)
    assert response.status_code == 401
    assert response.headers["access-control-allow-origin"] == "*"
    assert "access-control-allow-credentials" not in response.headers


@pytest.mark.parametrize("path", ["/api/movies", "/api/torrents", "/api/movies/1/streamx"])
def test_other_routes_stay_closed(client: TestClient, path: str) -> None:
    response = client.get(path, headers=RECEIVER)
    assert "access-control-allow-origin" not in response.headers
