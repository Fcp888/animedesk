"""Localhost-only HTTP API + static UI server with CSRF token and Host validation."""

from __future__ import annotations

import hmac
import json
import mimetypes
import secrets as py_secrets
import urllib.parse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from .routes import handle_get, handle_post
from .storage import Store

STATIC_DIR = Path(__file__).resolve().parent / "static"
_CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; font-src 'self' data:; connect-src 'self'; "
    "frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
)
_MAX_BODY = 4 * 1024 * 1024


class AnimeDeskContext:
    def __init__(self, store: Store, static_dir: Path | None = None) -> None:
        self.store = store
        self.static_dir = (static_dir or STATIC_DIR).resolve()
        self.csrf_token = py_secrets.token_urlsafe(32)
        self.allowed_hosts: set[str] = set()


def _make_handler(ctx: AnimeDeskContext):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def _check_host(self) -> bool:
            host = (self.headers.get("Host") or "").strip().casefold()
            if ctx.allowed_hosts and host not in ctx.allowed_hosts:
                self._send_json({"error": "Invalid Host header"}, HTTPStatus.FORBIDDEN)
                return False
            return True

        def _check_csrf(self) -> bool:
            token = (self.headers.get("X-AnimeDesk-Token") or "").strip()
            if not token or not hmac.compare_digest(token, ctx.csrf_token):
                self._send_json({"error": "Missing or invalid CSRF token"}, HTTPStatus.FORBIDDEN)
                return False
            return True

        def _read_json(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length") or 0)
            if length < 0 or length > _MAX_BODY:
                raise ValueError("Request body too large")
            if length == 0:
                return {}
            raw = self.rfile.read(length)
            data = json.loads(raw.decode("utf-8"))
            if not isinstance(data, dict):
                raise ValueError("Expected JSON object")
            return data

        def _send_security_headers(self) -> None:
            self.send_header("Content-Security-Policy", _CSP)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Frame-Options", "DENY")

        def _send_json(self, payload: Any, status: int = HTTPStatus.OK) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self._send_security_headers()
            self.end_headers()
            self.wfile.write(body)

        def _serve_static(self, rel_path: str) -> None:
            clean = urllib.parse.unquote(rel_path).lstrip("/") or "index.html"
            candidate = (ctx.static_dir / clean).resolve()
            try:
                candidate.relative_to(ctx.static_dir)
            except ValueError:
                self._send_json({"error": "Not found"}, HTTPStatus.NOT_FOUND)
                return
            if not candidate.is_file():
                candidate = ctx.static_dir / "index.html"
            if not candidate.is_file():
                body = (
                    b"<!doctype html><meta charset=utf-8><title>AnimeDesk</title>"
                    b"<p>Frontend bundle not built. Run npm run build in web/.</p>"
                )
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self._send_security_headers()
                self.end_headers()
                self.wfile.write(body)
                return
            data = candidate.read_bytes()
            if candidate.name == "index.html":
                html = data.decode("utf-8").replace("__ANIMEDESK_CSRF__", ctx.csrf_token)
                data = html.encode("utf-8")
            ctype, _ = mimetypes.guess_type(str(candidate))
            suffix = "; charset=utf-8" if ctype and ctype.startswith(("text/", "application/javascript")) else ""
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", (ctype or "application/octet-stream") + suffix)
            self.send_header("Content-Length", str(len(data)))
            self._send_security_headers()
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:  # noqa: N802
            if not self._check_host():
                return
            parsed = urllib.parse.urlparse(self.path)
            if not parsed.path.startswith("/api/"):
                self._serve_static(parsed.path)
                return
            try:
                status, payload = handle_get(ctx, parsed.path, urllib.parse.parse_qs(parsed.query))
                self._send_json(payload, status)
            except Exception as exc:
                self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)

        def do_POST(self) -> None:  # noqa: N802
            if not self._check_host() or not self._check_csrf():
                return
            path = urllib.parse.urlparse(self.path).path
            try:
                status, payload = handle_post(ctx, path, self._read_json())
                self._send_json(payload, status)
            except Exception as exc:
                self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)

    return Handler


def create_server(
    store: Store,
    *,
    port: int = 0,
    static_dir: Path | None = None,
) -> tuple[ThreadingHTTPServer, AnimeDeskContext, str]:
    ctx = AnimeDeskContext(store, static_dir=static_dir)
    server = ThreadingHTTPServer(("127.0.0.1", port), _make_handler(ctx))
    actual_port = server.server_address[1]
    ctx.allowed_hosts = {f"127.0.0.1:{actual_port}", f"localhost:{actual_port}"}
    url = f"http://127.0.0.1:{actual_port}/"
    return server, ctx, url
