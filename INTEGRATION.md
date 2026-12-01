# 跨仓库协作说明

## 组件身份
- 项目：AArch64 内核相关源码组织与历史资料。
- 项目归类：COXVBN（主内核）、OpenKernel（独立内核）、RedLab（配套库）。
- 中央整合登记：`110we/COXVBN-system`
- 主内核开发来源：`110we/corecome-out`

## 协作规则
- bare-kernel 与 COXVBN 是同一主内核的历史名称；不得重复统计。
- OpenKernel 保持独立内核身份；RedLab 作为库管理。
- 迁移前比较本仓库与 corecome-out 的分支、提交、文件内容、构建入口和测试结果。
- 只迁移有明确归属且通过验证的内容；保留历史来源和 commit 追溯。

## 当前状态
- 已建立协作分支。
- 尚未完成与 corecome-out 的全量文件/历史对比。
- 本文件不代表代码已经合并。
