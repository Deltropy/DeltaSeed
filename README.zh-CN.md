<p align="center">
  <img src="frontend/public/deltaseed-logo.png" alt="DeltaSeed logo" width="128" height="128" />
</p>

# DeltaSeed

面向Agent的全栈SAAS平台低代码框架。

DeltaSeed 内置生产级 SaaS 所需的完整底座——账号、工作区、角色、邀请、API 密钥、用量计量、
内容寻址文件存储与部署方案开箱即用，让 Agent 和团队无需重复实现登录与租户体系，直接组装、
扩展并上线自己的产品。

用它当你下一个 SaaS 的第一次提交，而不是从空仓库开始。

由 [DeltaRAG Studio](https://github.com/DeltaRAG-Studio) 打造。

## 包含什么

**后端（FastAPI）**：邮箱密码 + Passkey（WebAuthn）+ OAuth 绑定、邮箱验证、会话 Cookie；
工作区与成员角色（admin/member/viewer/pending）、邀请链接、加入链接；
首个管理员引导、管理台用户管理、注册与会话策略、管理员令牌、白标品牌配置（`BrandConfig`）；
带作用域的 `ds_…` API 密钥（只落 SHA-256 摘要，支持模块声明自定义 Scope）；
**Agent / SaaS 扩展原语**：租户隔离通用文档集合存储（`svc.collection`）、关系型模块 SQL 迁移钩子（`SchemaMigration`）、
工作区审计日志（`svc.audit`）、按套餐计量配额与门禁（`svc.entitlements` / `require_plan` / `enforce_quota`）、
租户隔离异步任务队列（`svc.jobs`）、统一文件上传端点（`POST /api/v1/blobs`）与公开接口防刷限流；
按租户/用户/来源/模型记录的用量事件；内容寻址文件存储（本地磁盘或 S3 兼容）+ 按资源授权；
SQLite 默认、PostgreSQL 可选（含行级安全）；健康检查、`deltaseed-doctor` 体检 CLI、演示模式守卫、限流与 SSRF 防护。

**前端（React 19 + Vite + Tailwind 4）**：落地页与登录、注册、法律页、概览、成员目录、
用量看板（支持按天导出 CSV）、工作区设置（含 API 密钥管理）、集中品牌配置（`src/config/brand.ts`）、
产品模块注册表（`src/modules/registry.ts`）、OpenAPI 自动同步的 TypeScript 类型、7 种界面语言、明暗主题、可安装 PWA 外壳。
在「设置 → 关于」中可查看前端版本、服务端已启用的模块、许可证和更新日志。浏览器支持时，也可从此处安装应用。

**可选模块**：靠注册表控制，而不是靠注释说明。`src/deltaseed/features/registry.py`
声明每个可选能力的配置开关与路由工厂；未启用的模块根本不会挂载，路由是真的 404。
只有 `identity` 默认开启：

- `identity`（默认开启，`DELTASEED_IDENTITY_ENABLED=0` 可整体关闭）：邮箱与密码之外的
  登录能力——邮箱验证、密码重置、OAuth 提供方（GitHub、Google、自定义 OIDC）、Passkey，
  以及 OAuth 新账号的条款门禁。每一项各自降级：SMTP 未允许时密码重置直接 404。
  平台管理员在「设置 → 身份」里配置对外地址、OAuth 应用和 SMTP。
- `sso`（`DELTASEED_SSO_ENABLED=1`）：企业单点登录。每个工作区一个 OIDC 提供方，
  管理员配置后必须先试登录才能启用；首次登录需绑定邀请，之后可显式绑定已有账号；
  企业会话只在该工作区内有效，配置版本一变即失效，且无法进入平台管理。
- `ai`（`DELTASEED_AI_ENABLED=1`）：会话存储、OpenAI 兼容的
  `/api/v1/chat/completions`（含流式）、用量计量。
- `agent_example`（`DELTASEED_AGENT_EXAMPLE_ENABLED=1`）：从概览运行文本统计工具，或使用
  仅授予 `agent:example` 作用域的工作区 API 密钥调用。每次成功调用产生一条用量事件，
  模型 token 计数为零。启用方法和请求示例见 [Agent 示例](README.md#agent-example)。
- `billing`（`DELTASEED_BILLING_ENABLED=1`）：每个工作区一个 Stripe 订阅。管理员发起
  Checkout 或托管的 Billing Portal；价格来自配置，客户端只能指定套餐名。带签名的
  webhook 是唯一能改写付费套餐的入口，重投递是空操作，事件也无法把 Stripe 客户
  挪到别的工作区。两个 Stripe 密钥缺一则模块不挂载。
- `webhooks`（`DELTASEED_WEBHOOKS_ENABLED=1`）：工作区级出站 Webhook 管理，内置
  HMAC-SHA256 签名、密钥加密落库、SSRF 防护、失败重试与投递日志。

新增自己的业务模块可直接运行 `make scaffold NAME=<模块名>` 一键生成前后端骨架与隔离测试，
完整参考见 [AGENTS.md](AGENTS.md)、[ROADMAP.md](ROADMAP.md) 与 [`examples/tickets_blueprint.py`](examples/tickets_blueprint.py)。

SSO 需要知道 IdP 回调的源站：`DELTASEED_PUBLIC_BASE_URL=https://app.example.com`。
`DELTASEED_SSO_REQUIRED_PLAN`（默认 `enterprise`）决定哪些套餐可用 SSO，
置空表示所有套餐都可用。

对话用量优先采用模型服务上报的 token 数，包括零值。缺失的计数按请求上下文和已生成文本估算。
流式响应中断时，已收到输出或上报用量的请求会留下用量事件；此前失败的请求不会计入。
只有完整的回合会写入对话历史。重试会发起新的模型调用，两次都产生输出时分别计量。
用量页面和每日 CSV 使用相同的工作区、用户范围和 UTC 日期区间。

计费需要 `DELTASEED_STRIPE_SECRET_KEY`、`DELTASEED_STRIPE_WEBHOOK_SECRET`、
`DELTASEED_STRIPE_PRICES`（如 `team=price_123,enterprise=price_456`）以及同一个
`DELTASEED_PUBLIC_BASE_URL`；把 Stripe 的 webhook 指向
`POST /api/v1/billing/webhook`。订阅生效即授予对应套餐，订阅终止则回落到
`DELTASEED_BILLING_FREE_PLAN`（默认 `personal`）。安排在账期末取消时，订阅结束前仍保留
付费套餐。近期重复投递会去重，迟到的旧订阅事件也不会覆盖已记录的较新状态。

## 快速开始

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e .
deltaseed-api            # http://127.0.0.1:8000

cd frontend && pnpm install && pnpm dev   # 可选：前端热更新
```

空库首次注册的账号即平台管理员，因此在第一个账号存在之前请只绑定回环地址。

```bash
cp .env.example .env
docker compose up --build                 # SQLite，单容器
docker compose -f docker-compose.yml -f compose.postgres.yml --profile postgres up --build
```

## 开发与发布

开发里程碑与验收标准见[项目路线图](ROADMAP.md)。

```bash
make install                # 按锁文件安装后端与前端依赖
make dev                    # 后端热重载 + 前端 dev server
make scaffold NAME=tickets  # 一键生成租户隔离的全栈业务模块骨架
make api-types              # 从 FastAPI OpenAPI 同步生成前端 TypeScript 类型
make doctor                 # 检查运行环境、存储、模块配置与前端构建产物（支持 --json）
make smoke                  # 与 CI 完全一致的检查：ruff、pytest、typecheck、测试、构建、compose 校验
make release-check          # 检查是否具备打 tag 的条件
```

后端用 ruff（100 列）+ pytest（每个用例一个独立 SQLite 库）；前端用 strict TypeScript +
vitest。业务规则写在 `service.py`/`auth.py`，路由只做 HTTP 翻译；新的持久化必须走
`StorageBackend`，并同时提供 SQLite 与 PostgreSQL 实现。`pre-commit install` 会把 ruff
和前端 typecheck 挂到提交前。

版本遵循 SemVer，`CHANGELOG.md` 遵循 Keep a Changelog。推送 `vX.Y.Z` tag 会触发：
校验 → 推送多架构镜像到 GHCR → 打包 wheel/sdist、SPA 包、部署包与 `SHA256SUMS`
→ 从变更日志提取正文创建 GitHub Release。tag 与 `pyproject.toml` 版本不一致时发布直接失败。

## 配置

全部通过 `DELTASEED_*` 环境变量或 `deltaseed.yaml` 配置，完整清单见 [`.env.example`](.env.example)。
关键项：`DELTASEED_STORAGE_BACKEND`、`DELTASEED_POSTGRES_DSN`、`DELTASEED_POSTGRES_RLS_ENABLED`、
`DELTASEED_CACHE_BACKEND`、`DELTASEED_ALLOW_OPEN_SIGNUP`、`DELTASEED_SESSION_TTL_HOURS`、
`DELTASEED_BOOTSTRAP_TOKEN`、`DELTASEED_ADMIN_TOKEN`、`DELTASEED_MASTER_KEY`、`DELTASEED_AI_ENABLED`、
`DELTASEED_LLM_PROVIDER`、`DELTASEED_LLM_BASE_URL`、`DELTASEED_ALLOW_LOCAL_PROVIDER_URLS`、
`DELTASEED_BILLING_ENABLED`、`DELTASEED_STRIPE_SECRET_KEY`、`DELTASEED_STRIPE_WEBHOOK_SECRET`、
`DELTASEED_STRIPE_PRICES`、`DELTASEED_BILLING_FREE_PLAN`、`DELTASEED_WEBHOOKS_ENABLED`、
`DELTASEED_WEBHOOKS_ALLOW_LOCAL`、`DELTASEED_BRAND_NAME`。

## 目录

```
.github/workflows/      ci.yml（lint/测试/构建/冒烟）、release.yml（tag → 镜像与发布）
deploy/                 nginx 反代、systemd 单元、部署说明
scripts/                dev.sh（热重载）、smoke.sh（本地 CI）
src/deltaseed/        auth.py（RBAC）、identity.py、service.py、config.py、home_workspace.py
  features/             可选模块与注册表
  storage/              SQLite/PostgreSQL 后端、CAS、事件总线、租户上下文
  interfaces/           api.py、deps.py、routers/（auth/team/api_keys/usage/settings/system/blobs）
frontend/src/           App.tsx、components/layout、pages（landing/overview/people/usage/settings）、stores
```

## 安全提示

- 空库的第一个账号成为平台管理员；非回环绑定必须配置 `DELTASEED_BOOTSTRAP_TOKEN`。
- 密码使用 `cryptography` 的 PBKDF2；会话为服务端不透明令牌。
- API 密钥只显示一次，库里只存 SHA-256 摘要。
- 生产环境务必设置 `DELTASEED_MASTER_KEY`，否则密钥文件生成在数据库旁，必须一并备份。
- `DELTASEED_DEMO_MODE=1` 会拦截写操作，适合公开预览实例。

## 范围之外

文档解析、切片、向量化、向量检索、双时态版本、MCP 连接器、基准测试，以及"和文档对话"的体验
刻意没有纳入 DeltaSeed。它专注于 DeltaSeed 的 SaaS 底座；检索增强场景请使用
[DeltaRAG Studio](https://github.com/DeltaRAG-Studio/DeltaRAG) 的知识引擎。

## 许可

Apache-2.0，与上游一致。见 [LICENSE](LICENSE)。
