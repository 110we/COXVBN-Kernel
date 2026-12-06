"""Shared HTTP port binding helpers with automatic fallback when a port is occupied."""
from __future__ import annotations

import errno
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any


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
