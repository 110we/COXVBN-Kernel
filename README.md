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

**COXVBN-OS 1.0 完整系统原型已落地于 `COXVBN-Kernel`：**
- **内核层**：AArch64 裸机大内核（MMU、COW、fork/exec/clone、pipe、signal、ELF、virtio-blk、ext2、VFS，QEMU P0/M4 全绿）。
- **系统层**：`system/rootfs/` 标准 ext2 根文件系统骨架 + 增强版 EL0 交互式 Shell（`ls`/`cat`/`uname`/`info`/`help`/`exit`）。
- **图形化桌面**：`desktop/` 零依赖桌面环境（Terminal、Files、Task & Kernel Center、Settings，`make desktop` 一键启动）。
- **内置运行环境**：`env/`（Ubuntu 24.04 + QEMU 8.2.2 + GCC 13.3 Dockerfile、`setup-env.sh`、`run-os.sh`）与一键完整系统打包（`make os-bundle`）。

## 使用方法

文档仓库，无代码可运行。建议阅读顺序：
1. 本仓库 README 的架构总览与整合目标
2. 主内核源码：COXVBN-Kernel
3. 多内核集合与 bring-up：AArch64-Kernels
4. 归档清单：repository-archive
