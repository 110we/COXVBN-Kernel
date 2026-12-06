# 桌面与多平台应用管理

- **图形桌面（端口 `8080`）**：`desktop/server.py` + `desktop/ui/index.html`，提供 EL0 Shell 终端、rootfs 文件浏览、内核与任务中心及系统设置，支持 **自动 / 横屏 / 竖屏** 三档布局切换，并内置**可自定义侧边栏工具**（支持左/右位置切换、横屏折叠图标条、竖屏抽屉、自由增删与上下排序窗口/服务/Shell 命令/HTTP(S) 快捷工具，配置通过 `/api/sidebar` 持久化）。
- **多平台应用管理中心（端口 `8081`）**：`desktop/app_manager.py` + `desktop/ui/apps.html`，提供应用目录查询、本机探测、包管理器白名单安装/卸载，以及跨平台运行桥接探测：
  - **Linux 应用**：原生 CLI / ELF / AppImage 与常见系统/开发软件。
  - **电脑应用（Windows `.exe`/`.msi`）**：自动探测 `wine` / `box64` / `qemu-x86_64` 兼容层，支持本地登记校验与启动计划生成（缺运行时显式返回 `runtime_missing`）。
  - **安卓应用（`.apk`）**：纯标准库解析 APK 结构与 ABI（如 `arm64-v8a`）并计算 SHA-256，自动探测 `waydroid` / `adb` / `rish` / `pm` 桥接后端。

## 启动与测试

```bash
make desktop        # 启动桌面 (默认 :8080，若被占用自动顺延空闲端口)
make app-manager    # 启动多平台应用管理 (默认 :8081)
make services       # 同时启动三端口并自动同步互跳链接（支持 DESKTOP_PORT=8097 APPS_PORT=8181 TOOLKIT_PORT=8182）
make desktop-test   # 运行桌面、应用管理与工具箱单元测试
```
