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

- [ ] Capture and verify source baselines for all repositories.
- [ ] Produce the complete system architecture and repository-to-module map.
- [ ] Define the kernel boundary, boot/runtime interface, and hardware abstraction boundary.
- [ ] Define system services, identity, permissions, IPC, storage, and application contracts.
- [ ] Integrate components in dependency order on dedicated branches.
- [ ] Add unit, contract, integration, emulator, and device tests.
- [ ] Produce a reproducible system build and versioned release artifacts.

## Current status

**COXVBN-OS `v1.0.0` 已在 `COXVBN-Kernel` 正式发布（[Release v1.0.0](https://github.com/110we/COXVBN-Kernel/releases/tag/v1.0.0)）：**
- **内核层（已验证）**：AArch64 裸机大内核（4K MMU、COW、fork/exec/ELF64/clone、pipe、signal+sigreturn、M5 FDT 驱动注册表、virtio-blk、ext2 只读挂载 `/mnt`、VFS，完成内存生命周期/边界审计修复，QEMU P0/M4/M5 全绿）。
- **系统层（已验证）**：`system/rootfs/` 标准 ext2 根文件系统骨架 + 增强版 EL0 交互式 Shell（`ls`/`cat`/`uname`/`info`/`help`/`exit`）。
- **横竖屏图形桌面（`:8080`，已验证）**：`desktop/` 零依赖 Web 桌面（Terminal、Files、Task & Kernel Center、Settings，支持自动 / 横屏 / 竖屏三档切换）。
- **多平台应用管理中心（`:8081`，已验证/桥接）**：`desktop/app_manager.py`，支持 Linux 原生应用、Windows 电脑应用（`.exe`/`.msi` via Wine/Box64 兼容层探测桥接）、Android 安卓应用（`.apk` 结构与 ABI 校验 + Waydroid/ADB/Shizuku 桥接）及 COXVBN 内置组件。
- **Toolbridge 安全与运维工具箱（`:8082`，已验证）**：`toolbridge/`，收录 6 大类 29 款开源网络探测、Web 评估、抓包、密码审计、二进制调试与系统排障工具，白名单安装、强制授权确认与审计日志。
- **运行与自动化发布（已验证）**：`env/`（Ubuntu 24.04 + QEMU 8.2.2 + GCC 13.3 Dockerfile，暴露 `8080/8081/8082`）、三端口统一入口 `scripts/start-services.py` 与自动化发行工作流 `.github/workflows/release.yml`（含 `SHA256SUMS.txt`）。

## 使用方法

文档仓库，无代码可运行。建议阅读顺序：
1. 本仓库 README 的架构总览与整合目标
2. 主内核源码：COXVBN-Kernel
3. 多内核集合与 bring-up：AArch64-Kernels
4. 归档清单：repository-archive
