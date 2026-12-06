#!/usr/bin/env python3
"""COXVBN-OS Desktop Environment Server (zero external dependencies)."""
from __future__ import annotations

import argparse
import json
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

REPO_ROOT = Path(__file__).resolve().parents[1]
ROOTFS_DIR = REPO_ROOT / "system" / "rootfs"
UI_INDEX = Path(__file__).resolve().parent / "ui" / "index.html"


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


def collect_os_info() -> dict:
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
            {"name": "Desktop Compositor", "status": "active", "detail": "Port 8080: Web window manager + live rootfs"},
            {"name": "Multi-Platform App Manager", "status": "active", "detail": "Port 8081: Linux / Windows (.exe) / Android (.apk) apps"},
            {"name": "Security & Ops Toolkit", "status": "active", "detail": "Port 8082: Toolbridge whitelisted security/diagnostic tools"},
        ],
        "service_ports": [
            {"name": "Desktop", "port": 8080, "url": "http://127.0.0.1:8080/"},
            {"name": "App Manager", "port": 8081, "url": "http://127.0.0.1:8081/"},
            {"name": "Security Toolkit", "port": 8082, "url": "http://127.0.0.1:8082/"},
        ],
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


class DesktopHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        return

    def _send_json(self, payload: object, status: int = HTTPStatus.OK) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path in ("/", "/index.html"):
            html = UI_INDEX.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html)))
            self.end_headers()
            self.wfile.write(html)
            return
        if parsed.path == "/api/os-info":
            self._send_json(collect_os_info())
            return
        if parsed.path == "/api/services":
            self._send_json({"services": collect_os_info()["service_ports"]})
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
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                self._send_json({"error": "invalid content-length"}, HTTPStatus.BAD_REQUEST)
                return
            raw = self.rfile.read(max(0, min(length, 4096)))
            try:
                data = json.loads(raw.decode("utf-8") or "{}")
            except json.JSONDecodeError:
                self._send_json({"error": "invalid json"}, HTTPStatus.BAD_REQUEST)
                return
            output = run_shell_command(str(data.get("cmd", "")))
            self._send_json({"output": output})
            return
        self._send_json({"error": "not found"}, HTTPStatus.NOT_FOUND)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run COXVBN-OS Desktop Environment")
    parser.add_argument("--host", default="127.0.0.1", help="bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8080, help="bind port (default: 8080)")
    args = parser.parse_args()
    server = ThreadingHTTPServer((args.host, args.port), DesktopHandler)
    print(f"COXVBN-OS Desktop running at http://{args.host}:{args.port}/")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
