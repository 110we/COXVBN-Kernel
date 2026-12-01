# 两个维护中的 AArch64 内核统一入口。
# bare 是 COXVBN 主内核；openkernel 是独立 OpenKernel。
# kernels/coxvbn 是历史早期 bring-up 参考源码，不计为第三个维护内核。
CROSS ?= aarch64-linux-gnu-
QEMU  ?= qemu-system-aarch64
QEMUFLAGS := -M virt,gic-version=2 -cpu cortex-a53 -display none -monitor none

.PHONY: all bare openkernel coxvbn-reference coxvbn clean test test-openkernel \
        run-bare run-openkernel run-coxvbn-reference run-coxvbn

# 默认构建只覆盖两个维护中的内核。
all: bare openkernel

bare:
	$(MAKE) -C kernels/bare/kernel CROSS=$(CROSS)

openkernel:
	$(MAKE) -C kernels/openkernel CROSS_COMPILE=$(CROSS)

# 历史 COXVBN bring-up 参考代码：保留独立构建入口，供模块比较与移植审查。
coxvbn-reference:
	$(MAKE) -C kernels/coxvbn CROSS=$(CROSS)

# 兼容旧脚本；新文档统一使用 coxvbn-reference。
coxvbn: coxvbn-reference

test: bare
	$(MAKE) -C kernels/bare/kernel test

test-openkernel: openkernel
	@rm -f /tmp/openkernel.log
	@timeout 15 $(QEMU) $(QEMUFLAGS) -serial file:/tmp/openkernel.log -kernel kernels/openkernel/build/openkernel.elf || true
	@cat /tmp/openkernel.log
	@grep -q "OpenKernel: independent AArch64 kernel entry reached." /tmp/openkernel.log

run-bare: bare
	$(QEMU) $(QEMUFLAGS) -serial stdio -kernel kernels/bare/kernel/build/kernel.bin

run-openkernel: openkernel
	$(QEMU) $(QEMUFLAGS) -serial stdio -kernel kernels/openkernel/build/openkernel.elf

run-coxvbn-reference: coxvbn-reference
	$(QEMU) $(QEMUFLAGS) -serial stdio -kernel kernels/coxvbn/build/coxvbn.elf

# Deprecated compatibility alias for historical scripts.
run-coxvbn: run-coxvbn-reference

clean:
	$(MAKE) -C kernels/bare/kernel clean
	$(MAKE) -C kernels/coxvbn clean
	$(MAKE) -C kernels/openkernel clean
