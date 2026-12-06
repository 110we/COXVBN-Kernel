#!/usr/bin/env python3
"""Launch all COXVBN-OS HTTP service ports concurrently with automatic port fallback:
  - Desktop Environment (default 8080, env COXVBN_DESKTOP_PORT)
  - Multi-Platform App Manager (default 8081, env COXVBN_APPS_PORT)
  - Toolbridge Security & Ops Toolkit (default 8082, env COXVBN_TOOLKIT_PORT)

If any default port is occupied (e.g. nginx on 8080), the launcher automatically
binds the next free port and synchronizes live cross-service links across all 3 UIs.
"""
from __future__ import annotations

import argparse
import sys
import threading
import time
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from desktop.app_manager import AppManagerStore, make_app_manager_handler
from desktop.port_utils import bind_http_server, env_host, env_port
from desktop.server import make_desktop_handler
from toolbridge.toolkit_server import ToolkitStore, make_toolkit_handler


def main() -> int:
    parser = argparse.ArgumentParser(description="Start all COXVBN-OS service ports")
    parser.add_argument("--host", default=env_host(), help="bind host (default: $COXVBN_HOST or 127.0.0.1)")
    parser.add_argument("--desktop-port", type=int, default=env_port("COXVBN_DESKTOP_PORT", 8080), help="Desktop UI port (default: 8080)")
    parser.add_argument("--apps-port", type=int, default=env_port("COXVBN_APPS_PORT", 8081), help="App Manager port (default: 8081)")
    parser.add_argument("--toolkit-port", type=int, default=env_port("COXVBN_TOOLKIT_PORT", 8082), help="Security Toolkit port (default: 8082)")
    parser.add_argument("--strict-port", action="store_true", help="fail instead of auto-selecting a free port if occupied")
    args = parser.parse_args()

    service_cfg: dict[str, Any] = {
        "host": args.host,
        "desktop_port": args.desktop_port,
        "apps_port": args.apps_port,
        "toolkit_port": args.toolkit_port,
    }
    auto_fallback = not args.strict_port
    used: set[int] = set()

    desktop_srv, d_port, d_fb = bind_http_server(
        args.host, args.desktop_port, make_desktop_handler(service_cfg),
        auto_fallback=auto_fallback, exclude_ports=used,
    )
    used.add(d_port)
    service_cfg["desktop_port"] = d_port

    apps_srv, a_port, a_fb = bind_http_server(
        args.host, args.apps_port, make_app_manager_handler(AppManagerStore(), service_cfg),
        auto_fallback=auto_fallback, exclude_ports=used,
    )
    used.add(a_port)
    service_cfg["apps_port"] = a_port

    toolkit_srv, t_port, t_fb = bind_http_server(
        args.host, args.toolkit_port, make_toolkit_handler(ToolkitStore(), service_cfg),
        auto_fallback=auto_fallback, exclude_ports=used,
    )
    used.add(t_port)
    service_cfg["toolkit_port"] = t_port

    servers = [
        ("Desktop", args.desktop_port, d_port, d_fb, desktop_srv),
        ("App Manager", args.apps_port, a_port, a_fb, apps_srv),
        ("Security Toolkit", args.toolkit_port, t_port, t_fb, toolkit_srv),
    ]

    for label, req_port, act_port, fell_back, srv in servers:
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        if fell_back:
            print(f"[WARN] {label} port {req_port} is occupied; automatically bound to {act_port}")
        print(f"[COXVBN-OS] {label:16s} -> http://{args.host}:{act_port}/")

    try:
        while True:
            time.sleep(1.0)
    except KeyboardInterrupt:
        pass
    finally:
        for _, _, _, _, srv in servers:
            srv.shutdown()
            srv.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
