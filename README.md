# COXVBN-Kernel / COXVBN-OS (`v1.0.3`)

本仓库用于维护 **COXVBN** AArch64 裸机主内核与 **COXVBN-OS 1.0** 完整系统环境（含系统 rootfs、横竖屏图形桌面、可自定义侧边栏工具、多平台应用管理中心、Toolbridge 安全与运维工具箱、矢量图标体系及自动化 CI/发行链路）。

- **最新正式发行版**：[`v1.0.3`](https://github.com/110we/COXVBN-Kernel/releases/tag/v1.0.3)（含完整系统包 `COXVBN-OS-1.0.3-aarch64-bundle.tar.gz`、裸机镜像 `kernel.bin` / `kernel.elf` 与 `SHA256SUMS.txt`）

---

## 一、项目分类与边界

| 名称 | 对外定位 | 说明 |
|---|---|---|
| **COXVBN** | 主内核与 OS 项目 | 本仓库主线（`main` 分支），历史名称 `bare-kernel` 指向同一主内核代码库 |
| **OpenKernel** | 独立的 AArch64 内核项目 | 保持独立项目身份（见 `AArch64-Kernels`） |
| **RedLab** | 配套库 | 按库管理，不属于可启动内核 |

> 维护原则：以实际源码、分支与可复现的构建/CI 结果判断状态；未运行或未通过验证的能力，不标为已完成。

---

## 二、模块全景与当前状态标注

状态定义：**已验证**（CI 断言通过） · **部分**（已落地核心功能，边界见说明） · **桥接运行**（通过宿主机/兼容层桥接） · **占位/计划中**（仅目录骨架） · **历史遗留**（未接入当前构建）

| 模块 / 路径 | 职责说明 | 当前状态 | 边界与备注 |
|---|---|---|---|
| `kernel/` | AArch64 裸机大内核（Boot、异常、4K MMU/COW、页/slab 分配、fork/exec/ELF64/clone、信号、VFS、syscall） | **已验证** | 单核 CPU0、256 页静态池；已加固 `sigreturn` EL0t 防提权、信号栈写边界、VFS 防回绕与 EL0 PTE/`u_str` 校验 |
| `drivers/` | FDT/DTB 只读解析（`bus/fdt.c`）、M5 驱动注册表（`core/driver_model.c`）、`virtio-blk` 块驱动 | **部分（M5 已验收）** | PL011/GICv2/virtio-blk 经注册表绑定；`display/gpu/input/network/usb` 仍为占位目录 |
| `filesystems/` | ramfs（可写，在 `kernel/vfs/`）+ ext2 只读挂载 `/mnt`（`filesystems/ext2/ext2.c`） | **部分** | ext2 只读、无页缓存与日志；`devfs/fat/ramfs` 独立目录为占位 |
| `userspace/` | EL0 init/shell 镜像与静态 ELF64 示例（`programs/hello_elf.S`、`runtime/user_blob.S`） | **已验证（M4）** | 内置极简 EL0 环境，非 Linux glibc ABI |
| `system/rootfs/` | 标准系统根文件系统骨架（`/etc/os-release`、`fstab`、`hostname`、`init.conf`、`motd`） | **已验证** | 由 `kernel/Makefile` 自动打入 ext2 `disk.img` |
| `desktop/`（**:8080**） | COXVBN-OS Web 图形桌面（Terminal、Files、Task Center、Settings） | **已验证** | 零外部依赖；支持 **自动 / 横屏 / 竖屏** 三档布局切换与 `localStorage` 记忆 |
| `desktop/app_manager.py`（**:8081**） | 多平台应用管理中心（Linux / 电脑 Windows `.exe` / 安卓 `.apk` / COXVBN） | **已验证（桥接运行）** | Linux 原生执行；Windows `.exe` 依赖 `wine`/`box64`；Android `.apk` 支持纯标准库结构/ABI 校验并桥接 `waydroid`/`adb`/`rish` |
| `toolbridge/`（**:8082**） | Toolbridge 安全评估与运维工具箱（6 大类 29 款白名单开源工具） | **已验证** | 防命令注入、强制授权确认（`authorized=true`）、审计日志 `/api/audit` |
| `services/` | Java 层 NetOS / Astra 能力总线、安全策略面与兼容验收服务 | **已验证** | 覆盖 NetOS、安全三档、冒烟、失败路径、Astra 与兼容回归 |
| `env/` & `scripts/` | Ubuntu 24.04 + QEMU 8.2.2 + GCC 13.3 运行环境、三端口统一启动脚本与发行打包脚本 | **已验证** | `Dockerfile` 已暴露 `8080/8081/8082`；`.github/workflows/release.yml` 支持标签自动发布 |
| `docs/` & `tests/` | 架构/内核/系统调用/安全文档与 QEMU/宿主机/集成测试 | **已验证** | 详见 [docs/README.md](docs/README.md) 与 [docs/kernel/status.md](docs/kernel/status.md) |

---

## 三、三端口服务说明

| 端口 | 服务名称 | 默认地址 | 主要接口 |
|---|---|---|---|
| **8080** | 图形桌面（横/竖屏 + 自定义侧边栏工具） | `http://127.0.0.1:8080/` | `/`、`/api/os-info`、`/api/services`、`/api/sidebar`、`/api/sidebar/reset`、`/api/rootfs`、`/api/shell` |
| **8081** | 多平台应用管理中心 | `http://127.0.0.1:8081/` | `/`、`/api/health`、`/api/runtimes`、`/api/apps`、`/api/apps/install`、`/api/apps/uninstall`、`/api/apps/register`、`/api/apps/launch` |
| **8082** | Toolbridge 安全与运维工具箱 | `http://127.0.0.1:8082/` | `/`、`/api/health`、`/api/tools`、`/api/tools/categories`、`/api/tools/install`、`/api/tools/uninstall`、`/api/audit` |

---

## 四、使用方法

依赖：`bash`、`python3`（Java 服务自检需 JDK 17；裸机内核编译与运行需 AArch64 GCC 工具链、`qemu-system-aarch64`、`mke2fs`）。

```bash
make build           # 编译 Java 服务
make kernel          # 编译 AArch64 裸机内核 (kernel/build/kernel.bin)
make kernel-size     # 查看裸机内核各段体积
make kernel-test     # 运行驱动注册表宿主机单测 + QEMU 裸机 P0/M5 断言
make kernel-m4       # 运行 QEMU M4 (EL0 init -> shell) 验收
make test            # 运行全部 Java/Python 集成与安全自检
make desktop         # 启动图形桌面 (:8080，支持横屏/竖屏)
make app-manager     # 启动多平台应用管理端口 (:8081)
make toolkit         # 启动安全与运维工具箱端口 (:8082)
make services        # 一键同时启动 8080 / 8081 / 8082 三端口
make desktop-test    # 运行 8080 / 8081 / 8082 全部单元测试
make os-bundle       # 打包 COXVBN-OS 发行包与 SHA256SUMS.txt
make env-check       # 检查本地编译与 QEMU 环境
```
