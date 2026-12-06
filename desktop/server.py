#!/usr/bin/env python3
"""COXVBN-OS Desktop Environment Server (zero external dependencies)."""
from __future__ import annotations

import argparse
import json
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from desktop.port_utils import (
    bind_http_server,
    build_service_ports,
    env_host,
    env_port,
    read_validated_json_post,
    send_security_headers,
    serve_logo_asset,
)

ROOTFS_DIR = REPO_ROOT / "system" / "rootfs"
UI_INDEX = Path(__file__).resolve().parent / "ui" / "index.html"
DEFAULT_SIDEBAR_FILE = REPO_ROOT / "out" / "sidebar_config.json"

ALLOWED_SIDEBAR_TYPES = {"window", "service", "command", "url"}
ALLOWED_SIDEBAR_ICONS = {
    "terminal", "folder", "cpu", "settings", "apps", "shield",
    "bolt", "globe", "wrench", "star",
}
ALLOWED_WINDOWS = {"win-term", "win-files", "win-tasks", "win-settings"}
ALLOWED_SERVICES = {"app_manager", "toolkit", "desktop"}


def default_sidebar_config() -> dict[str, Any]:
    return {
        "position": "left",
        "collapsed": False,
        "items": [
            {"id": "sb-term", "label": "EL0 终端", "type": "window", "target": "win-term", "icon": "terminal"},
            {"id": "sb-files", "label": "文件管理", "type": "window", "target": "win-files", "icon": "folder"},
            {"id": "sb-tasks", "label": "内核任务中心", "type": "window", "target": "win-tasks", "icon": "cpu"},
            {"id": "sb-settings", "label": "系统设置", "type": "window", "target": "win-settings", "icon": "settings"},
            {"id": "sb-apps", "label": "应用管理中心", "type": "service", "target": "app_manager", "icon": "apps"},
            {"id": "sb-toolkit", "label": "安全工具箱", "type": "service", "target": "toolkit", "icon": "shield"},
            {"id": "sb-uname", "label": "系统版本 (uname)", "type": "command", "target": "uname", "icon": "bolt"},
            {"id": "sb-ls-etc", "label": "查看 /etc", "type": "command", "target": "ls /etc", "icon": "wrench"},
        ],
    }


def validate_sidebar_config(data: dict[str, Any]) -> tuple[dict[str, Any] | None, str | None]:
    position = str(data.get("position", "left")).strip().lower()
    if position not in ("left", "right"):
        return None, "position must be 'left' or 'right'"
    collapsed = bool(data.get("collapsed", False))
    raw_items = data.get("items")
    if not isinstance(raw_items, list):
        return None, "items must be a list"
    if len(raw_items) > 32:
        return None, "sidebar supports at most 32 items"

    cleaned: list[dict[str, str]] = []
    seen_ids: set[str] = set()
    for idx, raw in enumerate(raw_items):
        if not isinstance(raw, dict):
            return None, f"item[{idx}] must be an object"
        label = str(raw.get("label", "")).strip()[:40]
        item_type = str(raw.get("type", "")).strip().lower()
        target = str(raw.get("target", "")).strip()[:256]
        icon = str(raw.get("icon", "star")).strip().lower()
        item_id = str(raw.get("id", f"sb-{idx + 1}")).strip()[:40] or f"sb-{idx + 1}"

        if not label:
            return None, f"item[{idx}].label is required"
        if item_type not in ALLOWED_SIDEBAR_TYPES:
            return None, f"item[{idx}].type must be one of {sorted(ALLOWED_SIDEBAR_TYPES)}"
        if not target:
            return None, f"item[{idx}].target is required"
        if icon not in ALLOWED_SIDEBAR_ICONS:
            icon = "star"

        if item_type == "window" and target not in ALLOWED_WINDOWS:
            return None, f"item[{idx}].target must be a valid window id"
        if item_type == "service" and target not in ALLOWED_SERVICES:
            return None, f"item[{idx}].target must be a valid service id"
        if item_type == "url":
            parsed = urlparse(target)
            if parsed.scheme not in ("http", "https") or not parsed.netloc:
                return None, f"item[{idx}].target must be an http:// or https:// URL"

        while item_id in seen_ids:
            item_id = f"{item_id}-{idx + 1}"
        seen_ids.add(item_id)
        cleaned.append({
            "id": item_id,
            "label": label,
            "type": item_type,
            "target": target,
            "icon": icon,
        })

    return {"position": position, "collapsed": collapsed, "items": cleaned}, None


class SidebarStore:
    def __init__(self, state_file: Path = DEFAULT_SIDEBAR_FILE) -> None:
        self.state_file = state_file

    def load(self) -> dict[str, Any]:
        if self.state_file.is_file():
            try:
                raw = json.loads(self.state_file.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    valid, err = validate_sidebar_config(raw)
                    if valid is not None and err is None:
                        return valid
            except (OSError, json.JSONDecodeError):
                pass
        return default_sidebar_config()

    def save(self, data: dict[str, Any]) -> tuple[dict[str, Any] | None, str | None]:
        valid, err = validate_sidebar_config(data)
        if err is not None or valid is None:
            return None, err
        self.state_file.parent.mkdir(parents=True, exist_ok=True)
        self.state_file.write_text(json.dumps(valid, ensure_ascii=False, indent=2), encoding="utf-8")
        return valid, None

    def reset(self) -> dict[str, Any]:
        cfg = default_sidebar_config()
        self.state_file.parent.mkdir(parents=True, exist_ok=True)
        self.state_file.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
        return cfg


def safe_rootfs_path(rel_path: str) -> Path | None:
    cleaned = rel_path.lstrip("/")
    target = (ROOTFS_DIR / cleaned).resolve()
    try:
        target.relative_to(ROOTFS_DIR.resolve())
    except ValueError:
        return None
    return target


def read_text_safe(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def collect_os_info(service_config: dict[str, Any] | None = None) -> dict[str, Any]:
    cfg = service_config or {}
    host = str(cfg.get("host", "127.0.0.1"))
    desktop_port = int(cfg.get("desktop_port", 8080))
    apps_port = int(cfg.get("apps_port", 8081))
    toolkit_port = int(cfg.get("toolkit_port", 8082))
    return {
        "os_release": read_text_safe(ROOTFS_DIR / "etc" / "os-release").strip(),
        "hostname": read_text_safe(ROOTFS_DIR / "etc" / "hostname").strip() or "coxvbn-os",
        "motd": read_text_safe(ROOTFS_DIR / "etc" / "motd").strip(),
        "fstab": read_text_safe(ROOTFS_DIR / "etc" / "fstab").strip(),
        "init_conf": read_text_safe(ROOTFS_DIR / "etc" / "init.conf").strip(),
        "kernel_built": (REPO_ROOT / "kernel" / "build" / "kernel.bin").is_file(),
        "subsystems": [
            {"name": "AArch64 Boot & MMU", "status": "verified", "detail": "4K paging, ASID, UXN, EL0 PTE guard"},
            {"name": "Process & Scheduler", "status": "verified", "detail": "fork, exec, clone, COW, preempt"},
            {"name": "M5 FDT Driver Registry", "status": "verified", "detail": "PL011, GICv2, virtio-blk via driver model"},
            {"name": "VFS & ext2 Storage", "status": "verified", "detail": "ramfs + virtio-blk ext2 rootfs"},
            {"name": "EL0 Userspace Shell", "status": "verified", "detail": "ls, cat, uname, info, help, exit"},
            {"name": "Desktop Compositor", "status": "active", "detail": f"Port {desktop_port}: Web window manager (landscape/portrait) + live rootfs"},
            {"name": "Multi-Platform App Manager", "status": "active", "detail": f"Port {apps_port}: Linux / Windows (.exe) / Android (.apk) apps"},
            {"name": "Security & Ops Toolkit", "status": "active", "detail": f"Port {toolkit_port}: Toolbridge whitelisted security/diagnostic tools"},
        ],
        "service_ports": build_service_ports(host, desktop_port, apps_port, toolkit_port),
    }


def list_rootfs_files() -> list[dict]:
    items: list[dict] = []
    if not ROOTFS_DIR.is_dir():
        return items
    for p in sorted(ROOTFS_DIR.rglob("*")):
        rel = "/" + p.relative_to(ROOTFS_DIR).as_posix()
        items.append({
            "path": rel,
            "is_dir": p.is_dir(),
            "size": 0 if p.is_dir() else p.stat().st_size,
        })
    return items


def run_shell_command(cmd_line: str) -> str:
    parts = cmd_line.strip().split()
    if not parts:
        return ""
    cmd = parts[0]
    arg = parts[1] if len(parts) > 1 else ""

    if cmd in ("help", "h"):
        return "COXVBN-OS shell: ls [dir] | cat <file> | uname | info | motd | help | clear"
    if cmd in ("uname", "u"):
        return "COXVBN-OS 1.0 aarch64 COXVBN-Kernel"
    if cmd in ("info", "i"):
        return read_text_safe(ROOTFS_DIR / "etc" / "os-release").strip() or "no /etc/os-release"
    if cmd == "motd":
        return read_text_safe(ROOTFS_DIR / "etc" / "motd").strip() or "no /etc/motd"
    if cmd in ("ls", "l"):
        target = safe_rootfs_path(arg or "/")
        if not target or not target.is_dir():
            return f"ls: cannot access '{arg or '/'}': No such directory"
        names = sorted(p.name + ("/" if p.is_dir() else "") for p in target.iterdir())
        return "  ".join(names)
    if cmd in ("cat", "c"):
        target = safe_rootfs_path(arg or "/hello.txt")
        if not target or not target.is_file():
            return f"cat: {arg or '/hello.txt'}: No such file"
        return read_text_safe(target).rstrip("\n")
    return f"sh: unknown command: {cmd} (try 'help')"


def make_desktop_handler(
    service_config: dict[str, Any] | None = None,
    sidebar_store: SidebarStore | None = None,
) -> type[BaseHTTPRequestHandler]:
    cfg = service_config if service_config is not None else {
        "host": "127.0.0.1",
        "desktop_port": 8080,
        "apps_port": 8081,
        "toolkit_port": 8082,
    }
    sb_store = sidebar_store if sidebar_store is not None else SidebarStore()

    class _DesktopHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:
            return

        def _send_json(self, payload: object, status: int = HTTPStatus.OK) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            send_security_headers(self, is_api=True)
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            if serve_logo_asset(self, parsed.path):
                return
            if parsed.path in ("/", "/index.html"):
                html = UI_INDEX.read_bytes()
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(html)))
                send_security_headers(self, is_api=False)
                self.end_headers()
                self.wfile.write(html)
                return
            if parsed.path == "/api/os-info":
                self._send_json(collect_os_info(cfg))
                return
            if parsed.path == "/api/services":
                self._send_json({"services": collect_os_info(cfg)["service_ports"]})
                return
            if parsed.path == "/api/sidebar":
                self._send_json(sb_store.load())
                return
            if parsed.path == "/api/rootfs":
                qs = parse_qs(parsed.query)
                if "path" in qs:
                    target = safe_rootfs_path(qs["path"][0])
                    if not target or not target.is_file():
                        self._send_json({"error": "file not found"}, HTTPStatus.NOT_FOUND)
                        return
                    self._send_json({"path": qs["path"][0], "content": read_text_safe(target)})
                    return
                self._send_json({"files": list_rootfs_files()})
                return
            self._send_json({"error": "not found"}, HTTPStatus.NOT_FOUND)

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path == "/api/shell":
                err_status, data, err_payload = read_validated_json_post(self, max_bytes=4096)
                if err_status is not None or data is None:
                    self._send_json(err_payload or {"error": "bad request"}, err_status or HTTPStatus.BAD_REQUEST)
                    return
                output = run_shell_command(str(data.get("cmd", "")))
                self._send_json({"output": output})
                return
            if parsed.path == "/api/sidebar":
                err_status, data, err_payload = read_validated_json_post(self, max_bytes=32768)
                if err_status is not None or data is None:
                    self._send_json(err_payload or {"error": "bad request"}, err_status or HTTPStatus.BAD_REQUEST)
                    return
                saved, err = sb_store.save(data)
                if err is not None or saved is None:
                    self._send_json({"error": err or "invalid sidebar config"}, HTTPStatus.BAD_REQUEST)
                    return
                self._send_json(saved)
                return
            if parsed.path == "/api/sidebar/reset":
                err_status, _, err_payload = read_validated_json_post(self, max_bytes=1024)
                if err_status is not None:
                    self._send_json(err_payload or {"error": "bad request"}, err_status)
                    return
                self._send_json(sb_store.reset())
                return
            self._send_json({"error": "not found"}, HTTPStatus.NOT_FOUND)

    return _DesktopHandler


DesktopHandler = make_desktop_handler()


def main() -> int:
    parser = argparse.ArgumentParser(description="Run COXVBN-OS Desktop Environment")
    parser.add_argument("--host", default=env_host(), help="bind host (default: $COXVBN_HOST or 127.0.0.1)")
    parser.add_argument("--port", type=int, default=env_port("COXVBN_DESKTOP_PORT", 8080), help="bind port (default: 8080)")
    parser.add_argument("--apps-port", type=int, default=env_port("COXVBN_APPS_PORT", 8081), help="peer App Manager port")
    parser.add_argument("--toolkit-port", type=int, default=env_port("COXVBN_TOOLKIT_PORT", 8082), help="peer Toolkit port")
    parser.add_argument("--strict-port", action="store_true", help="fail instead of auto-selecting a free port if occupied")
    args = parser.parse_args()

    cfg: dict[str, Any] = {
        "host": args.host,
        "desktop_port": args.port,
        "apps_port": args.apps_port,
        "toolkit_port": args.toolkit_port,
    }
    server, actual_port, fell_back = bind_http_server(
        args.host,
        args.port,
        make_desktop_handler(cfg),
        auto_fallback=not args.strict_port,
    )
    cfg["desktop_port"] = actual_port
    if fell_back:
        print(f"[WARN] Desktop port {args.port} is occupied; automatically bound to {actual_port}")
    print(f"COXVBN-OS Desktop running at http://{args.host}:{actual_port}/")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
