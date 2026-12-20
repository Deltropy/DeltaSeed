# DeltaSeed 路线图

DeltaSeed 为 Agent 和团队提供可部署、可扩展的多租户 SaaS 底座。现有版本包含账号、工作区、角色、邀请、API 密钥、用量和文件存储，并通过模块注册表提供身份扩展、SSO、AI、计费与出站 Webhook。以下里程碑按交付顺序排列。

## 1. 建立首个稳定发布基线（v0.1.0）

- [x] 让同一个运行镜像支持 SQLite 单容器、PostgreSQL 和 Redis 部署。在 CI 中启动真实服务，通过健康检查、首次管理员注册和用量接口验证镜像。
- [x] 将存储契约测试覆盖到 SQLite 和 PostgreSQL，验证工作区隔离与设置的并发更新。
- [x] 使用受限的应用角色验证 PostgreSQL 用量记录的行级安全（RLS）。
- [x] 验证从 StackSprout 升级并保留 SQLite 和 PostgreSQL 的账号、工作区、用量、文件与现有 API 密钥。
- [x] 从 SQLite 和 PostgreSQL 的数据库、文件和密钥备份恢复到独立实例并验证数据。
- [x] 从干净环境构建 wheel、前端包和部署包，验证校验和与安装。
- [x] 冒烟测试全部通过后发布首个稳定版本 [v0.1.0](https://github.com/DeltaRAG-Studio/DeltaSeed/releases/tag/v0.1.0)。

## 2. 提供一个可运行的 Agent 模块示例（v0.1.0）

- [x] 按现有模块注册表实现文本统计示例，覆盖路由、工作区权限、配置、概览页入口和用量记录。
- [x] 复用现有 API 密钥和存储接口，演示最小权限配置，并验证跨工作区隔离和关闭模块时的 404。
- [x] 记录启用模块、首次调用、查看用量和部署的步骤，并在 CI 中验证 Compose 部署后的调用和用量。

## 3. 验证团队部署和运营流程（v0.1.0）

- [x] 用可重复的测试覆盖企业 SSO 的试登录、邀请绑定及撤销，以及 Stripe 订阅变更、重复投递、乱序投递和取消。
- [x] 明确用量口径与失败重试的计量规则，覆盖流式请求中断与重复请求，确保界面统计与 CSV 一致。
- [x] 补齐多实例部署、升级和回滚说明，并演练从备份恢复数据库和文件。

## 4. Agent-First 扩展底座（v0.1.1）

- [x] **Agent 操作手册（`AGENTS.md`）**：单文件架构地图、扩展入口、租户隔离不变量与验证命令。
- [x] **租户隔离通用文档集合存储（`svc.collections` / `module_documents`）**：SQLite + PostgreSQL（含 RLS）双端一致的无 Schema 业务持久化，新增实体无需改动 `StorageBackend`。
- [x] **声明式 Feature 扩展**：支持模块通过 `Feature` 声明自定义 RBAC `permissions`、`api_scopes`、`blob_kinds` 与关系型 SQL 迁移（`SchemaMigration`），同时提供 `access.require_plan` 套餐门禁。
- [x] **前端品牌配置中心与产品模块注册表**：集中管理 `frontend/src/config/brand.ts` 与 `frontend/src/modules/registry.ts`，新增业务页面无需改动 `App.tsx` / `AppShell.tsx` 内部逻辑。
- [x] **全栈模块脚手架 CLI（`scripts/scaffold_module.py` / `make scaffold`）**：一键生成租户隔离后端 CRUD 路由、隔离测试与前端模块入口。

## 5. 生产级 SaaS 业务原语（v0.1.1）

- [x] **工作区审计日志（`svc.audit` + `/api/v1/audit`）**：不可变、租户隔离的操作审计轨迹，支持过滤分页且仅限工作区管理员查看。
- [x] **通用计量配额与套餐限额（`svc.entitlements` + `access.enforce_quota`）**：支持任意业务指标按天/按月/总量计量与超限 `HTTP 402`（`quota_exceeded`）拦截。
- [x] **租户隔离异步后台任务队列（`svc.jobs` + `/api/v1/jobs`）**：支持 `queued → running → succeeded / failed / cancelled` 生命周期、进度上报与任务取消。
- [x] **统一文件上传端点（`POST /api/v1/blobs`）与公开接口限流（`access.enforce_public_rate_limit`）**：支持模块声明 `blob_kinds` 的 CAS 上传/授权与匿名公开路由的 `HTTP 429` 防刷保护。
- [x] **出站 Webhook 模块（`DELTASEED_WEBHOOKS_ENABLED=1`）**：支持工作区订阅管理、HMAC-SHA256 签名、密钥加密落库、SSRF 防护、失败重试与投递日志。

## 6. Agent DX、类型同步与白标一致性（v0.1.1）

- [x] **OpenAPI → TypeScript 自动同步（`scripts/sync_api_types.py` / `make api-types`）**：导出 FastAPI 路径与 Pydantic 模型到 `frontend/src/api/openapi.generated.ts`，支持 `--check` 漂移检测。
- [x] **白标品牌一致性**：后端 `BrandConfig`（`DELTASEED_BRAND_NAME`、OpenAPI 标题、健康检查、邮件模板）与前端 `config/brand.ts` 保持同步。
- [x] **就绪体检 CLI（`deltaseed-doctor` / `make doctor`）**：支持 `--json` 输出，一键校验 Python、配置、存储、Feature 开关与前端构建产物。
- [x] **端到端参考 SaaS 蓝图（`examples/tickets_blueprint.py`）**：纳入自动化测试的完整工单模块范例，演示全部扩展原语协同工作。

检索、切片和向量索引由 [DeltaRAG](https://github.com/DeltaRAG-Studio/DeltaRAG) 提供。DeltaSeed 的扩展示例聚焦 SaaS 集成所需的模块接口。
