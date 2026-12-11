# 总系统跨仓库集成规范

## 使命
本仓库是 110we 项目群的系统级整合入口，负责架构、接口契约、组件版本锁定、集成测试和可复现发行。它不是要求所有源码物理合并成单体仓库。

## 项目群与责任
| 仓库 | 责任 | 集成方式 |
|---|---|---|
| `corecome-out` | COXVBN 主内核与开发历史 | 内核 ABI、系统调用、驱动/启动契约 |
| `corecome-systems` | 内核相关组织与历史资料 | 差异审计、经验证的模块迁移 |
| `opiu` | PRISM ONE 服务与管理应用 | 版本化 HTTP API、身份/权限契约 |
| `-` | KaliDroid Ops 候选主线 | HTTP、WebSocket、受控 CLI |
| `al` | KaliDroid 历史比较基线 | 逐文件审计后迁移 |
| `Cloud-Storage` | 私有资产与备份 | 带来源和校验的资产导入/导出 |
| `Termux-` | 终端与运维脚本 | 稳定 CLI、JSON 输出 |
| `110` | Android 爬虫工具 | 经授权的 API/文件交换 |
| `Apk` | 历代 APK 存档 | 版本元数据、签名与 SHA-256 |
| `zxc` | 私有凭据管理 | 只引用 secret ID，不传输秘密值 |
| `repository-archive` | 来源、分支、提交和整合审计 | 清单、来源证明、校验记录 |

## 统一互操作契约
每个跨仓库组件至少声明：
- component_id、owner_repo、version、source_commit
- 提供的 API/CLI/ABI、协议版本和兼容范围
- 输入/输出 schema、错误码、超时、重试与幂等规则
- 权限模型、数据分类、审计字段和秘密引用方式
- 构建、单元测试、契约测试和集成测试命令

## 推荐连接层
1. HTTP/REST + OpenAPI：服务间请求。
2. WebSocket：实时终端/事件流，必须定义消息 envelope 和鉴权。
3. CLI adapter：本机运维和自动化，统一退出码与 JSON 输出。
4. Artifact manifest：APK、镜像、归档和构建产物的来源/哈希/签名信息。
5. Kernel ABI：内核与系统运行时之间的稳定边界；尚未确定的部分标记为 planned。

## 集成规则
- 原仓库和原分支作为来源真相，不删除、不覆盖。
- 跨仓库改动通过独立分支和 PR；迁移前记录源 commit、路径、许可证和哈希。
- 不把凭据、会话、个人数据或运行时数据库复制进整合仓库。
- 所有接口先定义契约，再实现适配器，再跑契约测试。
- 状态只允许 verified / partial / unverified / planned，并附证据。
- 不因复制文件、添加 README 或创建分支而宣称集成完成。

## 交付阶段
- [ ] 完整仓库文件树与分支基线
- [ ] 各组件接口清单和版本矩阵
- [ ] KaliDroid 双仓库差异审计
- [ ] COXVBN 内核分支与启动/测试审计
- [ ] PRISM ONE API/Android/前端兼容性审计
- [ ] Cloud-Storage 资产与校验清单
- [ ] 统一身份、权限、审计和秘密引用契约
- [ ] 自动化构建、契约测试和端到端测试
- [ ] 可复现系统集成构建与发行

## 当前状态
Foundation only. This branch defines the integration contract; it does not claim that source migration, runtime wiring, or end-to-end validation has been completed.
