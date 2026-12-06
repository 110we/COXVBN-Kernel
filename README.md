# COXVBN 内核项目

本仓库用于维护 COXVBN 内核项目及其相关代码。

## 项目分类

| 名称 | 对外定位 |
|---|---|
| **COXVBN** | 主内核项目 |
| **OpenKernel** | 独立的 AArch64 内核项目 |
| **RedLab** | 配套库，不属于可启动内核 |

## 名称说明

历史名称 `bare-kernel` 与 `COXVBN` 指向同一主内核代码库，是同一项目在不同阶段使用的名称，不代表两个独立内核。

## 项目边界

- COXVBN 是本仓库的主内核项目。
- OpenKernel 保持独立项目身份。
- RedLab 按库管理，不计入内核数量。
- 项目介绍仅展示名称和总体定位；内部实现、具体架构、配置及未公开资料不在此页面披露。

## 维护原则

以实际源码、分支和可复现的构建/测试结果判断项目状态。未运行或未通过验证的项目，不标记为已完成。

## 使用方法

依赖：bash、python3（部分自检还需要 java；裸机编译/运行需 AArch64 工具链与 QEMU）。
```bash
make build           # 编译 Java 服务
make kernel          # 编译 AArch64 裸机内核
make kernel-test     # QEMU 启动并跑 P0/M5 断言
make test            # 全部集成与安全自检
make desktop         # 启动图形桌面 (:8080)
make app-manager     # 启动多平台应用管理端口 (:8081: Linux / Windows .exe / Android .apk)
make toolkit         # 启动安全与运维工具箱端口 (:8082)
make services        # 一键同时启动 8080 / 8081 / 8082 三端口
make desktop-test    # 运行 8080 / 8081 / 8082 单元测试
```
