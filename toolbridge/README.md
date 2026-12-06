# 工具桥（Toolbridge）

工具桥：把外部工具与原生二进制接入能力模型的注册、探测、依赖管理与审计启动。

## 安全评估与运维工具箱服务（端口 `8082`）

- 源码：`toolbridge/catalog.py`、`toolbridge/toolkit_server.py`、`toolbridge/ui/index.html`
- 收录 6 大类常见开源工具：信息收集与网络探测（`recon`）、Web 与 API 安全评估（`web`）、抓包与流量分析（`sniffing`）、密码学与认证审计（`crypto`）、二进制分析与调试（`binary`）、系统审计与网络排障（`audit`）。
- 安全边界：
  - 仅允许白名单注册表内的包名，禁止任意命令注入（全部以参数数组调用，不使用 `shell=True`）。
  - 安装前强制要求显式授权确认（`authorized=true`），默认 `dry_run` 生成命令计划，全部操作记入 `/api/audit` 审计日志。

## 启动与测试

```bash
make toolkit        # 启动安全与运维工具箱端口 (:8082)
make services-test  # 运行 8081 与 8082 端口单元测试
```
