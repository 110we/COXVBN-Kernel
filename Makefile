# 统一入口：只做分发，不包含任何项目自身的构建逻辑。
# 每个项目在自己的目录中独立构建，互不依赖。
T ?=

.PHONY: help kernel aarch64 system

help:
	@echo "内核统一仓库入口（各项目互相独立）:"
	@echo "  make kernel  T=<目标>   -> make -C COXVBN-Kernel <目标>   (例: T=kernel-test)"
	@echo "  make aarch64 T=<目标>   -> make -C AArch64-Kernels <目标> (例: T=verify-dual-kernel)"
	@echo "  make system             -> python3 COXVBN-system/scripts/validate_contracts.py"
	@echo "各项目详细用法见对应目录 README.md"

kernel:
	$(MAKE) -C COXVBN-Kernel $(T)

aarch64:
	$(MAKE) -C AArch64-Kernels $(T)

system:
	cd COXVBN-system && python3 scripts/validate_contracts.py
