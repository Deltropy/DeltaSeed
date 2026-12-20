<p align="center">
  <img src="docs/deltaseed-cover.jpg" alt="DeltaSeed — Agent-oriented full-stack low-code framework for SaaS platforms" width="100%" />
</p>

<p align="center">
  <img src="frontend/public/deltaseed-logo.png" alt="DeltaSeed logo" width="84" height="84" />
</p>

<h1 align="center">DeltaSeed</h1>

<p align="center">
  <strong>An agent-oriented full-stack low-code framework for SaaS platforms.</strong>
</p>

<p align="center">
  English · <a href="README.zh-CN.md">简体中文</a> · <a href="ROADMAP.md">Roadmap</a> · <a href="AGENTS.md">AGENTS.md</a> · <a href="CHANGELOG.md">Changelog</a>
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

DeltaSeed ships the production foundation every multi-tenant SaaS needs — accounts, workspaces, roles, invitations, API keys, usage metering, content-addressed file storage, SaaS business primitives, and deployment — so **AI coding agents and small teams** can assemble, extend, and launch real products without rebuilding auth and tenancy.

Use it as the first commit of your next SaaS instead of starting from an empty repository.

Built by [Deltropy](https://github.com/Deltropy).

## What You Get

### Backend (FastAPI)

| Area | Included |
| --- | --- |
| **Accounts** | Email + password, Passkey (WebAuthn), OAuth binding, email verification, password reset codes, server-side session cookies with TTL |
| **Tenancy** | Workspaces, membership roles (`admin` / `member` / `viewer` / `pending`), switching, invite links, join links, per-workspace policy |
| **Platform** | First-admin bootstrap, admin user CRUD, access moderation with appeals, signup/session policy, admin token, white-label `BrandConfig` |
| **API Keys** | Scoped `ds_…` keys, SHA-256 digest storage, per-workspace revocation, last-used tracking, module-declared scopes |
| **SaaS Primitives** | Tenant-scoped document collection store (`svc.collection`), idempotent SQL migrations (`SchemaMigration`), workspace audit log (`svc.audit`), metered plan quotas (`svc.entitlements`), async background jobs (`svc.jobs`), public route rate limiter |
| **Usage** | Token & metered usage events per tenant/user/source/model, aggregated summary API, daily CSV export |
| **Files** | Content-addressed blob store (local disk or S3-compatible), unified upload (`POST /api/v1/blobs`), per-resource ACLs |
| **Storage** | SQLite (WAL) by default; PostgreSQL with optional per-tenant Row-Level Security (RLS) for production |
| **Ops** | Health & infrastructure endpoints, readiness CLI (`deltaseed-doctor`), demo-mode guards, rate limiting, SSRF guard |

### Frontend (React 19 + Vite + Tailwind CSS 4)

- **Auth & Shell**: Landing and sign-in, multi-step registration, legal pages, floating sidebar shell kit (`components/shell`), ⌘K command palette, workspace switcher, light/dark themes, seven UI locales, installable PWA shell.
- **Core Pages**: Overview, member directory, usage dashboard with daily CSV export, tabbed settings kit (`Profile`, `Workspace`, `API Keys`, `Users`, `Identity`, `About`).
- **Agent-Friendly Extensibility**: Centralized brand config (`frontend/src/config/brand.ts`), pluggable product module registry (`frontend/src/modules/registry.ts`), and OpenAPI-synced TypeScript definitions (`frontend/src/api/openapi.generated.ts`).

## Optional Modules

Modules live behind a declarative registry (`src/deltaseed/features/registry.py`), not behind comments. Anything disabled is never mounted, so disabled routes genuinely return `404`.

| Module | Flag | What It Adds |
| --- | --- | --- |
| `identity` | On by default (`DELTASEED_IDENTITY_ENABLED=0` to disable) | Sign-in extras: email verification, password reset, OAuth providers (GitHub, Google, custom OIDC), passkeys, and the OAuth terms gate. Managed under **Settings → Identity**. |
| `sso` | `DELTASEED_SSO_ENABLED=1` | Enterprise SSO: one OIDC provider per workspace, test-before-enable, invitation-bound first sign-in, explicit account linking, and workspace-scoped sessions. |
| `ai` | `DELTASEED_AI_ENABLED=1` | Conversation storage, OpenAI-compatible `/api/v1/chat/completions` (streaming & non-streaming), provider presets, SSRF endpoint guard, and token metering. |
| `agent_example` | `DELTASEED_AGENT_EXAMPLE_ENABLED=1` | Minimal text statistics tool with Overview UI, scoped API key (`agent:example`), and zero-token usage metering. |
| `billing` | `DELTASEED_BILLING_ENABLED=1` | Per-workspace Stripe Checkout and Billing Portal; signed, idempotent webhook as the sole writer of paid plans. Requires both Stripe keys. |
| `webhooks` | `DELTASEED_WEBHOOKS_ENABLED=1` | Workspace-managed outbound webhooks with HMAC-SHA256 signing, `SecretBox`-encrypted secrets, SSRF guard, retries, and delivery logs. |

```bash
DELTASEED_AI_ENABLED=1 DELTASEED_LLM_BASE_URL=https://api.openai.com/v1 \
DELTASEED_LLM_API_KEY=sk-... deltaseed-api
curl -s localhost:8000/api/v1/system/health | python3 -m json.tool
```

### Agent Workflow & Scaffolding

DeltaSeed is designed so AI coding agents can ship new SaaS verticals in minutes without editing core framework files:

1. **Read [`AGENTS.md`](AGENTS.md)** for the full architecture map, extension contracts, and tenant-isolation invariants.
2. **Scaffold a full-stack module** in one command:
   ```bash
   make scaffold NAME=tickets
   ```
   Generates a tenant-isolated CRUD router (`svc.collection`), cross-workspace isolation pytest, and frontend `ProductModule` stub.
3. **Declare module capabilities** on a `Feature` entry in `src/deltaseed/features/registry.py` (`permissions`, `api_scopes`, `blob_kinds`, `migrations`) and register the frontend module in `frontend/src/modules/registry.ts`.
4. **Sync types & verify readiness**:
   ```bash
   make api-types   # FastAPI OpenAPI -> frontend/src/api/openapi.generated.ts
   make doctor      # Environment, storage, features & SPA check (--json supported)
   ```

See [`examples/tickets_blueprint.py`](examples/tickets_blueprint.py) for a complete, CI-tested reference SaaS module combining collections, SQL migrations, quotas, audit logs, async jobs, blob uploads, and outbound webhooks.

### Agent Example

Start with `DELTASEED_AGENT_EXAMPLE_ENABLED=1`, sign in, and open **Overview → Agent example**, or call it programmatically with a workspace API key scoped to `agent:example`:

```bash
curl -fsS "$DELTASEED_URL/api/v1/workspaces/$WORKSPACE_ID/agent-example/text-stats" \
  -H "Authorization: Bearer $API_KEY" \
  -H 'Content-Type: application/json' \
  -d '{"text":"hello\nworld"}'
# {"characters":11,"lines":2}
```

### Enterprise SSO & Stripe Billing

- **Enterprise SSO**: Set `DELTASEED_SSO_ENABLED=1` and `DELTASEED_PUBLIC_BASE_URL=https://app.example.com`. `DELTASEED_SSO_REQUIRED_PLAN` (default `enterprise`, empty for all plans) controls plan eligibility.
- **Stripe Billing**: Set `DELTASEED_BILLING_ENABLED=1`, `DELTASEED_STRIPE_SECRET_KEY`, `DELTASEED_STRIPE_WEBHOOK_SECRET`, `DELTASEED_STRIPE_PRICES="team=price_123,enterprise=price_456"`, and `DELTASEED_PUBLIC_BASE_URL`. Point Stripe webhooks to `POST /api/v1/billing/webhook` (`checkout.session.completed`, `customer.subscription.created|updated|deleted`, `invoice.payment_failed`).

## Quick Start

### Local Development

```bash
# 1. Backend (Python 3.11+)
python -m venv .venv && source .venv/bin/activate
pip install -e .
deltaseed-api            # http://127.0.0.1:8000

# 2. Frontend dev server (optional; the API also serves the built SPA)
cd frontend && pnpm install && pnpm dev
```

Open `http://127.0.0.1:8000` on a fresh database: the first registration becomes the platform administrator, so keep the server bound to loopback (or set `DELTASEED_BOOTSTRAP_TOKEN`) until that account exists.

### Docker Compose

```bash
cp .env.example .env
docker compose up --build                                                     # SQLite, single container
docker compose -f docker-compose.yml -f compose.postgres.yml --profile postgres up --build
```

For multi-replica deployments with shared PostgreSQL, Redis, and S3-compatible storage, see [`deploy/README.md`](deploy/README.md).

## Development & Releases

```bash
make install                # uv sync + pnpm install from lockfiles
make dev                    # API with hot reload + Vite dev server
make scaffold NAME=tickets  # scaffold a full-stack tenant-isolated product module
make api-types              # sync FastAPI OpenAPI schemas to TypeScript
make doctor                 # environment & readiness diagnostics (--json supported)
make smoke                  # local CI: ruff, pytest, typecheck, tests, build, compose
make release-check          # verify the tree is ready to tag
```

Versions follow SemVer and [`CHANGELOG.md`](CHANGELOG.md) follows Keep a Changelog. Pushing a `vX.Y.Z` tag runs CI verification, publishes a multi-arch image to GHCR, builds wheel/sdist/SPA/deployment bundles with `SHA256SUMS`, and publishes a GitHub Release extracted from the changelog. See [`CONTRIBUTING.md`](CONTRIBUTING.md).

## Configuration

Every setting is an environment variable (`DELTASEED_*`) or a `deltaseed.yaml` file. Full reference in [`.env.example`](.env.example).

| Variable | Default | Notes |
| --- | --- | --- |
| `DELTASEED_STORAGE_BACKEND` | `sqlite` | `postgres` for multi-instance deployments |
| `DELTASEED_POSTGRES_DSN` | — | Required when `storage.backend=postgres` |
| `DELTASEED_POSTGRES_RLS_ENABLED` | `false` | Enables per-tenant PostgreSQL Row-Level Security |
| `DELTASEED_CACHE_BACKEND` | `memory` | `redis` when running more than one worker |
| `DELTASEED_ALLOW_OPEN_SIGNUP` | `true` | Disable to require invitations |
| `DELTASEED_SESSION_TTL_HOURS` | `168` | Session cookie lifetime |
| `DELTASEED_BOOTSTRAP_TOKEN` | — | One-time token to register the first admin on a public host |
| `DELTASEED_ADMIN_TOKEN` | — | Static token for platform administration endpoints |
| `DELTASEED_MASTER_KEY` | auto-generated file | Encrypts stored provider & webhook secrets |
| `DELTASEED_BRAND_NAME` | `DeltaSeed` | White-label product name for API title, health output, and emails |
| `DELTASEED_IDENTITY_ENABLED` | `true` | Sign-in extras (verification, reset, OAuth, passkeys) |
| `DELTASEED_SSO_ENABLED` | `false` | Enables per-workspace Enterprise OIDC SSO |
| `DELTASEED_AI_ENABLED` | `false` | Enables the optional AI chat module |
| `DELTASEED_LLM_PROVIDER` | `openai_compat` | `openai_compat`, `deepseek`, `ollama`, `vllm`, or `none` |
| `DELTASEED_ALLOW_LOCAL_PROVIDER_URLS` | `true` | Set `false` to block private/loopback model endpoints |
| `DELTASEED_BILLING_ENABLED` | `false` | Enables Stripe billing (requires secret + webhook keys) |
| `DELTASEED_BILLING_FREE_PLAN` | `personal` | Fallback plan when a paid subscription ends |
| `DELTASEED_WEBHOOKS_ENABLED` | `false` | Enables workspace-managed outbound webhooks |
| `DELTASEED_WEBHOOKS_ALLOW_LOCAL` | `false` | Allow local/private webhook targets (off by default for SSRF safety) |

## Layout

```text
AGENTS.md                  Agent operating manual: architecture, extension rules, invariants
ROADMAP.md                 Multi-phase roadmap & completed milestones
examples/                  CI-tested reference SaaS blueprints (tickets_blueprint.py)
.github/workflows/         ci.yml (lint/tests/build/smoke), release.yml (tag -> GHCR + release)
deploy/                    nginx reverse proxy, systemd units, multi-replica runbooks
scripts/                   dev.sh, smoke.sh, scaffold_module.py, sync_api_types.py
src/deltaseed/
  auth.py                  Multi-tenant RBAC: users, sessions, workspaces, invites, passkeys
  config.py                Pydantic settings + DELTASEED_* environment overrides
  service.py               Application facade wired into every router
  doctor.py                Readiness CLI (deltaseed-doctor)
  engine/                  api_keys, audit, entitlements, jobs, usage, demo_mode
  features/                Optional modules + registry (identity, sso, ai, agent_example, billing, webhooks)
  storage/                 SQLite + PostgreSQL backends, collections, migrations, CAS, event bus
  interfaces/
    api.py                 FastAPI app factory, router registration, SPA hosting
    deps.py                Auth -> tenant resolution, plan/quota gating, public rate limiter
    routers/               auth, team, api_keys, usage, audit, jobs, settings, system, blobs
frontend/src/
  config/brand.ts          Centralized brand name, logo, home route, and repo URL
  modules/registry.ts      ProductModule registry (routes, navItems, titles, ⌘K commands)
  api/openapi.generated.ts OpenAPI-synced TypeScript paths & schemas
  components/shell         Config-driven application shell kit
  components/settings      Reusable tabbed settings kit
  pages/                   landing, overview, people, usage, settings, sso
```

## Security & Scope

- **Security**: PBKDF2/scrypt password hashing, opaque server-side sessions, once-shown SHA-256 API keys, encrypted provider/webhook secrets (`DELTASEED_MASTER_KEY`), SSRF guards, and read-only demo mode (`DELTASEED_DEMO_MODE=1`). Details in [`SECURITY.md`](SECURITY.md).
- **Out of Scope**: Document ingestion, parsing, chunking, embeddings, vector search, bi-temporal versioning, and RAG benchmarks intentionally live in [DeltaRAG](https://github.com/Deltropy/DeltaRAG). DeltaSeed stays focused on the reusable multi-tenant SaaS foundation.

## License

Apache-2.0. See [`LICENSE`](LICENSE).
