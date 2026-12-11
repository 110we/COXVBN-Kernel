# COXVBN-system

**COXVBN-system is the integration home for the complete 110we system: kernel + system.**

This repository is the central integration target for work distributed across the 110we repositories. It is not an empty placeholder and is not intended to erase or replace the source repositories.

## Mission

Bring the existing kernel, runtime, applications, management services, storage, utilities, and supporting assets into one coherent, testable system while preserving the history and responsibilities of their original repositories.

The target is one integrated system, not necessarily one monolithic codebase or one executable.

## Governing principle

> 以底为基，以零为素。仓库之交，各所补缺。

- **Build on foundations:** preserve working code, source history, and verified behavior.
- **Return to first principles:** review requirements, architecture, security, and tests.
- **Collaborate across repositories:** connect components through explicit, versioned interfaces.
- **Fill each other's gaps:** assign clear ownership and avoid duplicated implementations.

## Integration sources

The following repositories are source projects or supporting assets. Their code must be inspected and mapped before migration; this list does not claim integration is complete.

| Source repository | Role |
|---|---|
| `COXVBN-Kernel` | COXVBN kernel source and development history |
| `AArch64-Kernels` | Kernel-family organization and supporting system source |
| `KaliDroid-Ops` | KaliDroid Ops integration candidate |
| `KaliDroid-Ops-sandbox` | KaliDroid historical source and comparison baseline |
| `PRISM-ONE` | PRISM ONE management application and services |
| `Workspace-Backup` | Storage and backup capabilities |
| `Termux-Commandline-Config` | Terminal utilities and reusable tooling |
| `CrawlerApp` | Android crawler utility |
| `APK-Archive` | Historical APK archive and release artifacts |
| `zxc` | Private credential-management repository; never import plaintext secrets |
| `repository-archive` | Inventory, provenance, audits, and integration plans |

Kernel classification is user-confirmed: **COXVBN** (historically named `bare-kernel`) and **OpenKernel** are the two kernels; **RedLab** is a supporting library.

## Integration rules

1. Preserve every source repository and original branch unless separately authorized.
2. Record source repository, branch, commit, license, and checksums for every imported component.
3. Never copy secrets, credentials, private keys, or live tokens into this repository.
4. Define module ownership, APIs, schemas, permissions, and failure behavior before connecting components.
5. Keep the system buildable in stages with reproducible builds and automated tests.
6. Distinguish **verified**, **partial**, **unverified**, and **planned** capabilities.
7. Copying files does not by itself count as integration.

## Initial integration phases

- [x] Capture and verify source baselines for all repositories.
- [x] Produce the complete system architecture and repository-to-module map.
- [x] Define the kernel boundary, boot/runtime interface, and hardware abstraction boundary.
- [x] Define system services, identity, permissions, IPC, storage, and application contracts.
- [x] Integrate components in dependency order on dedicated branches.
- [x] Add unit, contract, integration, emulator, and device tests.
- [x] Produce a reproducible system build and versioned release artifacts.

## Current status

**COXVBN-OS 已在 `COXVBN-Kernel` 正式发布（[Release v1.0.4](https://github.com/110we/COXVBN-Kernel/releases/tag/v1.0.4)），跨仓库组件注册表与契约已合入本仓库：**
- **跨仓库契约与注册表（已验证）**：`components/registry.json`、`contracts/component-manifest.schema.json`、`contracts/event-envelope.schema.json`、`INTEGRATION.md`。
- **内核层（已验证）**：AArch64 裸机大内核（4K MMU、COW、fork/exec/ELF64/clone、pipe、signal+sigreturn、M5 FDT 驱动注册表、virtio-blk、ext2 只读挂载 `/mnt`、VFS，完成内存生命周期/边界审计修复，QEMU P0/M4/M5 全绿）。
- **系统层（已验证）**：`system/rootfs/` 标准 ext2 根文件系统骨架 + 增强版 EL0 交互式 Shell（`ls`/`cat`/`uname`/`info`/`help`/`exit`）。
- **横竖屏图形桌面（`:8080`，已验证）**：`desktop/` 零依赖 Web 桌面（Terminal、Files、Task & Kernel Center、Settings，支持自动 / 横屏 / 竖屏三档切换，支持自定义侧边栏工具、矢量图标与自定义头像）。
- **多平台应用管理中心（`:8081`，已验证/桥接）**：`desktop/app_manager.py`，支持 Linux 原生应用、Windows 电脑应用（`.exe`/`.msi` via Wine/Box64 兼容层探测桥接）、Android 安卓应用（`.apk` 结构与 ABI 校验 + Waydroid/ADB/Shizuku 桥接）及 COXVBN 内置组件。
- **Toolbridge 安全与运维工具箱（`:8082`，已验证）**：`toolbridge/`，收录 6 大类 29 款开源网络探测、Web 评估、抓包、密码审计、二进制调试与系统排障工具，白名单安装、强制授权确认与审计日志。
- **运行与自动化发布（已验证）**：`env/`（Ubuntu 24.04 + QEMU 8.2.2 + GCC 13.3 Dockerfile，暴露 `8080/8081/8082`）、三端口统一入口 `scripts/start-services.py` 与自动化发行工作流 `.github/workflows/release.yml`（含 `SHA256SUMS.txt`）。

## 跨仓库协作

本仓库的协作职责、接口边界与集成状态见 [INTEGRATION.md](INTEGRATION.md)。跨仓库改动在独立集成分支和 PR 中进行；原始仓库历史保持不变。

## 使用方法

本仓库包含架构总览、跨仓库组件注册表（`components/registry.json`）及 JSON Schema 契约（`contracts/`）。建议阅读顺序：
1. 本仓库 README、`INTEGRATION.md`、`components/registry.json` 与 `contracts/`
2. 主内核源码：COXVBN-Kernel
3. 多内核集合与 bring-up：AArch64-Kernels
4. 归档清单：repository-archive

## 全仓库发行版索引（16 / 16）

| 仓库 | 最新发行版 |
|---|---|
| `COXVBN-Kernel` | [`v1.0.4`](https://github.com/110we/COXVBN-Kernel/releases/tag/v1.0.4) |
| `AArch64-Kernels` | [`v1.1.0`](https://github.com/110we/AArch64-Kernels/releases/tag/v1.1.0) |
| `COXVBN-system` | [`v1.1.0`](https://github.com/110we/COXVBN-system/releases/tag/v1.1.0) |
| `Chinese-Compiler` | [`v1.1.0`](https://github.com/110we/Chinese-Compiler/releases/tag/v1.1.0) |
| `VANTHEX-LAB` | [`v1.1.0`](https://github.com/110we/VANTHEX-LAB/releases/tag/v1.1.0) |
| `Termux-Commandline-Config` | [`v1.0.0`](https://github.com/110we/Termux-Commandline-Config/releases/tag/v1.0.0) |
| `A-game-to-do-nothing-in-leisure.` | [`v1.0.0`](https://github.com/110we/A-game-to-do-nothing-in-leisure./releases/tag/v1.0.0) |
| `KaliDroid-Ops` | [`v1.1.0`](https://github.com/110we/KaliDroid-Ops/releases/tag/v1.1.0) |
| `CrawlerApp` | [`v1.1.1`](https://github.com/110we/CrawlerApp/releases/tag/v1.1.1) |
| `KaliDroid-Ops-sandbox` (Private) | [`v1.0.1`](https://github.com/110we/KaliDroid-Ops-sandbox/releases/tag/v1.0.1) |
| `PRISM-ONE` (Private) | [`v3.10.0`](https://github.com/110we/PRISM-ONE/releases/tag/v3.10.0) |
| `system-test-kit` (Private) | [`v1.0.0`](https://github.com/110we/system-test-kit/releases/tag/v1.0.0) |
| `repository-archive` (Private) | [`v1.1.0`](https://github.com/110we/repository-archive/releases/tag/v1.1.0) |
| `Workspace-Backup` (Private) | [`v1.1.0`](https://github.com/110we/Workspace-Backup/releases/tag/v1.1.0) |
| `APK-Archive` | [`v1.1.0`](https://github.com/110we/APK-Archive/releases/tag/v1.1.0) |
| `Chinese-Dictionary-empty` | [`v1.1.0`](https://github.com/110we/Chinese-Dictionary-empty/releases/tag/v1.1.0) |
