# 仓库入口。make test 跑全部自检；make kernel 编裸机内核。
JAVA ?= java
HOST ?= 127.0.0.1
DESKTOP_PORT ?= 8080
APPS_PORT ?= 8081
TOOLKIT_PORT ?= 8082

.PHONY: all help build test test-netos test-security test-astra test-compat \
        test-smoke test-failure kernel kernel-size kernel-test kernel-m4 \
        os-run os-bundle desktop desktop-test app-manager toolkit services \
        services-test env-check env-setup clean

help:
	@echo "COXVBN-Kernel & COXVBN-OS 常用目标:"
	@echo "  make build          编译 Java 层服务"
	@echo "  make test           运行全部 Java/Python 集成与安全自检"
	@echo "  make kernel         编译 AArch64 裸机内核 (kernel/build/kernel.bin)"
	@echo "  make kernel-size    显示裸机内核 ELF 各段体积"
	@echo "  make kernel-test    在 QEMU 中启动裸机内核并执行 P0/M5 断言"
	@echo "  make kernel-m4      在 QEMU 中执行 M4 (EL0 init -> shell) 验收"
	@echo "  make os-run         一键编译并在 QEMU 中启动 COXVBN-OS"
	@echo "  make os-bundle      打包完整的 COXVBN-OS 1.0 系统发行包 (out/)"
	@echo "  make desktop        启动图形化桌面端口 (http://127.0.0.1:8080)"
	@echo "  make app-manager    启动多平台应用管理端口 (http://127.0.0.1:8081)"
	@echo "  make toolkit        启动安全与渗透工具箱端口 (http://127.0.0.1:8082)"
	@echo "  make services       一键同时启动 8080/8081/8082 三端口服务"
	@echo "  make desktop-test   运行桌面、应用管理与工具箱单元测试"
	@echo "  make services-test  运行 8081/8082 服务端口单元测试"
	@echo "  make env-check      检查本地编译与 QEMU 运行环境"
	@echo "  make env-setup      自动安装本地编译与 QEMU 运行环境"
	@echo "  make clean          清理构建产物"

all: build

build:
	bash tools/build/build.sh

test-netos: build
	python3 tests/integration/selftest.py 18130

test-security: build
	python3 tests/security/security_test.py 18210

test-astra: build
	python3 tests/integration/astra_selftest.py 18410

test-compat: build
	python3 tests/integration/selftest.py 18510
	KERNEL_MAIN=services.astra.compat.CompatMain python3 tests/integration/selftest.py 18511
	KERNEL_MAIN=services.astra.compat.CompatMain python3 tests/security/security_test.py 18512

# 防漂移：面/路由/信封的契约快照
test-smoke: build
	python3 tests/integration/server_smoke.py

# 失败路径：端口竞态、空令牌、强杀残留、拼错档位
test-failure: build
	python3 tests/integration/failure_test.py

kernel:
	$(MAKE) -C kernel

kernel-size:
	$(MAKE) -C kernel size

kernel-test:
	$(MAKE) -C kernel test

kernel-m4:
	$(MAKE) -C kernel test-m4

os-run:
	bash env/run-os.sh

os-bundle:
	bash scripts/build-release.sh

desktop:
	python3 desktop/server.py --host $(HOST) --port $(DESKTOP_PORT) --apps-port $(APPS_PORT) --toolkit-port $(TOOLKIT_PORT)

app-manager:
	python3 desktop/app_manager.py --host $(HOST) --port $(APPS_PORT) --desktop-port $(DESKTOP_PORT) --toolkit-port $(TOOLKIT_PORT)

toolkit:
	PYTHONPATH=. python3 toolbridge/toolkit_server.py --host $(HOST) --port $(TOOLKIT_PORT) --desktop-port $(DESKTOP_PORT) --apps-port $(APPS_PORT)

services:
	python3 scripts/start-services.py --host $(HOST) --desktop-port $(DESKTOP_PORT) --apps-port $(APPS_PORT) --toolkit-port $(TOOLKIT_PORT)

services-test:
	PYTHONPATH=. python3 -m unittest desktop/test_app_manager.py toolbridge/test_toolkit.py -v

desktop-test:
	PYTHONPATH=. python3 -m unittest desktop/test_desktop.py desktop/test_app_manager.py toolbridge/test_toolkit.py -v

env-check:
	bash env/setup-env.sh --check

env-setup:
	bash env/setup-env.sh

test: test-netos test-security test-astra test-compat test-smoke test-failure

clean:
	rm -rf out
	$(MAKE) -C kernel clean
