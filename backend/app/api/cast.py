"""Cast discovery endpoints — expose the LAN address used to build
Chromecast-friendly stream URLs (never localhost)."""

from __future__ import annotations

import socket

from fastapi import APIRouter

from app.core.config import get_settings

router = APIRouter(prefix="/cast", tags=["cast"])


def _detect_lan_ip() -> str:
    """Best-effort LAN IP of this host via a UDP socket (no packets sent).

    Falls back to the configured ``LAN_IP`` env var when the interface
    detection yields nothing usable (e.g. inside a container).
    """
    settings = get_settings()
    if settings.lan_ip:
        return settings.lan_ip
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        # connect() to a non-routable address selects the default route
        # interface without sending any data.
        sock.connect(("10.255.255.255", 1))
        ip = sock.getsockname()[0]
    except OSError:
        ip = ""
    finally:
        sock.close()
    return ip


@router.get("/host")
def cast_host() -> dict:
    """LAN address clients should use when building stream URLs for network
    playback (Chromecast, etc.).

    ``base_url`` is ``http://{lan_ip}:{port}`` — never localhost, which a
    Chromecast on the same network cannot resolve. Stream routes are exposed
    as ``{base_url}/api/movies/{id}/stream/hls/index.m3u8?token=...``.
    """
    ip = _detect_lan_ip()
    settings = get_settings()
    return {
        "ip": ip,
        "port": settings.cast_public_port,
        "base_url": f"http://{ip}:{settings.cast_public_port}" if ip else "",
    }
