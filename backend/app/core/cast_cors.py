"""CORS for the playback routes only, so a Chromecast can fetch the video.

The receiver runs on its own origin. The routes still require the session token,
and no credentials (cookies) are ever allowed for foreign origins.
"""

from __future__ import annotations

import re

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

_PLAYBACK = re.compile(r"^/api/(movies|episodes)/\d+/stream(/hls/[^/]+)?$")


class CastCorsMiddleware:
    def __init__(self, app: ASGIApp, own_origins: list[str]) -> None:
        self.app = app
        self.own_origins = set(own_origins)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        origin = Headers(scope=scope).get("origin") if scope["type"] == "http" else None
        # The app's own pages keep the normal CORS rules.
        if not origin or origin in self.own_origins or not _PLAYBACK.match(scope["path"]):
            await self.app(scope, receive, send)
            return

        if scope["method"] == "OPTIONS":
            preflight = Response(
                status_code=204,
                headers={
                    "Access-Control-Allow-Origin": "*",
                    "Access-Control-Allow-Methods": "GET, HEAD",
                    "Access-Control-Allow-Headers": "Range, Content-Type",
                },
            )
            await preflight(scope, receive, send)
            return

        async def send_allowed(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["Access-Control-Allow-Origin"] = "*"
                headers["Access-Control-Expose-Headers"] = "Content-Range, Content-Length"
                del headers["Access-Control-Allow-Credentials"]
            await send(message)

        await self.app(scope, receive, send_allowed)
