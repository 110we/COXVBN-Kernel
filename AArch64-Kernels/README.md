# AArch64 内核相关项目

本仓库保存 AArch64 内核相关代码与历史项目资料。仓库内出现的名称不应直接理解为多个互相独立的完整操作系统。

## 项目分类

| 名称 | 对外定位 |
|---|---|
| **COXVBN** | 主内核项目 |
| **OpenKernel** | 独立的 AArch64 内核项目 |
| **RedLab** | 配套库，不属于可启动内核 |

## 名称与归类规则

- `bare-kernel` 是主内核在早期阶段使用的名称，与 `COXVBN` 指向同一代码库，不计为两个内核。
- `OpenKernel` 是独立内核。
- `RedLab` 是库，不是内核。

因此，按项目身份统计为 **两个内核项目**，而不是三个。

## 维护说明

本仓库与 `110we/COXVBN-Kernel` 存在相关代码和历史资料。是否整合、迁移或归档，应以完整分支、提交历史和文件级比较为依据；不得仅凭 README 或目录名称推断代码已经合并。

公开介绍只保留项目名称与总体定位，不在此页面展开内部实现细节。构建和测试状态以实际运行记录为准。

## 跨仓库协作

本仓库的协作职责、接口边界与集成状态见 [INTEGRATION.md](INTEGRATION.md)。跨仓库改动在独立集成分支和 PR 中进行；原始仓库历史保持不变。

## 构建入口与使用方法

依赖：`aarch64-linux-gnu-` 交叉工具链、`qemu-system-aarch64`。

默认 `make` 只构建两个维护中的内核：`kernels/bare/kernel`（COXVBN 主内核）与 `kernels/openkernel`（独立 OpenKernel）。

```bash
make                        # 构建维护中的双内核（COXVBN 主内核 + OpenKernel）
make test                   # 运行 COXVBN 主内核的 QEMU 全量自检
make test-openkernel        # 运行 OpenKernel 串口启动检查
make verify-dual-kernel     # 运行双内核统一启动 ABI 契约验证
make coxvbn-reference       # 单独编译 kernels/coxvbn 历史早期 bring-up 参考源码
make run-coxvbn-reference   # 可选启动该历史参考镜像
```

## 发行版

- 最新正式发行版：[`v1.1.0`](https://github.com/110we/AArch64-Kernels/releases/tag/v1.1.0)（含双内核统一启动 ABI 契约、QEMU 校验器与 `SHA256SUMS.txt` 校验清单）。
