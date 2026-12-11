# COXVBN-Kernel（内核统一仓库）

本仓库将 110we 的三个内核相关仓库**合并为一个仓库**。三个项目各占一个独立的顶层目录，构建、测试、CI 与发行**互不干扰**。

| 目录 | 原仓库 | 定位 | 许可证 |
|---|---|---|---|
| [`COXVBN-Kernel/`](COXVBN-Kernel/) | `110we/COXVBN-Kernel` | COXVBN-OS：AArch64 裸机主内核 + 图形桌面(:8080) + 应用管理(:8081) + 工具箱(:8082) | AGPL-3.0 |
| [`AArch64-Kernels/`](AArch64-Kernels/) | `110we/AArch64-Kernels` | AArch64 内核集合：COXVBN 主内核快照、独立 OpenKernel、RedLab 配套库、早期 bring-up 资料 | AGPL-3.0 |
| [`COXVBN-system/`](COXVBN-system/) | `110we/COXVBN-system` | 系统级整合入口：架构总览、组件登记表、接口契约与校验脚本 | MIT |

各子目录内容与原仓库 `main` 分支在合并时刻**逐字节一致**（树对象哈希相同）；原有提交历史全部保留，原始提交哈希不变。

## 隔离规则

1. **目录隔离**：每个项目只在自己的目录中修改；一次提交/PR 尽量只涉及一个目录。
2. **构建隔离**：各项目保留自己的 `Makefile`、`.gitignore` 与脚本，所有相对路径都以自己的目录为根，互不引用。
3. **CI 隔离**：根目录 `.github/workflows/` 中每个项目有独立工作流，并通过 `paths` 过滤只在本目录变动时触发，`working-directory` 固定在本目录。
4. **发行隔离**：每个项目使用独立的标签命名空间（见下表），互不触发对方的发行流程。
5. 子目录中原有的 `.github/workflows/` 仅作历史留存（GitHub 只读取根目录的工作流）；`COXVBN-Kernel/.github/scripts/` 仍被根工作流直接调用。

## 统一入口

```bash
make help                 # 查看全部入口
make kernel  T=<目标>     # 等同 make -C COXVBN-Kernel <目标>，如 T=kernel-test
make aarch64 T=<目标>     # 等同 make -C AArch64-Kernels <目标>，如 T=verify-dual-kernel
make system               # 运行 COXVBN-system 契约校验
```

也可以直接进入子目录，按各自 README 原样使用。

## CI 与发行标签

| 项目 | CI 工作流 | 发行工作流 | 发行标签格式 |
|---|---|---|---|
| COXVBN-Kernel | `coxvbn-kernel.yml` | `coxvbn-kernel-release.yml` | `v*`（沿用原仓库，如 `v1.0.5`） |
| AArch64-Kernels | `aarch64-kernels.yml` | `aarch64-kernels-release.yml` | `aarch64-kernels/v*`（如 `aarch64-kernels/v1.2.0`） |
| COXVBN-system | `coxvbn-system.yml` | `coxvbn-system-release.yml` | `coxvbn-system/v*`（如 `coxvbn-system/v1.2.0`） |

## 历史来源

| 来源 | 在本仓库中的位置 |
|---|---|
| COXVBN-Kernel 全部分支与标签 `v0.1.0`…`v1.0.4` | 原名保留 |
| AArch64-Kernels `main` 历史 | 合并进 `main`，内容位于 `AArch64-Kernels/` |
| AArch64-Kernels 其他分支 | `archive/aarch64-kernels/<原分支名>` |
| AArch64-Kernels 标签 `v1.0.0`、`v1.1.0` | `archive/aarch64-kernels/v1.0.0`、`archive/aarch64-kernels/v1.1.0` |
| COXVBN-system `main` 历史 | 合并进 `main`，内容位于 `COXVBN-system/` |
| COXVBN-system 其他分支 | `archive/coxvbn-system/<原分支名>` |
| COXVBN-system 标签 `v1.0.0`、`v1.1.0` | `archive/coxvbn-system/v1.0.0`、`archive/coxvbn-system/v1.1.0` |

查看某个子项目合并前的历史：`git log -- AArch64-Kernels/`（或 `git log archive/aarch64-kernels/v1.1.0`）。

> 说明：`AArch64-Kernels/kernels/bare` 与 `COXVBN-Kernel/` 中的主内核同源但为不同时期的快照。本次合并只做物理归并、不做代码去重；是否去重应在后续单独评估。
