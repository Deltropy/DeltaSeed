<p align="center">
  <img src="frontend/public/deltaseed-logo.png" alt="DeltaSeed logo" width="128" height="128" />
</p>

# DeltaSeed

An agent-oriented full-stack low-code framework for SaaS platforms.

DeltaSeed ships the production foundation every SaaS needs — accounts, workspaces,
roles, invitations, API keys, usage metering, content-addressed file storage and
deployment — so agents and teams can assemble, extend and launch their product
without rebuilding auth and tenancy.

Use it as the first commit of your next SaaS instead of starting from an empty repo.

Built by [DeltaRAG Studio](https://github.com/DeltaRAG-Studio).

## What you get

**Backend (FastAPI)**

| Area | Included |
| --- | --- |
| Accounts | Email + password, Passkey (WebAuthn), OAuth binding, email verification, password reset codes, session cookies with TTL |
| Tenancy | Workspaces, membership roles (`admin`/`member`/`viewer`/`pending`), switching, invite links, join links, per-workspace policy |
| Platform | First-admin bootstrap, admin user CRUD, access moderation, signup/session policy, admin token, white-label `BrandConfig` |
| API keys | Scoped `ds_…` keys, SHA-256 digest storage, per-workspace revocation, last-used tracking, module-declared scopes |
| SaaS primitives | Tenant-scoped document collection store (`svc.collection`), module SQL migrations (`SchemaMigration`), workspace audit log (`svc.audit`), metered plan quotas (`svc.entitlements`), async background jobs (`svc.jobs`), public route rate limiter |
| Usage | Token usage events recorded per tenant/user/source/model, aggregated summary API |
| Files | Content-addressed blob store (local disk or S3-compatible), unified upload (`POST /api/v1/blobs`), per-resource ACLs |
| Storage | SQLite by default; PostgreSQL with optional row-level security for production |
| Ops | Health/infrastructure endpoints, readiness CLI (`deltaseed-doctor`), demo-mode guards, rate limiting, SSRF guard |

**Frontend (React 19 + Vite + Tailwind 4)**

Landing and sign-in, multi-step registration, legal pages, overview, member
directory, usage dashboard with daily CSV export, workspace settings with API key management,
centralized brand config (`src/config/brand.ts`), pluggable product module registry
(`src/modules/registry.ts`), OpenAPI-synced TypeScript types, seven UI locales, light/dark
themes, installable PWA shell.
Settings → About shows the frontend version, enabled server modules, licence and changelog. When supported, you can install the app there.

## Optional modules

Modules live behind a registry, not behind comments. `src/deltaseed/features/registry.py`
declares each optional capability with its configuration flag and router factory; anything
not enabled is never mounted, so the route genuinely returns 404.

| Module | Flag | What it adds |
| --- | --- | --- |
| `identity` | on by default, `DELTASEED_IDENTITY_ENABLED=0` to remove | Sign-in extras beyond email and password: email verification, password reset, OAuth providers (GitHub, Google, custom OIDC), passkeys, and the terms gate for accounts an OAuth provider created. Each part degrades on its own — password reset answers 404 until SMTP allows it. Platform administrators configure it under Settings → Identity. |
| `sso` | `DELTASEED_SSO_ENABLED=1` | Enterprise SSO: one OIDC provider per workspace, administrator configuration with test-before-enable, invitation-bound first sign-in, explicit account linking, and a session scoped to that workspace. | 
| `ai` | `DELTASEED_AI_ENABLED=1` | Conversation storage, an OpenAI-compatible `/api/v1/chat/completions` (streaming and not), usage metering. Ships disabled. |
| `agent_example` | `DELTASEED_AGENT_EXAMPLE_ENABLED=1` | A local text statistics tool with workspace access, scoped API keys and call metering. Ships disabled. |
| `billing` | `DELTASEED_BILLING_ENABLED=1` | Stripe Checkout and the hosted Billing Portal per workspace, with a signed webhook as the only writer of a paid plan. Needs both Stripe keys. |
| `webhooks` | `DELTASEED_WEBHOOKS_ENABLED=1` | Workspace-managed outbound webhooks with HMAC-SHA256 signing, encrypted secrets, SSRF guard, retries and delivery logs. |

Adding your own takes one command (`make scaffold NAME=<name>`) or three steps — create
`features/<name>/router.py`, declare optional `permissions` / `api_scopes` / `blob_kinds` /
`migrations` on a `Feature` entry, and register a frontend `ProductModule` in
`frontend/src/modules/registry.ts`. See [AGENTS.md](AGENTS.md), [ROADMAP.md](ROADMAP.md),
[`examples/tickets_blueprint.py`](examples/tickets_blueprint.py) and
[CONTRIBUTING.md](CONTRIBUTING.md).

```bash
DELTASEED_AI_ENABLED=1 DELTASEED_LLM_BASE_URL=https://api.openai.com/v1 \
DELTASEED_LLM_API_KEY=sk-... deltaseed-api
curl -s localhost:8000/api/v1/system/health | python3 -m json.tool   # "features": ["ai"]
```

### Agent example

Start the app with `DELTASEED_AGENT_EXAMPLE_ENABLED=1`, then sign in as a workspace
member or administrator. Open **Overview** and run **Agent example**. Each successful
call records one usage event with zero model tokens. The tool does not store input text
or contact a model provider.

For programmatic use, create a workspace API key with only `agent:example` in
**Settings → API keys**. Use that workspace's ID and the new key:

```bash
curl -fsS "$DELTASEED_URL/api/v1/workspaces/$WORKSPACE_ID/agent-example/text-stats" \
  -H "Authorization: Bearer $API_KEY" \
  -H 'Content-Type: application/json' \
  -d '{"text":"hello\nworld"}'
```

The result is `{"characters":11,"lines":2}`. Browser calls appear in your personal usage.
Workspace administrators can see API key calls under **Usage → Workspace**.
With Compose, set the same feature flag in `.env` and recreate the app service.
The endpoint returns 404 when the feature is disabled.

### Chat usage and retries

Usage prefers provider-reported token counts, including zeros. Missing counts are
estimated from the submitted context and the generated text. An interrupted stream is
recorded when DeltaSeed observed output or received provider usage. A stream that
fails before either of those signals adds no usage event. Only completed turns are
added to conversation history.

Each retry makes a new provider call. If both attempts generate output, both appear
in usage. The usage page and its daily CSV share the same workspace, actor and UTC
date range.

### Enterprise SSO

SSO needs the origin the identity provider will redirect back to:

```bash
DELTASEED_SSO_ENABLED=1 DELTASEED_PUBLIC_BASE_URL=https://app.example.com deltaseed-api
```

A workspace administrator then opens **Settings → Enterprise single sign-on**, enters the
Issuer URL, Client ID and secret, completes a test sign-in, and only then enables it. The
provider must support RS256 ID tokens, S256 PKCE and a confidential client
(`client_secret_basic` or `client_secret_post`); discovery is fetched over HTTPS from a
public address only.

`DELTASEED_SSO_REQUIRED_PLAN` (default `enterprise`) decides which workspace plan may
turn it on — set it to an empty string to offer SSO on every plan. An SSO session is
narrower than a normal one: it is valid for that one workspace, current only while the
configuration revision is unchanged, and cannot reach platform administration.

### Stripe billing

Billing needs both Stripe keys and the origin Checkout returns to:

```bash
DELTASEED_BILLING_ENABLED=1 \
DELTASEED_STRIPE_SECRET_KEY=sk_live_... \
DELTASEED_STRIPE_WEBHOOK_SECRET=whsec_... \
DELTASEED_STRIPE_PRICES="team=price_123,enterprise=price_456" \
DELTASEED_PUBLIC_BASE_URL=https://app.example.com deltaseed-api
```

Point Stripe's webhook at `POST /api/v1/billing/webhook` and subscribe to
`checkout.session.completed`, `customer.subscription.created|updated|deleted` and
`invoice.payment_failed`. The module stays unmounted unless both keys are present:
without the webhook secret no subscription could be verified, so Checkout would only
take a payment the deployment cannot honour.

A workspace administrator starts a purchase from the API —
`POST /api/v1/tenants/{id}/billing/checkout` with a plan name, and `/portal` for the
hosted Billing Portal. The price comes from `DELTASEED_STRIPE_PRICES`, never from the
client. The signed webhook is the only writer of a paid plan: an `active` or `trialing`
subscription grants the mapped plan, `canceled` / `unpaid` / `incomplete_expired` falls
back to `DELTASEED_BILLING_FREE_PLAN` (default `personal`), and `past_due` keeps the
plan while Stripe retries the card. A cancellation scheduled for the end of the billing
period keeps the plan until the subscription ends. Recent event IDs are deduplicated,
and delayed subscription snapshots cannot overwrite a newer recorded plan. Stripe
customers stay bound to their original workspace.


## Quick start

```bash
# 1. Backend (Python 3.11+)
python -m venv .venv && source .venv/bin/activate
pip install -e .
deltaseed-api            # http://127.0.0.1:8000

# 2. Frontend dev server (optional; the API also serves the built SPA)
cd frontend && pnpm install && pnpm dev
```

Open http://127.0.0.1:8000 on a fresh database: the first registration becomes the
platform administrator, so bind to loopback until that account exists.

### Docker

```bash
cp .env.example .env
docker compose up --build              # SQLite, single container
docker compose -f docker-compose.yml -f compose.postgres.yml --profile postgres up --build
```

## Development

See the [project roadmap](ROADMAP.md) for milestones and acceptance criteria.

```bash
make install                # uv sync + pnpm install, both from lockfiles
make dev                    # API with reload + Vite dev server
make scaffold NAME=tickets  # scaffold a full-stack tenant-isolated product module
make api-types              # export FastAPI OpenAPI schemas to frontend/src/api/openapi.generated.ts
make doctor                 # check environment, storage, features and frontend dist (--json supported)
make smoke                  # exactly what CI runs: ruff, pytest, typecheck, tests, build, compose
make release-check          # assert the tree is ready to tag
```

- Backend: `ruff` (100 columns), `pytest`, async tests with one isolated SQLite database per test.
- Frontend: `strict` TypeScript, `tsc --noEmit`, vitest.
- Practice: business rules live in `service.py` / `auth.py`; routers only translate HTTP.
  New persistence goes behind `StorageBackend` with implementations in both backends.
- `pre-commit install` wires ruff and the frontend typecheck into your commits.

Details and commit conventions: [CONTRIBUTING.md](CONTRIBUTING.md). Security posture and
deployment hardening: [SECURITY.md](SECURITY.md).

## Releases

Versions follow SemVer; `CHANGELOG.md` follows Keep a Changelog. Pushing a `vX.Y.Z` tag
runs verification, publishes a multi-arch image to GHCR, packages the wheel/sdist, the
SPA bundle and a deployment bundle with `SHA256SUMS`, and opens a GitHub release whose
body is extracted from the changelog. `release.yml` fails if the tag and the
`pyproject.toml` version disagree.

## Configuration

Every setting is an environment variable (`DELTASEED_*`) or a `deltaseed.yaml` file.
The full list lives in [`.env.example`](.env.example). The important ones:

| Variable | Default | Notes |
| --- | --- | --- |
| `DELTASEED_STORAGE_BACKEND` | `sqlite` | `postgres` for multi-instance deployments |
| `DELTASEED_POSTGRES_DSN` | — | Required when the backend is Postgres |
| `DELTASEED_POSTGRES_RLS_ENABLED` | `false` | Enables per-tenant row-level security |
| `DELTASEED_CACHE_BACKEND` | `memory` | `redis` when you run more than one worker |
| `DELTASEED_ALLOW_OPEN_SIGNUP` | `true` | Disable to require invitations |
| `DELTASEED_SESSION_TTL_HOURS` | `168` | Session cookie lifetime |
| `DELTASEED_BOOTSTRAP_TOKEN` | — | One-time token to create the first admin on a public host |
| `DELTASEED_ADMIN_TOKEN` | — | Static token for platform endpoints |
| `DELTASEED_MASTER_KEY` | auto-generated file | Encrypts stored provider secrets |
| `DELTASEED_IDENTITY_ENABLED` | `true` | Sign-in extras (verification, reset, OAuth, passkeys); `false` removes the routes |
| `DELTASEED_AI_ENABLED` | `false` | Turns on the optional AI module |
| `DELTASEED_LLM_PROVIDER` | `openai_compat` | `openai_compat`, `deepseek`, `ollama`, `vllm` or `none` (module stays unmounted) |
| `DELTASEED_LLM_BASE_URL` | provider preset | Overrides the preset endpoint |
| `DELTASEED_ALLOW_LOCAL_PROVIDER_URLS` | `true` | Set to `false` to require a public model endpoint (pinned off in demo mode) |
| `DELTASEED_BILLING_ENABLED` | `false` | Turns on the Stripe billing module (needs both keys below) |
| `DELTASEED_STRIPE_SECRET_KEY` | — | Stripe secret key; without it the module stays unmounted |
| `DELTASEED_STRIPE_WEBHOOK_SECRET` | — | Signing secret for `POST /api/v1/billing/webhook` |
| `DELTASEED_STRIPE_PRICES` | — | `team=price_123,enterprise=price_456` — plan to Stripe price |
| `DELTASEED_BILLING_FREE_PLAN` | `personal` | Plan a workspace falls back to when a subscription ends |
| `DELTASEED_WEBHOOKS_ENABLED` | `false` | Turns on workspace-managed outbound webhooks |
| `DELTASEED_WEBHOOKS_ALLOW_LOCAL` | `false` | Allow local/private webhook targets (off by default for SSRF safety) |
| `DELTASEED_BRAND_NAME` | `DeltaSeed` | White-label product name for API title, health output and emails |

## Layout

```
.github/workflows/        ci.yml (lint/tests/build/smoke), release.yml (tag -> image + release)
deploy/                    nginx reverse proxy, systemd units, deployment notes
scripts/                   dev.sh (hot reload), smoke.sh (local CI)
src/deltaseed/
  auth.py                 RBAC manager: users, sessions, workspaces, invitations, passkeys
  identity.py             identity provider configuration (OAuth, SMTP, SSO)
  service.py              application facade wired into every router
  features/               optional modules + registry (see "Optional modules")
  config.py               settings models + environment overrides
  home_workspace.py       creates the workspace owned by a new account
  storage/                SQLite + PostgreSQL backends, CAS, event bus, tenant context
  interfaces/
    api.py                FastAPI app, router registration, SPA hosting
    deps.py               authentication → tenant resolution for every request
    routers/              auth, team, api keys, usage, settings, system, blobs
frontend/src/
  App.tsx                 routing
  components/layout       application shell
  pages/                  landing, overview, people, usage, settings
  stores/                 auth + workspace state
```

## Security notes

- The first account created on an empty database becomes the platform administrator.
  On a non-loopback host this requires `DELTASEED_BOOTSTRAP_TOKEN`.
- Passwords use PBKDF2 via `cryptography`; sessions are opaque tokens stored server-side.
- API keys are shown once and stored as SHA-256 digests.
- Set `DELTASEED_MASTER_KEY` in production; otherwise the key file is created next to
  the database and must be included in backups.
- The demo-mode guards (`DELTASEED_DEMO_MODE=1`) block writes — useful for a public
  preview instance.

## Scope

Document ingestion, parsing, chunking, embeddings, vector search, bi-temporal versioning,
MCP connectors, benchmarks and the chat-with-your-docs experience are intentionally not
part of DeltaSeed. It stays focused on the DeltaSeed SaaS foundation; retrieval-augmented
workloads belong to the [DeltaRAG Studio](https://github.com/DeltaRAG-Studio/DeltaRAG)
knowledge engine.

## License

Apache-2.0 — same as the upstream project. See [LICENSE](LICENSE).
