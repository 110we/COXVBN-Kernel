"""Shared HTTP port binding, security headers, CSRF protection, and logo asset helpers."""
from __future__ import annotations

import errno
import json
import os
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

LOGO_SVG_PATH = Path(__file__).resolve().parent / "ui" / "assets" / "coxvbn-logo.svg"
AVATAR_JPG_PATH = Path(__file__).resolve().parent / "ui" / "assets" / "avatar.jpg"
LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}


def env_port(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        val = int(raw)
        if 0 <= val <= 65535:
            return val
    except ValueError:
        pass
    return default


def env_host(default: str = "127.0.0.1") -> str:
    return os.environ.get("COXVBN_HOST", "").strip() or default


def send_security_headers(handler: BaseHTTPRequestHandler, *, is_api: bool = False) -> None:
    """Attach standard browser hardening headers to every HTTP response."""
    handler.send_header("X-Content-Type-Options", "nosniff")
    handler.send_header("X-Frame-Options", "DENY")
    handler.send_header("Referrer-Policy", "no-referrer")
    handler.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    if is_api:
        handler.send_header("Cache-Control", "no-store")


def serve_logo_asset(handler: BaseHTTPRequestHandler, path: str) -> bool:
    """Serve COXVBN-OS logo, favicon, and user avatar assets across all service ports."""
    if path in ("/favicon.ico", "/assets/coxvbn-logo.svg"):
        asset_path, content_type = LOGO_SVG_PATH, "image/svg+xml; charset=utf-8"
    elif path == "/assets/avatar.jpg":
        asset_path, content_type = AVATAR_JPG_PATH, "image/jpeg"
    else:
        return False
    if not asset_path.is_file():
        return False
    body = asset_path.read_bytes()
    handler.send_response(HTTPStatus.OK)
    handler.send_header("Content-Type", content_type)
    handler.send_header("Content-Length", str(len(body)))
    handler.send_header("Cache-Control", "public, max-age=3600")
    send_security_headers(handler, is_api=False)
    handler.end_headers()
    handler.wfile.write(body)
    return True


def _origin_allowed(origin_header: str, host_header: str) -> bool:
    parsed = urlparse(origin_header)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return False
    origin_host = parsed.hostname.lower()
    if origin_host in LOOPBACK_HOSTS:
        return True
    req_host = host_header.split(":")[0].strip("[]").lower()
    return bool(req_host and origin_host == req_host)


def read_validated_json_post(
    handler: BaseHTTPRequestHandler,
    *,
    max_bytes: int = 65536,
) -> tuple[int | None, dict[str, Any] | None, dict[str, Any] | None]:
    """Validate CSRF Origin, Content-Type, and Content-Length, then parse JSON object.

    Returns (None, data, None) on success, or (http_status, None, error_payload) on failure.
    """
    origin = handler.headers.get("Origin", "").strip()
    if origin and not _origin_allowed(origin, handler.headers.get("Host", "")):
        return HTTPStatus.FORBIDDEN, None, {"error": "cross-origin request denied"}

    content_type = handler.headers.get("Content-Type", "").split(";")[0].strip().lower()
    if content_type != "application/json":
        return HTTPStatus.UNSUPPORTED_MEDIA_TYPE, None, {"error": "Content-Type must be application/json"}

    try:
        length = int(handler.headers.get("Content-Length", "0"))
    except ValueError:
        return HTTPStatus.BAD_REQUEST, None, {"error": "invalid Content-Length"}
    if length < 0:
        return HTTPStatus.BAD_REQUEST, None, {"error": "negative Content-Length"}
    if length > max_bytes:
        return HTTPStatus.REQUEST_ENTITY_TOO_LARGE, None, {"error": f"payload exceeds {max_bytes} bytes"}

    raw = handler.rfile.read(length) if length > 0 else b"{}"
    try:
        data = json.loads(raw.decode("utf-8") or "{}")
    except (UnicodeDecodeError, json.JSONDecodeError):
        return HTTPStatus.BAD_REQUEST, None, {"error": "invalid json"}
    if not isinstance(data, dict):
        return HTTPStatus.BAD_REQUEST, None, {"error": "json body must be an object"}
    return None, data, None


def bind_http_server(
    host: str,
    preferred_port: int,
    handler_cls: type[BaseHTTPRequestHandler],
    *,
    auto_fallback: bool = True,
    exclude_ports: set[int] | None = None,
    max_tries: int = 100,
) -> tuple[ThreadingHTTPServer, int, bool]:
    """Bind a ThreadingHTTPServer, falling back to the next free port if occupied."""
    excluded = set(exclude_ports or ())

    def _try_bind(port: int) -> ThreadingHTTPServer:
        return ThreadingHTTPServer((host, port), handler_cls)

    if preferred_port == 0:
        srv = _try_bind(0)
        return srv, int(srv.server_address[1]), False

    if preferred_port not in excluded:
        try:
            srv = _try_bind(preferred_port)
            return srv, int(srv.server_address[1]), False
        except OSError as exc:
            if not auto_fallback or exc.errno not in (errno.EADDRINUSE, errno.EACCES):
                raise

    if not auto_fallback:
        raise OSError(errno.EADDRINUSE, f"Port {preferred_port} is unavailable or excluded")

    for offset in range(1, max_tries + 1):
        cand = preferred_port + offset
        if cand > 65535:
            break
        if cand in excluded:
            continue
        try:
            srv = _try_bind(cand)
            return srv, int(srv.server_address[1]), True
        except OSError as exc:
            if exc.errno not in (errno.EADDRINUSE, errno.EACCES):
                raise

    srv = _try_bind(0)
    return srv, int(srv.server_address[1]), True


def build_service_ports(
    host: str,
    desktop_port: int,
    apps_port: int,
    toolkit_port: int,
) -> list[dict[str, Any]]:
    display_host = "127.0.0.1" if host in ("0.0.0.0", "", "::") else host
    return [
        {"id": "desktop", "name": "Desktop", "port": desktop_port, "url": f"http://{display_host}:{desktop_port}/"},
        {"id": "app_manager", "name": "App Manager", "port": apps_port, "url": f"http://{display_host}:{apps_port}/"},
        {"id": "toolkit", "name": "Security Toolkit", "port": toolkit_port, "url": f"http://{display_host}:{toolkit_port}/"},
    ]
