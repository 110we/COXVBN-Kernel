# COXVBN-OS 运行环境 (`env/`)

本目录将 **COXVBN-Kernel + COXVBN-OS** 所需的完整编译与运行环境打包进仓库，实现开箱即用。

## 包含内容

- `Dockerfile`：基于 `ubuntu:24.04`（QEMU 8.2.2 + GCC 13.3 + `e2fsprogs` + JDK 17），与 CI 黄金验证环境完全一致。
- `setup-env.sh`：跨平台环境检查与自动安装脚本（支持 `apt-get`、Android/AGY `pkg`、Homebrew）。
- `run-os.sh`：一键编译并启动 COXVBN-OS（支持本地 QEMU、CI 验收测试和 Docker 一键运行）。

## 快速使用

```bash
# 1. 检查当前环境是否齐全
bash env/setup-env.sh --check

# 2. 自动安装缺失的编译与 QEMU 运行环境
bash env/setup-env.sh

# 3. 一键编译并启动 COXVBN-OS（进入串口控制台）
bash env/run-os.sh

# 4. 或使用内置 Docker 环境零配置启动
bash env/run-os.sh --docker
```
