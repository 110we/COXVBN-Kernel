#!/usr/bin/env python3
"""COXVBN-OS Toolbridge Security & Ops Toolkit Service (Port 8082, zero external deps).

Provides whitelisted discovery, package-manager installation/removal, and audit
logging for authorized security testing, diagnostics, and binary analysis tools.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from desktop.app_manager import detect_package_manager
from desktop.port_utils import bind_http_server, build_service_ports, env_host, env_port
from toolbridge.catalog import TOOL_BY_ID, TOOL_CATALOG, TOOL_CATEGORIES

UI_TOOLKIT = Path(__file__).resolve().parent / "ui" / "index.html"
DEFAULT_STATE_FILE = REPO_ROOT / "out" / "toolkit_state.json"


class ToolkitStore:
    """Whitelisted security & ops toolkit registry + detector + audit log."""

    def __init__(self, state_file: Path = DEFAULT_STATE_FILE) -> None:
        self.state_file = state_file
        self.state = self._load_state()

    def _load_state(self) -> dict[str, Any]:
        if self.state_file.is_file():
            try:
                data = json.loads(self.state_file.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    data.setdefault("installed_ids", [])
                    data.setdefault("audit", [])
                    return data
            except (OSError, json.JSONDecodeError):
                pass
        return {"installed_ids": [], "audit": []}

    def _save_state(self) -> None:
        self.state_file.parent.mkdir(parents=True, exist_ok=True)
        self.state_file.write_text(
            json.dumps(self.state, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def _audit(self, action: str, tool_id: str, status: str, detail: str) -> None:
        self.state["audit"].append({
            "timestamp": int(time.time()),
            "action": action,
            "tool_id": tool_id,
            "status": status,
            "detail": detail,
        })
        self.state["audit"] = self.state["audit"][-200:]
        self._save_state()

    def list_tools(
        self,
        category_filter: str | None = None,
        query: str | None = None,
        installed_only: bool = False,
    ) -> list[dict[str, Any]]:
        pm = detect_package_manager()
        recorded = set(self.state.get("installed_ids", []))
        results: list[dict[str, Any]] = []

        for item in TOOL_CATALOG:
            found_path = shutil.which(item["binary"])
            installed = bool(found_path) or (item["id"] in recorded)
            pkg_name = item["packages"].get(pm["key"]) if pm["key"] else None
            install_cmd = (pm["install_prefix"] + [pkg_name]) if (pkg_name and pm["install_prefix"]) else []

            enriched = {
                "id": item["id"],
                "name": item["name"],
                "category": item["category"],
                "category_label": TOOL_CATEGORIES.get(item["category"], item["category"]),
                "binary": item["binary"],
                "description": item["description"],
                "installed": installed,
                "status": "installed" if installed else ("available" if pkg_name else "unsupported_pm"),
                "detected_path": found_path,
                "package_name": pkg_name,
                "install_command": install_cmd,
            }

            if category_filter and enriched["category"] != category_filter:
                continue
            if installed_only and not enriched["installed"]:
                continue
            if query:
                q = query.lower()
                hay = f"{enriched['id']} {enriched['name']} {enriched['description']} {enriched['category']}".lower()
                if q not in hay:
                    continue
            results.append(enriched)
        return results

    def category_summary(self) -> list[dict[str, Any]]:
        tools = self.list_tools()
        summary: list[dict[str, Any]] = []
        for cat_id, label in TOOL_CATEGORIES.items():
            in_cat = [t for t in tools if t["category"] == cat_id]
            summary.append({
                "id": cat_id,
                "label": label,
                "total": len(in_cat),
                "installed": sum(1 for t in in_cat if t["installed"]),
            })
        return summary

    def install_tool(
        self,
        tool_id: str,
        authorized: bool = False,
        execute: bool = False,
    ) -> tuple[int, dict[str, Any]]:
        if not authorized:
            self._audit("install_denied", tool_id, "denied", "missing authorization acknowledgement")
            return HTTPStatus.FORBIDDEN, {
                "error": "安装安全评估与渗透测试工具前，必须显式传入 authorized=true 确认仅用于合法授权环境",
                "tool_id": tool_id,
            }
        if tool_id not in TOOL_BY_ID:
            return HTTPStatus.NOT_FOUND, {"error": f"unknown or non-whitelisted tool id: {tool_id}"}

        item = TOOL_BY_ID[tool_id]
        pm = detect_package_manager()
        pkg_name = item["packages"].get(pm["key"]) if pm["key"] else None
        if not pm["key"] or not pkg_name:
            return HTTPStatus.BAD_REQUEST, {
                "error": "当前包管理器未收录该工具的自动安装映射",
                "tool_id": tool_id,
                "detected_package_manager": pm["binary"],
                "supported_packages": item["packages"],
            }

        cmd = pm["install_prefix"] + [pkg_name]
        if not execute:
            self._audit("install_plan", tool_id, "dry_run", " ".join(cmd))
            return HTTPStatus.OK, {
                "tool_id": tool_id,
                "mode": "dry_run",
                "package_manager": pm["binary"],
                "command": cmd,
                "message": "已生成白名单安装计划；传入 execute=true 可直接执行安装",
            }

        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=240, check=False)
        except (OSError, subprocess.SubprocessError) as exc:
            self._audit("install", tool_id, "error", str(exc))
            return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc), "command": cmd}

        ok = proc.returncode == 0
        if ok and tool_id not in self.state["installed_ids"]:
            self.state["installed_ids"].append(tool_id)
        self._audit("install", tool_id, "ok" if ok else "failed", f"rc={proc.returncode}")
        return (HTTPStatus.OK if ok else HTTPStatus.BAD_GATEWAY), {
            "tool_id": tool_id,
            "mode": "execute",
            "command": cmd,
            "returncode": proc.returncode,
            "stdout": proc.stdout[-4000:],
            "stderr": proc.stderr[-4000:],
        }

    def uninstall_tool(self, tool_id: str, execute: bool = False) -> tuple[int, dict[str, Any]]:
        if tool_id not in TOOL_BY_ID:
            return HTTPStatus.NOT_FOUND, {"error": f"unknown tool id: {tool_id}"}
        item = TOOL_BY_ID[tool_id]
        pm = detect_package_manager()
        pkg_name = item["packages"].get(pm["key"]) if pm["key"] else None
        if not pm["key"] or not pkg_name:
            return HTTPStatus.BAD_REQUEST, {"error": "当前包管理器不支持自动卸载该工具"}

        cmd = pm["remove_prefix"] + [pkg_name]
        if not execute:
            self._audit("uninstall_plan", tool_id, "dry_run", " ".join(cmd))
            return HTTPStatus.OK, {"tool_id": tool_id, "mode": "dry_run", "command": cmd}

        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180, check=False)
        except (OSError, subprocess.SubprocessError) as exc:
            self._audit("uninstall", tool_id, "error", str(exc))
            return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc), "command": cmd}

        ok = proc.returncode == 0
        if ok and tool_id in self.state["installed_ids"]:
            self.state["installed_ids"].remove(tool_id)
        self._audit("uninstall", tool_id, "ok" if ok else "failed", f"rc={proc.returncode}")
        return (HTTPStatus.OK if ok else HTTPStatus.BAD_GATEWAY), {
            "tool_id": tool_id,
            "mode": "execute",
            "command": cmd,
            "returncode": proc.returncode,
            "stdout": proc.stdout[-4000:],
            "stderr": proc.stderr[-4000:],
        }


def make_toolkit_handler(
    store: ToolkitStore,
    service_config: dict[str, Any] | None = None,
) -> type[BaseHTTPRequestHandler]:
    cfg = service_config if service_config is not None else {
        "host": "127.0.0.1",
        "desktop_port": 8080,
        "apps_port": 8081,
        "toolkit_port": 8082,
    }

    def _services_list() -> list[dict[str, Any]]:
        return build_service_ports(
            str(cfg.get("host", "127.0.0.1")),
            int(cfg.get("desktop_port", 8080)),
            int(cfg.get("apps_port", 8081)),
            int(cfg.get("toolkit_port", 8082)),
        )

    class ToolkitHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:
            return

        def _send_json(self, payload: object, status: int = HTTPStatus.OK) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _read_json(self) -> dict[str, Any] | None:
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                return None
            if length < 0:
                return None
            raw = self.rfile.read(min(length, 65536))
            try:
                data = json.loads(raw.decode("utf-8") or "{}")
            except json.JSONDecodeError:
                return None
            return data if isinstance(data, dict) else None

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            qs = parse_qs(parsed.query)

            if parsed.path in ("/", "/index.html"):
                html = UI_TOOLKIT.read_bytes()
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(html)))
                self.end_headers()
                self.wfile.write(html)
                return

            if parsed.path == "/api/health":
                tools = store.list_tools()
                self._send_json({
                    "service": "coxvbn-security-toolkit",
                    "status": "ok",
                    "port": int(cfg.get("toolkit_port", 8082)),
                    "services": _services_list(),
                    "package_manager": detect_package_manager(),
                    "total_tools": len(tools),
                    "installed_tools": sum(1 for t in tools if t["installed"]),
                })
                return

            if parsed.path == "/api/services":
                self._send_json({"services": _services_list()})
                return

            if parsed.path == "/api/tools/categories":
                self._send_json({"categories": store.category_summary()})
                return

            if parsed.path == "/api/tools":
                tools = store.list_tools(
                    category_filter=qs.get("category", [None])[0],
                    query=qs.get("q", [None])[0],
                    installed_only=qs.get("installed", ["0"])[0] in ("1", "true"),
                )
                self._send_json({"tools": tools, "categories": store.category_summary()})
                return

            if parsed.path == "/api/tools/installed":
                self._send_json({"tools": store.list_tools(installed_only=True)})
                return

            if parsed.path == "/api/audit":
                self._send_json({"audit": store.state.get("audit", [])})
                return

            self._send_json({"error": "not found"}, HTTPStatus.NOT_FOUND)

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            data = self._read_json()
            if data is None:
                self._send_json({"error": "invalid json"}, HTTPStatus.BAD_REQUEST)
                return

            if parsed.path == "/api/tools/install":
                status, payload = store.install_tool(
                    tool_id=str(data.get("id", "")).strip(),
                    authorized=bool(data.get("authorized", False)),
                    execute=bool(data.get("execute", False)),
                )
                self._send_json(payload, status)
                return

            if parsed.path == "/api/tools/uninstall":
                status, payload = store.uninstall_tool(
                    tool_id=str(data.get("id", "")).strip(),
                    execute=bool(data.get("execute", False)),
                )
                self._send_json(payload, status)
                return

            self._send_json({"error": "not found"}, HTTPStatus.NOT_FOUND)

    return ToolkitHandler


def main() -> int:
    parser = argparse.ArgumentParser(description="Run COXVBN-OS Security & Ops Toolkit Service")
    parser.add_argument("--host", default=env_host(), help="bind host (default: $COXVBN_HOST or 127.0.0.1)")
    parser.add_argument("--port", type=int, default=env_port("COXVBN_TOOLKIT_PORT", 8082), help="bind port (default: 8082)")
    parser.add_argument("--desktop-port", type=int, default=env_port("COXVBN_DESKTOP_PORT", 8080), help="peer Desktop port")
    parser.add_argument("--apps-port", type=int, default=env_port("COXVBN_APPS_PORT", 8081), help="peer App Manager port")
    parser.add_argument("--strict-port", action="store_true", help="fail instead of auto-selecting a free port if occupied")
    parser.add_argument("--state", default=str(DEFAULT_STATE_FILE), help="path to persistent state JSON")
    args = parser.parse_args()

    cfg: dict[str, Any] = {
        "host": args.host,
        "desktop_port": args.desktop_port,
        "apps_port": args.apps_port,
        "toolkit_port": args.port,
    }
    store = ToolkitStore(Path(args.state))
    server, actual_port, fell_back = bind_http_server(
        args.host,
        args.port,
        make_toolkit_handler(store, cfg),
        auto_fallback=not args.strict_port,
    )
    cfg["toolkit_port"] = actual_port
    if fell_back:
        print(f"[WARN] Security Toolkit port {args.port} is occupied; automatically bound to {actual_port}")
    print(f"COXVBN-OS Security & Ops Toolkit running at http://{args.host}:{actual_port}/")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
