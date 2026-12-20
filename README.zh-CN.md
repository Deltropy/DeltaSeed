<p align="center">
  <img src="docs/deltaseed-cover.jpg" alt="DeltaSeed — 面向 Agent 的全栈 SaaS 平台低代码框架" width="100%" />
</p>

<p align="center">
  <img src="frontend/public/deltaseed-logo.png" alt="DeltaSeed logo" width="84" height="84" />
</p>

<h1 align="center">DeltaSeed</h1>

<p align="center">
  <strong>面向 Agent 的全栈 SaaS 平台低代码框架。</strong>
</p>

<p align="center">
  <a href="README.md">English</a> · 简体中文 · <a href="ROADMAP.md">路线图</a> · <a href="AGENTS.md">AGENTS.md</a> · <a href="CHANGELOG.md">更新日志</a>
</p>

<p align="center">
  <a href="https://github.com/Deltropy/DeltaSeed/releases"><img src="https://img.shields.io/github/v/release/Deltropy/DeltaSeed?style=flat-square&color=10b981" alt="Release" /></a>
  <a href="https://github.com/Deltropy/DeltaSeed/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/Deltropy/DeltaSeed/ci.yml?branch=main&style=flat-square&label=CI" alt="CI" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-Apache_2.0-blue?style=flat-square" alt="License" /></a>
  <br />
  <img src="https://img.shields.io/badge/Python-3.11+-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.11+" />
  <img src="https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI" />
  <img src="https://img.shields.io/badge/React-19-61DAFB?style=flat-square&logo=react&logoColor=111827" alt="React 19" />
  <img src="https://img.shields.io/badge/TypeScript-Strict-3178C6?style=flat-square&logo=typescript&logoColor=white" alt="TypeScript" />
  <img src="https://img.shields.io/badge/Vite-6-646CFF?style=flat-square&logo=vite&logoColor=white" alt="Vite" />
  <img src="https://img.shields.io/badge/Tailwind_CSS-4-06B6D4?style=flat-square&logo=tailwindcss&logoColor=white" alt="Tailwind CSS 4" />
  <img src="https://img.shields.io/badge/SQLite_%7C_PostgreSQL-RLS-336791?style=flat-square&logo=postgresql&logoColor=white" alt="SQLite & PostgreSQL" />
  <img src="https://img.shields.io/badge/Redis-Optional-DC382D?style=flat-square&logo=redis&logoColor=white" alt="Redis" />
  <img src="https://img.shields.io/badge/Docker-Multi--Arch-2496ED?style=flat-square&logo=docker&logoColor=white" alt="Docker" />
</p>

---

DeltaSeed 内置生产级多租户 SaaS 所需的完整底座——账号、工作区、角色权限、邀请体系、API 密钥、用量计量、内容寻址文件存储、SaaS 业务原语与容器部署方案开箱即用，让 **AI Coding Agent 和研发团队**无需重复造登录与多租户轮子，直接组装、扩展并上线自己的产品。

用它作为你下一个 SaaS 的第一次提交，而不是从空仓库开始。

由 [Deltropy](https://github.com/Deltropy) 打造。

## 核心能力

### 后端（FastAPI）

| 能力域 | 内置内容 |
| --- | --- |
| **账号体系** | 邮箱密码、Passkey（WebAuthn）、OAuth 绑定、邮箱验证、密码重置验证码、带 TTL 的服务端会话 Cookie |
| **多租户工作区** | 工作区管理、成员角色（`admin` / `member` / `viewer` / `pending`）、工作区切换、邀请链接、加入链接、工作区策略 |
| **平台治理** | 首个管理员引导、平台用户 CRUD、访问封禁与申诉流程、注册/会话策略、管理员令牌、白标 `BrandConfig` |
| **API 密钥** | 带作用域的 `ds_…` 密钥、仅存 SHA-256 摘要、按工作区吊销、最近使用时间追踪、支持模块声明自定义 Scope |
| **SaaS 业务原语** | 租户隔离通用文档集合存储（`svc.collection`）、幂等 SQL 迁移钩子（`SchemaMigration`）、工作区审计日志（`svc.audit`）、按套餐计量配额与门禁（`svc.entitlements`）、异步后台任务队列（`svc.jobs`）、公开接口防刷限流 |
| **用量计量** | 按租户/用户/来源/模型记录 token 与业务用量事件、聚合汇总接口、每日 CSV 导出 |
| **文件存储** | 内容寻址存储 CAS（本地磁盘或 S3 兼容）、统一文件上传端点（`POST /api/v1/blobs`）、按资源类型与租户 ACL 授权 |
| **存储引擎** | 默认零依赖 SQLite（WAL 模式）；生产环境可选 PostgreSQL + 行级安全（RLS） |
| **运维安全** | 健康检查与基础设施接口、体检 CLI（`deltaseed-doctor`）、演示模式只读守卫、限流与 SSRF 防护 |

### 前端（React 19 + Vite + Tailwind CSS 4）

- **认证与外壳**：落地页与登录、分步注册、法律条款页、配置驱动的侧边栏外壳套件（`components/shell`）、⌘K 命令面板、工作区切换器、明暗主题、7 种界面语言、可安装 PWA。
- **核心页面**：概览、成员目录、用量看板（支持按天导出 CSV）、分页式设置中心（`个人资料`、`工作区`、`API 密钥`、`用户管理`、`身份配置`、`关于`）。
- **面向 Agent 的低代码扩展**：集中品牌配置（`frontend/src/config/brand.ts`）、产品模块注册表（`frontend/src/modules/registry.ts`）、OpenAPI 自动同步的 TypeScript 类型（`frontend/src/api/openapi.generated.ts`）。

## 可选模块

所有可选能力通过声明式注册表（`src/deltaseed/features/registry.py`）管理：未启用的模块不会挂载路由，访问时真实返回 `404`。

| 模块 | 开关 | 能力说明 |
| --- | --- | --- |
| `identity` | 默认开启（`DELTASEED_IDENTITY_ENABLED=0` 可关闭） | 登录增强：邮箱验证、密码重置、OAuth（GitHub、Google、自定义 OIDC）、Passkey 及 OAuth 新账号条款门禁，在**设置 → 身份**中配置。 |
| `sso` | `DELTASEED_SSO_ENABLED=1` | 企业单点登录：每个工作区独立 OIDC 提供方，必须先试登录再启用，支持邀请绑定、显式账号关联与工作区隔离会话。 |
| `ai` | `DELTASEED_AI_ENABLED=1` | 对话存储、OpenAI 兼容 `/api/v1/chat/completions`（支持流式）、模型预设、SSRF 出口校验与 token 计量。 |
| `agent_example` | `DELTASEED_AGENT_EXAMPLE_ENABLED=1` | 文本统计示例模块，含概览页入口、`agent:example` 最小权限 API 密钥及零 token 用量记录。 |
| `billing` | `DELTASEED_BILLING_ENABLED=1` | 工作区级 Stripe Checkout 与托管 Billing Portal；仅签名且幂等的 webhook 可变更付费套餐（需配置双密钥）。 |
| `webhooks` | `DELTASEED_WEBHOOKS_ENABLED=1` | 工作区级出站 Webhook 管理：HMAC-SHA256 签名、`SecretBox` 加密落库、SSRF 防护、失败重试与投递日志。 |

```bash
DELTASEED_AI_ENABLED=1 DELTASEED_LLM_BASE_URL=https://api.openai.com/v1 \
DELTASEED_LLM_API_KEY=sk-... deltaseed-api
curl -s localhost:8000/api/v1/system/health | python3 -m json.tool
```

### Agent 研发工作流与脚手架

DeltaSeed 专为 AI Coding Agent 快速交付垂直 SaaS 业务设计，新增模块无需侵入核心框架代码：

1. **先读 [`AGENTS.md`](AGENTS.md)**：单文件掌握目录地图、扩展契约、多租户隔离不变量与验证命令。
2. **一键生成全栈业务模块**：
   ```bash
   make scaffold NAME=tickets
   ```
   自动生成租户隔离 CRUD 路由（基于 `svc.collection`）、跨工作区隔离 pytest 与前端 `ProductModule` 骨架。
3. **声明式注册能力**：在 `src/deltaseed/features/registry.py` 的 `Feature` 上声明 `permissions`、`api_scopes`、`blob_kinds`、`migrations`，并在 `frontend/src/modules/registry.ts` 注册前端模块。
4. **同步类型与体检**：
   ```bash
   make api-types   # FastAPI OpenAPI -> frontend/src/api/openapi.generated.ts
   make doctor      # 一键检查环境、存储、模块开关与前端构建（支持 --json）
   ```

完整端到端范例见 [`examples/tickets_blueprint.py`](examples/tickets_blueprint.py)（纳入 CI 测试，完整演示集合存储、SQL 迁移、套餐配额、审计日志、异步任务、附件上传与 Webhook 通知的协同写法）。

### Agent 示例模块

使用 `DELTASEED_AGENT_EXAMPLE_ENABLED=1` 启动后，可在**概览 → Agent 示例**直接体验，或创建仅含 `agent:example` 作用域的 API 密钥通过接口调用：

```bash
curl -fsS "$DELTASEED_URL/api/v1/workspaces/$WORKSPACE_ID/agent-example/text-stats" \
  -H "Authorization: Bearer $API_KEY" \
  -H 'Content-Type: application/json' \
  -d '{"text":"hello\nworld"}'
# {"characters":11,"lines":2}
```

### 企业 SSO 与 Stripe 计费

- **企业 SSO**：配置 `DELTASEED_SSO_ENABLED=1` 与 `DELTASEED_PUBLIC_BASE_URL=https://app.example.com`；`DELTASEED_SSO_REQUIRED_PLAN`（默认 `enterprise`，置空表示全部套餐可用）控制套餐门槛。
- **Stripe 计费**：配置 `DELTASEED_BILLING_ENABLED=1`、`DELTASEED_STRIPE_SECRET_KEY`、`DELTASEED_STRIPE_WEBHOOK_SECRET`、`DELTASEED_STRIPE_PRICES="team=price_123,enterprise=price_456"` 及 `DELTASEED_PUBLIC_BASE_URL`，并将 Stripe webhook 指向 `POST /api/v1/billing/webhook`。

## 快速开始

### 本地开发

```bash
# 1. 后端（Python 3.11+）
python -m venv .venv && source .venv/bin/activate
pip install -e .
deltaseed-api            # http://127.0.0.1:8000

# 2. 前端开发服务器（可选；后端也直接托管构建后的 SPA）
cd frontend && pnpm install && pnpm dev
```

空库首次注册的账号即成为平台管理员，因此在首个管理员创建前请保持回环地址绑定（或设置 `DELTASEED_BOOTSTRAP_TOKEN`）。

### Docker Compose

```bash
cp .env.example .env
docker compose up --build                                                     # SQLite 单容器
docker compose -f docker-compose.yml -f compose.postgres.yml --profile postgres up --build
```

多副本部署（共享 PostgreSQL、Redis 与 S3 兼容存储）、滚动升级与备份恢复见 [`deploy/README.md`](deploy/README.md)。

## 开发与发布

```bash
make install                # 按锁文件安装后端与前端依赖
make dev                    # 后端热重载 + 前端 Vite 开发服务
make scaffold NAME=tickets  # 一键生成租户隔离的全栈业务模块骨架
make api-types              # 同步 FastAPI OpenAPI Schema 到 TypeScript
make doctor                 # 环境、存储、模块与前端产物就绪体检（支持 --json）
make smoke                  # 与 CI 完全一致的本地检查：ruff、pytest、typecheck、测试、构建、compose
make release-check          # 发版前一致性校验
```

版本遵循 SemVer，[`CHANGELOG.md`](CHANGELOG.md) 遵循 Keep a Changelog。推送 `vX.Y.Z` tag 会自动触发 CI 校验、GHCR 多架构镜像发布、wheel/sdist/SPA/部署包与 `SHA256SUMS` 打包，并自动提取变更日志创建 GitHub Release。详见 [`CONTRIBUTING.md`](CONTRIBUTING.md)。

## 配置说明

所有配置均支持 `DELTASEED_*` 环境变量或 `deltaseed.yaml`，完整列表见 [`.env.example`](.env.example)。

| 环境变量 | 默认值 | 说明 |
| --- | --- | --- |
| `DELTASEED_STORAGE_BACKEND` | `sqlite` | 多实例部署时设为 `postgres` |
| `DELTASEED_POSTGRES_DSN` | — | 使用 PostgreSQL 时必填 |
| `DELTASEED_POSTGRES_RLS_ENABLED` | `false` | 开启 PostgreSQL 按租户行级安全（RLS） |
| `DELTASEED_CACHE_BACKEND` | `memory` | 多进程/多副本部署时设为 `redis` |
| `DELTASEED_ALLOW_OPEN_SIGNUP` | `true` | 关闭后仅允许通过邀请注册 |
| `DELTASEED_SESSION_TTL_HOURS` | `168` | 会话 Cookie 有效期（小时） |
| `DELTASEED_BOOTSTRAP_TOKEN` | — | 公网环境创建首个管理员所需的一次性令牌 |
| `DELTASEED_ADMIN_TOKEN` | — | 平台管理接口静态令牌 |
| `DELTASEED_MASTER_KEY` | 自动生成密钥文件 | 加密存储第三方 Provider 与 Webhook 密钥 |
| `DELTASEED_BRAND_NAME` | `DeltaSeed` | 白标品牌名（用于 API 标题、健康检查与系统邮件） |
| `DELTASEED_IDENTITY_ENABLED` | `true` | 登录增强模块（邮箱验证、密码重置、OAuth、Passkey） |
| `DELTASEED_SSO_ENABLED` | `false` | 开启工作区企业 OIDC SSO |
| `DELTASEED_AI_ENABLED` | `false` | 开启可选 AI 对话模块 |
| `DELTASEED_LLM_PROVIDER` | `openai_compat` | `openai_compat`、`deepseek`、`ollama`、`vllm` 或 `none` |
| `DELTASEED_ALLOW_LOCAL_PROVIDER_URLS` | `true` | 设为 `false` 可禁止访问内网/回环模型地址 |
| `DELTASEED_BILLING_ENABLED` | `false` | 开启 Stripe 计费模块（需同时配置双密钥） |
| `DELTASEED_BILLING_FREE_PLAN` | `personal` | 付费订阅结束后的回落套餐 |
| `DELTASEED_WEBHOOKS_ENABLED` | `false` | 开启工作区出站 Webhook 模块 |
| `DELTASEED_WEBHOOKS_ALLOW_LOCAL` | `false` | 是否允许内网 Webhook 目标（默认关闭以防 SSRF） |

## 项目结构

```text
AGENTS.md                  Agent 操作手册：架构地图、扩展规则与安全不变量
ROADMAP.md                 多阶段项目路线图与已完成里程碑
examples/                  纳入 CI 测试的参考 SaaS 蓝图（tickets_blueprint.py）
.github/workflows/         ci.yml（lint/测试/构建/冒烟）、release.yml（tag -> GHCR + Release）
deploy/                    nginx 反代、systemd 单元、多副本运维手册
scripts/                   dev.sh、smoke.sh、scaffold_module.py、sync_api_types.py
src/deltaseed/
  auth.py                  多租户 RBAC：用户、会话、工作区、邀请、Passkey
  config.py                Pydantic 配置模型与 DELTASEED_* 环境变量覆盖
  service.py               应用门面（注入所有路由）
  doctor.py                环境与就绪体检 CLI（deltaseed-doctor）
  engine/                  api_keys、audit、entitlements、jobs、usage、demo_mode
  features/                可选模块与注册表（identity、sso、ai、agent_example、billing、webhooks）
  storage/                 SQLite + PostgreSQL 后端、集合存储、SQL 迁移、CAS、事件总线
  interfaces/
    api.py                 FastAPI 应用工厂、路由挂载与 SPA 托管
    deps.py                鉴权与租户解析、套餐/配额门禁、公开路由限流
    routers/               auth、team、api_keys、usage、audit、jobs、settings、system、blobs
frontend/src/
  config/brand.ts          集中品牌名称、Logo、首页路由与仓库地址
  modules/registry.ts      ProductModule 注册表（路由、导航、标题与 ⌘K 命令）
  api/openapi.generated.ts OpenAPI 自动同步的 TypeScript 路径与类型
  components/shell         配置驱动的应用外壳套件
  components/settings      可复用分页设置套件
  pages/                   landing、overview、people、usage、settings、sso
```

## 安全与边界

- **安全基线**：PBKDF2/scrypt 密码哈希、服务端不透明会话、仅展示一次的 SHA-256 API 密钥、`DELTASEED_MASTER_KEY` 静态加密、SSRF 出口防护及演示模式只读守卫（`DELTASEED_DEMO_MODE=1`）。详见 [`SECURITY.md`](SECURITY.md)。
- **范围边界**：文档解析、切片、向量化、向量检索、双时态版本与 RAG 评测基准均归属 [DeltaRAG](https://github.com/Deltropy/DeltaRAG)；DeltaSeed 专注于可复用的多租户 SaaS 底座与 Agent 扩展能力。

## 开源许可

Apache-2.0，详见 [`LICENSE`](LICENSE)。
