#!/usr/bin/env python3
"""Launch all COXVBN-OS HTTP service ports concurrently:
  - 8080: Desktop Environment (Terminal, Files, Kernel Center, Settings)
  - 8081: Multi-Platform App Manager (Linux / Windows .exe / Android .apk / COXVBN)
  - 8082: Toolbridge Security & Ops Toolkit (Whitelisted security/diagnostic tools)
"""
from __future__ import annotations

import argparse
import sys
import threading
import time
from http.server import ThreadingHTTPServer
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from desktop.app_manager import AppManagerStore, make_app_manager_handler
from desktop.server import DesktopHandler
from toolbridge.toolkit_server import ToolkitStore, make_toolkit_handler


def main() -> int:
    parser = argparse.ArgumentParser(description="Start all COXVBN-OS service ports")
    parser.add_argument("--host", default="127.0.0.1", help="bind host (default: 127.0.0.1)")
    parser.add_argument("--desktop-port", type=int, default=8080, help="Desktop UI port (default: 8080)")
    parser.add_argument("--apps-port", type=int, default=8081, help="App Manager port (default: 8081)")
    parser.add_argument("--toolkit-port", type=int, default=8082, help="Security Toolkit port (default: 8082)")
    args = parser.parse_args()

    servers = [
        ("Desktop", args.desktop_port, ThreadingHTTPServer((args.host, args.desktop_port), DesktopHandler)),
        ("App Manager", args.apps_port, ThreadingHTTPServer((args.host, args.apps_port), make_app_manager_handler(AppManagerStore()))),
        ("Security Toolkit", args.toolkit_port, ThreadingHTTPServer((args.host, args.toolkit_port), make_toolkit_handler(ToolkitStore()))),
    ]

    threads: list[threading.Thread] = []
    for label, port, srv in servers:
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        threads.append(t)
        print(f"[COXVBN-OS] {label:16s} -> http://{args.host}:{port}/")

    try:
        while True:
            time.sleep(1.0)
    except KeyboardInterrupt:
        pass
    finally:
        for _, _, srv in servers:
            srv.shutdown()
            srv.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
