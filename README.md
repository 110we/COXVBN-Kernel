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

## 使用方法

依赖：aarch64-linux-gnu- 交叉工具链、qemu-system-aarch64。
```bash
make               # 编译三套内核
make run-coxvbn    # QEMU 启动 COXVBN 主内核
make run-openkernel
make run-bare
make test          # bare 的 M0–M4 断言自检
```

## 发行版

- 最新正式发行版：[`v1.0.0`](https://github.com/110we/AArch64-Kernels/releases/tag/v1.0.0)（含完整发行包与 `SHA256SUMS.txt` 校验清单）。
