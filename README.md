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
| `corecome-out` | COXVBN kernel source and development history |
| `corecome-systems` | Kernel-family organization and supporting system source |
| `-` | KaliDroid Ops integration candidate |
| `al` | KaliDroid historical source and comparison baseline |
| `opiu` | PRISM ONE management application and services |
| `Cloud-Storage` | Storage and backup capabilities |
| `Termux-` | Terminal utilities and reusable tooling |
| `110` | Android crawler utility |
| `Apk` | Historical APK archive and release artifacts |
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

**Integration foundation only.** This README records the intended role and rules. No source code has yet been imported into this repository by this change, and no complete-system build or end-to-end test is claimed.

## 跨仓库协作

本仓库的协作职责、接口边界与集成状态见 [INTEGRATION.md](INTEGRATION.md)。跨仓库改动在独立集成分支和 PR 中进行；原始仓库历史保持不变。
