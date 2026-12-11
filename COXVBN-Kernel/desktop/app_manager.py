#!/usr/bin/env python3
"""COXVBN-OS Multi-Platform App Manager Service (Port 8081, zero external deps).

Manages catalog discovery, runtime detection, registration, installation, and
honest compatibility-layer launch planning for:
  - Linux native apps (ELF / CLI / AppImage / desktop packages)
  - Desktop Windows apps (.exe / .msi via wine / box64+wine / qemu-x86_64)
  - Android APK packages (.apk via waydroid / adb / rish / pm)
  - COXVBN built-in apps
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import shlex
import shutil
import subprocess
import sys
import time
import zipfile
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

UI_APPS = Path(__file__).resolve().parent / "ui" / "apps.html"
DEFAULT_STATE_FILE = REPO_ROOT / "out" / "app_manager_state.json"

PLATFORMS: dict[str, dict[str, str]] = {
    "linux": {
        "name": "Linux 应用",
        "description": "原生 Linux CLI、系统工具、开发套件、ELF 与 AppImage 应用",
    },
    "desktop-win": {
        "name": "电脑应用 (Windows)",
        "description": "Windows .exe / .msi 桌面应用，通过 Wine / Box64 兼容层桥接运行",
    },
    "android-apk": {
        "name": "安卓应用 (APK)",
        "description": "Android .apk 安装包，支持包结构与 ABI 解析并通过 Waydroid / ADB / Shizuku 桥接",
    },
    "coxvbn": {
        "name": "COXVBN 内置组件",
        "description": "COXVBN-OS 原生内置桌面组件、EL0 Shell 与系统服务",
    },
}

# Built-in curated catalog (package names strictly whitelisted per package manager).
APP_CATALOG: list[dict[str, Any]] = [
    # --- COXVBN Built-in ---
    {
        "id": "coxvbn-shell",
        "name": "COXVBN EL0 Shell",
        "platform": "coxvbn",
        "category": "system",
        "description": "COXVBN 裸机内核 EL0 交互式 Shell（ls/cat/uname/info/help）",
        "binary": "sh",
        "builtin": True,
        "packages": {},
    },
    {
        "id": "coxvbn-desktop",
        "name": "COXVBN Desktop Compositor",
        "platform": "coxvbn",
        "category": "desktop",
        "description": "COXVBN-OS 1.0 零依赖 Web 图形桌面（端口 8080）",
        "binary": "python3",
        "builtin": True,
        "packages": {},
    },
    {
        "id": "coxvbn-toolkit",
        "name": "COXVBN Security & Ops Toolkit",
        "platform": "coxvbn",
        "category": "security",
        "description": "COXVBN 工具桥安全评估与运维工具箱服务（端口 8082）",
        "binary": "python3",
        "builtin": True,
        "packages": {},
    },
    # --- Linux Apps ---
    {
        "id": "git",
        "name": "Git",
        "platform": "linux",
        "category": "dev",
        "description": "分布式版本控制系统",
        "binary": "git",
        "packages": {"apt": "git", "pkg": "git", "apk": "git", "pacman": "git", "brew": "git"},
    },
    {
        "id": "python3",
        "name": "Python 3",
        "platform": "linux",
        "category": "dev",
        "description": "Python 3 解释器与标准库运行环境",
        "binary": "python3",
        "packages": {"apt": "python3", "pkg": "python", "apk": "python3", "pacman": "python", "brew": "python"},
    },
    {
        "id": "nodejs",
        "name": "Node.js",
        "platform": "linux",
        "category": "dev",
        "description": "JavaScript 运行时与 npm 包管理",
        "binary": "node",
        "packages": {"apt": "nodejs", "pkg": "nodejs", "apk": "nodejs", "pacman": "nodejs", "brew": "node"},
    },
    {
        "id": "gcc",
        "name": "GCC / Clang 编译器",
        "platform": "linux",
        "category": "dev",
        "description": "C/C++ 本地或交叉编译工具链",
        "binary": "gcc",
        "packages": {"apt": "build-essential", "pkg": "clang", "apk": "build-base", "pacman": "base-devel"},
    },
    {
        "id": "qemu-aarch64",
        "name": "QEMU AArch64 虚拟机",
        "platform": "linux",
        "category": "system",
        "description": "用于启动和调试 COXVBN AArch64 裸机内核的虚拟机",
        "binary": "qemu-system-aarch64",
        "packages": {"apt": "qemu-system-arm", "pkg": "qemu-system-aarch64", "apk": "qemu-system-aarch64", "pacman": "qemu-system-aarch64", "brew": "qemu"},
    },
    {
        "id": "neovim",
        "name": "Neovim",
        "platform": "linux",
        "category": "editor",
        "description": "现代终端代码编辑器",
        "binary": "nvim",
        "packages": {"apt": "neovim", "pkg": "neovim", "apk": "neovim", "pacman": "neovim", "brew": "neovim"},
    },
    {
        "id": "vim",
        "name": "Vim",
        "platform": "linux",
        "category": "editor",
        "description": "经典终端文本编辑器",
        "binary": "vim",
        "packages": {"apt": "vim", "pkg": "vim", "apk": "vim", "pacman": "vim", "brew": "vim"},
    },
    {
        "id": "tmux",
        "name": "tmux",
        "platform": "linux",
        "category": "terminal",
        "description": "终端多路复用器与会话管理",
        "binary": "tmux",
        "packages": {"apt": "tmux", "pkg": "tmux", "apk": "tmux", "pacman": "tmux", "brew": "tmux"},
    },
    {
        "id": "htop",
        "name": "htop",
        "platform": "linux",
        "category": "system",
        "description": "交互式进程与系统资源监控器",
        "binary": "htop",
        "packages": {"apt": "htop", "pkg": "htop", "apk": "htop", "pacman": "htop", "brew": "htop"},
    },
    {
        "id": "jq",
        "name": "jq",
        "platform": "linux",
        "category": "utility",
        "description": "轻量级命令行 JSON 处理器",
        "binary": "jq",
        "packages": {"apt": "jq", "pkg": "jq", "apk": "jq", "pacman": "jq", "brew": "jq"},
    },
    {
        "id": "ripgrep",
        "name": "ripgrep (rg)",
        "platform": "linux",
        "category": "utility",
        "description": "高速代码与全文搜索工具",
        "binary": "rg",
        "packages": {"apt": "ripgrep", "pkg": "ripgrep", "apk": "ripgrep", "pacman": "ripgrep", "brew": "ripgrep"},
    },
    {
        "id": "sqlite3",
        "name": "SQLite 3",
        "platform": "linux",
        "category": "database",
        "description": "嵌入式关系数据库命令行工具",
        "binary": "sqlite3",
        "packages": {"apt": "sqlite3", "pkg": "sqlite", "apk": "sqlite", "pacman": "sqlite", "brew": "sqlite"},
    },
    {
        "id": "ffmpeg",
        "name": "FFmpeg",
        "platform": "linux",
        "category": "media",
        "description": "音视频转码、处理与流媒体工具套件",
        "binary": "ffmpeg",
        "packages": {"apt": "ffmpeg", "pkg": "ffmpeg", "apk": "ffmpeg", "pacman": "ffmpeg", "brew": "ffmpeg"},
    },
    {
        "id": "firefox",
        "name": "Firefox 浏览器",
        "platform": "linux",
        "category": "desktop",
        "description": "开源 Linux 桌面网页浏览器（需图形环境/X11/Wayland）",
        "binary": "firefox",
        "packages": {"apt": "firefox", "apk": "firefox", "pacman": "firefox"},
    },
    # --- Desktop / Windows Apps (via Wine / Box64 compatibility layer) ---
    {
        "id": "wine-runtime",
        "name": "Wine 兼容层",
        "platform": "desktop-win",
        "category": "runtime",
        "description": "Windows 应用 API 兼容层，用于运行 .exe / .msi 电脑程序",
        "binary": "wine",
        "packages": {"apt": "wine", "pacman": "wine", "brew": "wine-stable"},
    },
    {
        "id": "box64-runtime",
        "name": "Box64 (ARM64 转译器)",
        "platform": "desktop-win",
        "category": "runtime",
        "description": "在 AArch64 平台上运行 x86_64 Linux / Wine 电脑应用的用户态动态转译器",
        "binary": "box64",
        "packages": {"apt": "box64", "pkg": "box64", "pacman": "box64"},
    },
    {
        "id": "win-notepadpp",
        "name": "Notepad++ (Windows .exe 示例)",
        "platform": "desktop-win",
        "category": "editor",
        "description": "通过 Wine/Box64 桥接运行的 Windows 文本编辑器（需先导入本地 .exe）",
        "binary": "wine",
        "requires_runtime": "desktop-win",
        "packages": {"apt": "wine"},
    },
    {
        "id": "win-7zip",
        "name": "7-Zip (Windows / p7zip)",
        "platform": "desktop-win",
        "category": "utility",
        "description": "压缩与归档管理器（支持原生 7z 或通过 Wine 运行 Windows 版）",
        "binary": "7z",
        "packages": {"apt": "p7zip-full", "pkg": "p7zip", "apk": "p7zip", "pacman": "p7zip", "brew": "p7zip"},
    },
    # --- Android APK Runtime & Apps ---
    {
        "id": "waydroid-runtime",
        "name": "Waydroid 安卓容器",
        "platform": "android-apk",
        "category": "runtime",
        "description": "在 Linux 上基于容器原生运行 Android 应用（.apk）的兼容环境",
        "binary": "waydroid",
        "packages": {"apt": "waydroid", "pacman": "waydroid"},
    },
    {
        "id": "adb-bridge",
        "name": "Android ADB 调试桥",
        "platform": "android-apk",
        "category": "runtime",
        "description": "通过 ADB / pm 安装、卸载与启动 Android APK 应用",
        "binary": "adb",
        "packages": {"apt": "adb", "pkg": "android-tools", "apk": "android-tools", "pacman": "android-tools", "brew": "android-platform-tools"},
    },
    {
        "id": "apktool",
        "name": "Apktool (APK 解析/打包)",
        "platform": "android-apk",
        "category": "dev",
        "description": "解析 Android APK 清单、资源与包信息",
        "binary": "apktool",
        "packages": {"apt": "apktool", "pkg": "apktool", "brew": "apktool"},
    },
]

CATALOG_BY_ID: dict[str, dict[str, Any]] = {item["id"]: item for item in APP_CATALOG}


def detect_package_manager() -> dict[str, Any]:
    """Detect available host package manager without executing arbitrary commands."""
    candidates = [
        ("pkg", ["pkg", "install"], ["pkg", "remove"]),
        ("apt-get", ["apt-get", "install", "-y"], ["apt-get", "remove", "-y"]),
        ("apk", ["apk", "add"], ["apk", "del"]),
        ("pacman", ["pacman", "-S", "--noconfirm"], ["pacman", "-R", "--noconfirm"]),
        ("brew", ["brew", "install"], ["brew", "uninstall"]),
    ]
    for name, install_prefix, remove_prefix in candidates:
        path = shutil.which(name)
        if path:
            key = "apt" if name == "apt-get" else name
            return {
                "key": key,
                "binary": name,
                "path": path,
                "install_prefix": install_prefix,
                "remove_prefix": remove_prefix,
            }
    return {
        "key": None,
        "binary": None,
        "path": None,
        "install_prefix": [],
        "remove_prefix": [],
    }


def detect_runtimes() -> dict[str, Any]:
    """Honestly probe cross-platform execution runtimes on the current host."""
    arch = platform.machine() or "unknown"
    wine = shutil.which("wine") or shutil.which("wine64")
    box64 = shutil.which("box64")
    qemu_x86 = shutil.which("qemu-x86_64")
    waydroid = shutil.which("waydroid")
    adb = shutil.which("adb")
    rish = shutil.which("rish")
    pm_bin = shutil.which("pm")

    win_ready = bool(wine and (arch in ("x86_64", "AMD64") or box64 or qemu_x86))
    win_partial = bool(wine or box64 or qemu_x86)
    android_backend = (
        "waydroid" if waydroid else ("rish" if rish else ("adb" if adb else ("pm" if pm_bin else None)))
    )

    return {
        "host_os": platform.system(),
        "host_arch": arch,
        "linux": {
            "status": "ready" if platform.system() == "Linux" else "bridged",
            "detail": "原生 Linux ELF/脚本可执行" if platform.system() == "Linux" else "需 Linux 容器或 QEMU",
            "tools": {
                "sh": shutil.which("sh"),
                "qemu-system-aarch64": shutil.which("qemu-system-aarch64"),
                "proot": shutil.which("proot"),
            },
        },
        "desktop-win": {
            "status": "ready" if win_ready else ("partial" if win_partial else "runtime_missing"),
            "detail": (
                "Wine + 架构兼容层就绪，可桥接运行 Windows .exe"
                if win_ready
                else "缺少 Wine/Box64 兼容层：ARM64 需 box64 + wine，x86_64 需 wine"
            ),
            "tools": {
                "wine": wine,
                "box64": box64,
                "qemu-x86_64": qemu_x86,
            },
            "setup_hint": "ARM64 Linux: 安装 box64 与 wine；x86_64 Linux: sudo apt-get install wine",
        },
        "android-apk": {
            "status": "ready" if android_backend else "runtime_missing",
            "backend": android_backend,
            "detail": (
                f"已检测到 Android 桥接后端: {android_backend}"
                if android_backend
                else "未检测到 Waydroid / ADB / Shizuku (rish)，仍可解析与校验 .apk 文件结构"
            ),
            "tools": {
                "waydroid": waydroid,
                "adb": adb,
                "rish": rish,
                "pm": pm_bin,
                "apktool": shutil.which("apktool"),
            },
            "setup_hint": "桌面 Linux 推荐安装 waydroid；连接安卓设备或本机 Android 环境可使用 adb / rish",
        },
    }


def _sha256_file(path: Path) -> str:
    """Compute SHA-256 in 64 KiB chunks to avoid loading huge binaries into RAM."""
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


MAX_APK_ENTRIES = 50000


def inspect_apk_file(path: Path) -> dict[str, Any]:
    """Inspect a local .apk archive using stdlib zipfile (no external tools required)."""
    info: dict[str, Any] = {
        "valid_apk": False,
        "has_manifest": False,
        "has_dex": False,
        "abis": [],
        "entries": 0,
    }
    try:
        with zipfile.ZipFile(path, "r") as zf:
            names = zf.namelist()
            if len(names) > MAX_APK_ENTRIES:
                info["error"] = f"too many zip entries ({len(names)} > {MAX_APK_ENTRIES})"
                return info
            info["entries"] = len(names)
            info["has_manifest"] = "AndroidManifest.xml" in names
            info["has_dex"] = any(n.endswith(".dex") for n in names)
            abis = sorted({
                n.split("/")[1]
                for n in names
                if n.startswith("lib/") and len(n.split("/")) >= 3 and n.split("/")[1]
            })
            info["abis"] = abis
            info["valid_apk"] = info["has_manifest"]
    except (OSError, zipfile.BadZipFile) as exc:
        info["error"] = str(exc)
    return info


def inspect_binary_header(path: Path) -> dict[str, Any]:
    """Identify ELF, PE (.exe/.msi), ZIP/APK, or script magic bytes."""
    try:
        head = path.read_bytes()[:8]
    except OSError as exc:
        return {"format": "unreadable", "error": str(exc)}
    if head.startswith(b"\x7fELF"):
        return {"format": "ELF"}
    if head.startswith(b"MZ"):
        return {"format": "PE-Windows"}
    if head.startswith(b"PK\x03\x04"):
        return {"format": "ZIP/APK"}
    if head.startswith(b"#!"):
        return {"format": "script"}
    return {"format": "unknown"}


class AppManagerStore:
    """Manages app catalog state, custom registered apps, and safe package operations."""

    def __init__(self, state_file: Path = DEFAULT_STATE_FILE) -> None:
        self.state_file = state_file
        self.state = self._load_state()

    def _load_state(self) -> dict[str, Any]:
        if self.state_file.is_file():
            try:
                data = json.loads(self.state_file.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    data.setdefault("installed_ids", [])
                    data.setdefault("custom_apps", [])
                    data.setdefault("history", [])
                    return data
            except (OSError, json.JSONDecodeError):
                pass
        return {"installed_ids": [], "custom_apps": [], "history": []}

    def _save_state(self) -> None:
        self.state_file.parent.mkdir(parents=True, exist_ok=True)
        self.state_file.write_text(
            json.dumps(self.state, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def _record(self, action: str, app_id: str, status: str, detail: str) -> None:
        self.state["history"].append({
            "timestamp": int(time.time()),
            "action": action,
            "app_id": app_id,
            "status": status,
            "detail": detail,
        })
        self.state["history"] = self.state["history"][-100:]
        self._save_state()

    def list_apps(
        self,
        platform_filter: str | None = None,
        category_filter: str | None = None,
        query: str | None = None,
        installed_only: bool = False,
    ) -> list[dict[str, Any]]:
        pm = detect_package_manager()
        runtimes = detect_runtimes()
        installed_ids = set(self.state.get("installed_ids", []))
        items: list[dict[str, Any]] = []

        for raw in APP_CATALOG + self.state.get("custom_apps", []):
            item = dict(raw)
            binary = item.get("binary", "")
            found_path = shutil.which(binary) if binary else None
            is_builtin = bool(item.get("builtin"))
            is_custom = bool(item.get("custom"))
            local_file = item.get("file_path")

            if is_builtin:
                installed = True
                status = "builtin"
            elif is_custom and local_file:
                exists = Path(local_file).is_file()
                rt_status = runtimes.get(item["platform"], {}).get("status", "ready")
                installed = exists
                status = "installed" if (exists and rt_status == "ready") else (
                    "runtime_missing" if exists else "missing_file"
                )
            else:
                installed = bool(found_path) or (item["id"] in installed_ids)
                req_rt = item.get("requires_runtime")
                if installed:
                    status = "installed"
                elif req_rt and runtimes.get(req_rt, {}).get("status") != "ready":
                    status = "runtime_missing"
                else:
                    status = "available"

            pkg_name = item.get("packages", {}).get(pm["key"]) if pm["key"] else None
            install_cmd = (pm["install_prefix"] + [pkg_name]) if (pkg_name and pm["install_prefix"]) else []

            enriched = {
                "id": item["id"],
                "name": item["name"],
                "platform": item["platform"],
                "platform_label": PLATFORMS.get(item["platform"], {}).get("name", item["platform"]),
                "category": item.get("category", "utility"),
                "description": item.get("description", ""),
                "binary": binary,
                "installed": installed,
                "status": status,
                "detected_path": found_path or local_file,
                "package_name": pkg_name,
                "install_command": install_cmd,
                "custom": is_custom,
                "metadata": item.get("metadata", {}),
            }

            if platform_filter and enriched["platform"] != platform_filter:
                continue
            if category_filter and enriched["category"] != category_filter:
                continue
            if installed_only and not enriched["installed"]:
                continue
            if query:
                q = query.lower()
                hay = f"{enriched['id']} {enriched['name']} {enriched['description']} {enriched['category']}".lower()
                if q not in hay:
                    continue
            items.append(enriched)
        return items

    def install_app(self, app_id: str, execute: bool = False) -> tuple[int, dict[str, Any]]:
        if app_id not in CATALOG_BY_ID:
            return HTTPStatus.NOT_FOUND, {"error": f"unknown app id: {app_id}"}
        item = CATALOG_BY_ID[app_id]
        if item.get("builtin"):
            return HTTPStatus.OK, {"app_id": app_id, "status": "builtin", "message": "内置组件无需下载安装"}

        pm = detect_package_manager()
        pkg_name = item.get("packages", {}).get(pm["key"]) if pm["key"] else None
        if not pm["key"] or not pkg_name:
            return HTTPStatus.BAD_REQUEST, {
                "error": "当前环境的包管理器不支持该应用的自动安装",
                "app_id": app_id,
                "detected_package_manager": pm["binary"],
                "supported_packages": item.get("packages", {}),
            }

        cmd = pm["install_prefix"] + [pkg_name]
        if not execute:
            self._record("install_plan", app_id, "dry_run", " ".join(cmd))
            return HTTPStatus.OK, {
                "app_id": app_id,
                "mode": "dry_run",
                "package_manager": pm["binary"],
                "command": cmd,
                "message": "已生成安全安装计划；传入 execute=true 可直接执行安装",
            }

        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180, check=False)
        except (OSError, subprocess.SubprocessError) as exc:
            self._record("install", app_id, "error", str(exc))
            return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc), "command": cmd}

        ok = proc.returncode == 0
        if ok and app_id not in self.state["installed_ids"]:
            self.state["installed_ids"].append(app_id)
        self._record("install", app_id, "ok" if ok else "failed", f"rc={proc.returncode}")
        return (HTTPStatus.OK if ok else HTTPStatus.BAD_GATEWAY), {
            "app_id": app_id,
            "mode": "execute",
            "command": cmd,
            "returncode": proc.returncode,
            "stdout": proc.stdout[-4000:],
            "stderr": proc.stderr[-4000:],
        }

    def uninstall_app(self, app_id: str, execute: bool = False) -> tuple[int, dict[str, Any]]:
        custom_apps = self.state.get("custom_apps", [])
        for idx, c in enumerate(custom_apps):
            if c["id"] == app_id:
                removed = custom_apps.pop(idx)
                self._record("unregister", app_id, "ok", removed.get("file_path", ""))
                return HTTPStatus.OK, {"app_id": app_id, "status": "unregistered"}

        if app_id not in CATALOG_BY_ID:
            return HTTPStatus.NOT_FOUND, {"error": f"unknown app id: {app_id}"}
        item = CATALOG_BY_ID[app_id]
        if item.get("builtin"):
            return HTTPStatus.BAD_REQUEST, {"error": "内置组件不可卸载"}

        pm = detect_package_manager()
        pkg_name = item.get("packages", {}).get(pm["key"]) if pm["key"] else None
        if not pm["key"] or not pkg_name:
            return HTTPStatus.BAD_REQUEST, {"error": "当前包管理器不支持自动卸载该应用"}

        cmd = pm["remove_prefix"] + [pkg_name]
        if not execute:
            self._record("uninstall_plan", app_id, "dry_run", " ".join(cmd))
            return HTTPStatus.OK, {"app_id": app_id, "mode": "dry_run", "command": cmd}

        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180, check=False)
        except (OSError, subprocess.SubprocessError) as exc:
            self._record("uninstall", app_id, "error", str(exc))
            return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc), "command": cmd}

        ok = proc.returncode == 0
        if ok and app_id in self.state["installed_ids"]:
            self.state["installed_ids"].remove(app_id)
        self._record("uninstall", app_id, "ok" if ok else "failed", f"rc={proc.returncode}")
        return (HTTPStatus.OK if ok else HTTPStatus.BAD_GATEWAY), {
            "app_id": app_id,
            "mode": "execute",
            "command": cmd,
            "returncode": proc.returncode,
            "stdout": proc.stdout[-4000:],
            "stderr": proc.stderr[-4000:],
        }

    def register_local_app(
        self,
        name: str,
        app_platform: str,
        file_path: str,
        description: str = "",
    ) -> tuple[int, dict[str, Any]]:
        if app_platform not in ("linux", "desktop-win", "android-apk"):
            return HTTPStatus.BAD_REQUEST, {"error": "platform must be linux, desktop-win, or android-apk"}
        if not name.strip() or not file_path.strip():
            return HTTPStatus.BAD_REQUEST, {"error": "name and file_path are required"}

        target = Path(file_path).expanduser().resolve()
        if not target.is_file():
            return HTTPStatus.NOT_FOUND, {"error": f"file not found: {target}"}

        sha256 = _sha256_file(target)
        meta: dict[str, Any] = {
            "size_bytes": target.stat().st_size,
            "sha256": sha256,
            "header": inspect_binary_header(target),
        }
        if app_platform == "android-apk":
            apk_info = inspect_apk_file(target)
            meta["apk"] = apk_info
            if not apk_info.get("valid_apk"):
                return HTTPStatus.BAD_REQUEST, {
                    "error": "文件不是有效的 Android APK（缺少 AndroidManifest.xml 或 ZIP 损坏）",
                    "apk_info": apk_info,
                }

        slug = "".join(ch.lower() if ch.isalnum() else "-" for ch in name.strip()).strip("-")
        app_id = f"custom-{app_platform}-{slug or 'app'}"
        record = {
            "id": app_id,
            "name": name.strip(),
            "platform": app_platform,
            "category": "custom",
            "description": description.strip() or f"本地登记的 {PLATFORMS[app_platform]['name']}",
            "binary": "",
            "file_path": str(target),
            "custom": True,
            "packages": {},
            "metadata": meta,
        }
        self.state["custom_apps"] = [c for c in self.state["custom_apps"] if c["id"] != app_id]
        self.state["custom_apps"].append(record)
        self._record("register", app_id, "ok", str(target))
        return HTTPStatus.CREATED, {"app": record}

    def build_launch_plan(self, app_id: str) -> tuple[int, dict[str, Any]]:
        apps = {a["id"]: a for a in self.list_apps()}
        if app_id not in apps:
            return HTTPStatus.NOT_FOUND, {"error": f"unknown app id: {app_id}"}
        app = apps[app_id]
        runtimes = detect_runtimes()
        plat = app["platform"]
        target = app.get("detected_path")

        if not target:
            return HTTPStatus.BAD_REQUEST, {"error": "应用尚未安装或缺少本地文件", "app_id": app_id}

        if plat == "linux":
            return HTTPStatus.OK, {"app_id": app_id, "platform": plat, "status": "ready", "command": [target]}

        if plat == "desktop-win":
            rt = runtimes["desktop-win"]
            wine = rt["tools"].get("wine")
            box64 = rt["tools"].get("box64")
            if rt["status"] != "ready" or not wine:
                return HTTPStatus.PRECONDITION_REQUIRED, {
                    "app_id": app_id,
                    "platform": plat,
                    "status": "runtime_missing",
                    "detail": rt["detail"],
                    "setup_hint": rt["setup_hint"],
                }
            cmd = [box64, wine, target] if (box64 and runtimes["host_arch"] not in ("x86_64", "AMD64")) else [wine, target]
            return HTTPStatus.OK, {"app_id": app_id, "platform": plat, "status": "ready", "command": cmd}

        if plat == "android-apk":
            rt = runtimes["android-apk"]
            backend = rt.get("backend")
            if not backend:
                return HTTPStatus.PRECONDITION_REQUIRED, {
                    "app_id": app_id,
                    "platform": plat,
                    "status": "runtime_missing",
                    "detail": rt["detail"],
                    "setup_hint": rt["setup_hint"],
                }
            if backend == "waydroid":
                cmd = ["waydroid", "app", "install", target]
            elif backend == "adb":
                cmd = ["adb", "install", "-r", target]
            elif backend == "rish":
                cmd = ["rish", "-c", f"pm install -r {shlex.quote(target)}"]
            else:
                cmd = ["pm", "install", "-r", target]
            return HTTPStatus.OK, {
                "app_id": app_id,
                "platform": plat,
                "backend": backend,
                "status": "ready",
                "command": cmd,
            }

        return HTTPStatus.OK, {"app_id": app_id, "platform": plat, "status": "builtin", "command": [target]}


def make_app_manager_handler(
    store: AppManagerStore,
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

    class AppManagerHandler(BaseHTTPRequestHandler):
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
            qs = parse_qs(parsed.query)

            if serve_logo_asset(self, parsed.path):
                return

            if parsed.path in ("/", "/index.html"):
                html = UI_APPS.read_bytes()
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(html)))
                send_security_headers(self, is_api=False)
                self.end_headers()
                self.wfile.write(html)
                return

            if parsed.path == "/api/health":
                apps = store.list_apps()
                self._send_json({
                    "service": "coxvbn-app-manager",
                    "status": "ok",
                    "port": int(cfg.get("apps_port", 8081)),
                    "services": _services_list(),
                    "package_manager": detect_package_manager(),
                    "runtimes": detect_runtimes(),
                    "total_apps": len(apps),
                    "installed_apps": sum(1 for a in apps if a["installed"]),
                })
                return

            if parsed.path == "/api/services":
                self._send_json({"services": _services_list()})
                return

            if parsed.path == "/api/runtimes":
                self._send_json(detect_runtimes())
                return

            if parsed.path == "/api/platforms":
                self._send_json({"platforms": PLATFORMS})
                return

            if parsed.path == "/api/apps":
                apps = store.list_apps(
                    platform_filter=qs.get("platform", [None])[0],
                    category_filter=qs.get("category", [None])[0],
                    query=qs.get("q", [None])[0],
                    installed_only=qs.get("installed", ["0"])[0] in ("1", "true"),
                )
                self._send_json({"apps": apps, "platforms": PLATFORMS})
                return

            if parsed.path == "/api/apps/installed":
                self._send_json({"apps": store.list_apps(installed_only=True)})
                return

            if parsed.path == "/api/history":
                self._send_json({"history": store.state.get("history", [])})
                return

            self._send_json({"error": "not found"}, HTTPStatus.NOT_FOUND)

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            err_status, data, err_payload = read_validated_json_post(self)
            if err_status is not None or data is None:
                self._send_json(err_payload or {"error": "invalid request"}, err_status or HTTPStatus.BAD_REQUEST)
                return

            if parsed.path == "/api/apps/install":
                status, payload = store.install_app(
                    str(data.get("id", "")).strip(),
                    execute=bool(data.get("execute", False)),
                )
                self._send_json(payload, status)
                return

            if parsed.path == "/api/apps/uninstall":
                status, payload = store.uninstall_app(
                    str(data.get("id", "")).strip(),
                    execute=bool(data.get("execute", False)),
                )
                self._send_json(payload, status)
                return

            if parsed.path == "/api/apps/register":
                status, payload = store.register_local_app(
                    name=str(data.get("name", "")),
                    app_platform=str(data.get("platform", "")),
                    file_path=str(data.get("file_path", "")),
                    description=str(data.get("description", "")),
                )
                self._send_json(payload, status)
                return

            if parsed.path == "/api/apps/launch":
                status, payload = store.build_launch_plan(str(data.get("id", "")).strip())
                self._send_json(payload, status)
                return

            self._send_json({"error": "not found"}, HTTPStatus.NOT_FOUND)

    return AppManagerHandler


def main() -> int:
    parser = argparse.ArgumentParser(description="Run COXVBN-OS Multi-Platform App Manager")
    parser.add_argument("--host", default=env_host(), help="bind host (default: $COXVBN_HOST or 127.0.0.1)")
    parser.add_argument("--port", type=int, default=env_port("COXVBN_APPS_PORT", 8081), help="bind port (default: 8081)")
    parser.add_argument("--desktop-port", type=int, default=env_port("COXVBN_DESKTOP_PORT", 8080), help="peer Desktop port")
    parser.add_argument("--toolkit-port", type=int, default=env_port("COXVBN_TOOLKIT_PORT", 8082), help="peer Toolkit port")
    parser.add_argument("--strict-port", action="store_true", help="fail instead of auto-selecting a free port if occupied")
    parser.add_argument("--state", default=str(DEFAULT_STATE_FILE), help="path to persistent state JSON")
    args = parser.parse_args()

    cfg: dict[str, Any] = {
        "host": args.host,
        "desktop_port": args.desktop_port,
        "apps_port": args.port,
        "toolkit_port": args.toolkit_port,
    }
    store = AppManagerStore(Path(args.state))
    server, actual_port, fell_back = bind_http_server(
        args.host,
        args.port,
        make_app_manager_handler(store, cfg),
        auto_fallback=not args.strict_port,
    )
    cfg["apps_port"] = actual_port
    if fell_back:
        print(f"[WARN] App Manager port {args.port} is occupied; automatically bound to {actual_port}")
    print(f"COXVBN-OS App Manager running at http://{args.host}:{actual_port}/")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
