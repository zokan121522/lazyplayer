#!/usr/bin/env python3
"""Page to convert LazyPlayer videos to MP4. Runs on the Mac, not in Docker.

Listens on localhost and on the Tailscale address only, and answers only to
this Mac and the devices in DEVICES. The work itself runs inside the backend
container (app/tools/conversor.py).
"""

from __future__ import annotations

import json
import re
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

PORT = 8795
# Tailscale devices that may use the page: iPhone and iPad.
DEVICES = {"100.117.170.23", "100.96.92.68"}
CONTAINER = "lazyplayer-backend"
PROJECT = Path(__file__).resolve().parents[2]
PAGE = Path(__file__).with_name("page.html")

_start_lock = threading.Lock()


def media_path() -> Path:
    for line in (PROJECT / ".env").read_text(encoding="utf-8").splitlines():
        if line.startswith("MEDIA_PATH="):
            return Path(line.partition("=")[2].strip().strip("\"'"))
    raise RuntimeError("Falta MEDIA_PATH en .env")


def tailscale_ip() -> str | None:
    for command in ("tailscale", "/Applications/Tailscale.app/Contents/MacOS/Tailscale"):
        try:
            out = subprocess.run([command, "ip", "-4"], capture_output=True, text=True, timeout=10)
        except (OSError, subprocess.TimeoutExpired):
            continue
        ip = out.stdout.strip().splitlines()
        if out.returncode == 0 and ip:
            return ip[0]
    return None


def allowed_client(ip: str, own_ip: str | None) -> bool:
    return ip in {"127.0.0.1", own_ip} | DEVICES


def trusted_order(headers, own_ip: str | None) -> bool:
    """True when the order comes from our own page, not from another website."""
    hosts = {f"127.0.0.1:{PORT}", f"localhost:{PORT}", f"{own_ip}:{PORT}"}
    # Another site cannot send this header without a preflight we never answer,
    # and the Host check stops a foreign name pointed at this address.
    return headers.get("X-Conversor") == "1" and headers.get("Host") in hosts


def _docker(*args: str, timeout: int = 120) -> str:
    out = subprocess.run(
        ["docker", "exec", *args], capture_output=True, text=True, timeout=timeout
    )
    if out.returncode != 0:
        raise RuntimeError("LazyPlayer no está arrancado")
    return out.stdout


def read_state() -> dict:
    try:
        state = json.loads((media_path() / ".conversor" / "state.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"running": False, "items": []}
    state["running"] = state.get("finished") is None and time.time() - state.get("alive", 0) < 30
    state["now"] = time.time()
    state["stopping"] = (media_path() / ".conversor" / "stop").exists()
    return state


def library() -> list[dict]:
    return json.loads(_docker(CONTAINER, "python", "-m", "app.tools.conversor", "list"))


def start(items: list[str], delete_originals: bool) -> None:
    if not items or not all(re.fullmatch(r"[me]\d+", key) for key in items):
        raise ValueError("No has elegido nada")
    with _start_lock:
        if read_state()["running"]:
            raise ValueError("Ya hay una conversión en marcha")
        media = media_path()
        if not (media / "Peliculas").is_dir():
            raise RuntimeError("No encuentro el disco")
        work = media / ".conversor"
        work.mkdir(exist_ok=True)
        (work / "stop").unlink(missing_ok=True)
        (work / "job.json").write_text(
            json.dumps({"items": items, "delete_originals": delete_originals}), encoding="utf-8"
        )
        # Mark it as running at once, so a second tap cannot start another one.
        (work / "state.json").write_text(
            json.dumps({"items": [], "finished": None, "started": time.time(), "alive": time.time()}),
            encoding="utf-8",
        )
        out = subprocess.run(
            ["docker", "exec", "-d", CONTAINER, "python", "-m", "app.tools.conversor", "run"],
            capture_output=True, timeout=60,
        )
        if out.returncode != 0:
            (work / "state.json").unlink(missing_ok=True)
            raise RuntimeError("LazyPlayer no está arrancado")


class Handler(BaseHTTPRequestHandler):
    own_ip: str | None = None

    def log_message(self, *args) -> None:  # keep the log quiet
        pass

    def _send(self, status: int, body: bytes, kind: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        # Only LazyPlayer may show this page inside a frame.
        origins = ["http://localhost:3000", "http://127.0.0.1:3000"]
        if self.own_ip:
            origins.append(f"http://{self.own_ip}:3000")
        self.send_header("Content-Security-Policy", "frame-ancestors " + " ".join(origins))
        self.end_headers()
        self.wfile.write(body)

    def _json(self, data, status: int = 200) -> None:
        self._send(status, json.dumps(data).encode(), "application/json")

    def _gate(self) -> bool:
        if not allowed_client(self.client_address[0], self.own_ip):
            self._send(403, "No autorizado".encode(), "text/plain; charset=utf-8")
            return False
        return True

    def do_GET(self) -> None:
        if not self._gate():
            return
        url = urlsplit(self.path)
        try:
            if url.path == "/":
                self._send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
            elif url.path == "/api/library":
                self._json(library())
            elif url.path == "/api/state":
                self._json(read_state())
            elif url.path == "/art":
                root = (media_path() / "_Fichas").resolve()
                poster = (media_path() / parse_qs(url.query).get("f", [""])[0]).resolve()
                if poster.suffix == ".jpg" and poster.is_relative_to(root) and poster.is_file():
                    self._send(200, poster.read_bytes(), "image/jpeg")
                else:
                    self._send(404, b"", "text/plain")
            else:
                self._send(404, b"", "text/plain")
        except (RuntimeError, OSError, subprocess.TimeoutExpired) as exc:
            self._json({"error": str(exc)}, 503)

    def do_POST(self) -> None:
        if not self._gate():
            return
        if not trusted_order(self.headers, self.own_ip):
            self._json({"error": "Petición no válida"}, 403)
            return
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
            if self.path == "/api/start":
                start(list(body.get("items", [])), bool(body.get("delete_originals")))
            elif self.path == "/api/stop":
                (media_path() / ".conversor" / "stop").touch()
            else:
                self._json({"error": "No existe"}, 404)
                return
            self._json({"ok": True})
        except ValueError as exc:
            self._json({"error": str(exc)}, 409)
        except (RuntimeError, OSError, subprocess.TimeoutExpired) as exc:
            self._json({"error": str(exc)}, 503)


def _watch() -> None:
    """Keep the Mac awake while converting."""
    awake: subprocess.Popen | None = None
    while True:
        running = read_state()["running"]
        if running and awake is None:
            awake = subprocess.Popen(["caffeinate", "-i"])
        elif not running and awake is not None:
            awake.terminate()
            awake = None
        time.sleep(10)


def main() -> None:
    Handler.own_ip = tailscale_ip()
    addresses = ["127.0.0.1"] + ([Handler.own_ip] if Handler.own_ip else [])
    servers = [ThreadingHTTPServer((address, PORT), Handler) for address in addresses]
    for server in servers[1:]:
        threading.Thread(target=server.serve_forever, daemon=True).start()
    threading.Thread(target=_watch, daemon=True).start()
    servers[0].serve_forever()


if __name__ == "__main__":
    main()
