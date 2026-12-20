# DeltaSeed Roadmap

DeltaSeed's goal is to be an **agent-oriented full-stack low-code framework for SaaS platforms**:
an AI coding agent (or small team) should be able to clone DeltaSeed and assemble a
production multi-tenant SaaS — CRM, ticketing, AI workflow, API platform, or internal
ops tool — without fighting closed extension points or rewriting auth, tenancy, or
deployment.

---

## Completed Foundation (v0.1.x)

- **Core SaaS backend**: multi-tenant workspaces, RBAC (`admin`/`member`/`viewer`/`pending`),
  session cookies, invitations & join links, access moderation, API keys (`ds_...`),
  usage metering, CAS blob store (local / S3), SQLite + PostgreSQL (with optional RLS),
  Redis / in-memory event bus.
- **Optional feature registry (`deltaseed.features`)**:
  - `identity` (email verification, password reset, GitHub/Google/OIDC OAuth, passkeys, terms gate)
  - `sso` (enterprise per-workspace OIDC with test-before-enable)
  - `ai` (conversation storage + OpenAI-compatible chat completions + SSRF-guarded providers)
  - `billing` (Stripe Checkout, Billing Portal, signed idempotent webhook)
- **Composable frontend kits**: config-driven `components/shell` kit, reusable
  `components/settings` kit, 7 UI locales, light/dark theme, installable PWA shell.
- **CI & deployment**: `make smoke`, multi-arch Docker image, GHCR release pipeline,
  nginx & systemd templates.

---

## Phase 1 — Agent-First Extension Core (Completed)

Remove the "shotgun surgery" friction an AI agent hits when building any real business
module on top of DeltaSeed.

- [x] **Agent operating manual (`AGENTS.md`)**: single-file architecture map, invariants,
  extension cookbook, and verification commands so agents stop burning discovery turns.
- [x] **Tenant-scoped Collection Store (`svc.collections` / `module_documents`)**:
  schema-less JSON document persistence with automatic `tenant_id` isolation (SQLite +
  PostgreSQL + Postgres RLS), pagination, and `owner_user_id` filtering — so new SaaS
  modules do not need to edit `StorageBackend`, `sqlite.py`, and `postgres.py` just to
  store business records.
- [x] **Declarative Feature Extensions**: let each `Feature` declare custom RBAC
  `permissions`, custom `api_scopes`, and authorized `blob_kinds` (removing the
  `"avatar"`-only hardcode in `routers/blobs.py`).
- [x] **Workspace Plan Gating (`access.require_plan`)**: one-line entitlement check
  (`personal` < `team` < `enterprise`) usable from any feature router.
- [x] **Centralized Frontend Brand Config (`frontend/src/config/brand.ts`)**: single
  source of truth for product name, logo, home route, and repository links.
- [x] **Frontend Product Module Registry (`frontend/src/modules/registry.ts`)**: register
  business routes, sidebar navigation items, page titles, and ⌘K commands in one module
  entry without editing `App.tsx` and `AppShell.tsx` internals.
- [x] **Agent Module Scaffolder (`scripts/scaffold_module.py` / `make scaffold`)**:
  generate a complete, tenant-isolated backend feature + pytest + frontend module stub
  in one command.

---

## Phase 2 — Production SaaS Business Primitives (Completed)

Capabilities needed by almost every real-world SaaS scenario (B2B CRUD, AI apps, API
platforms, public-facing apps).

- [x] **Workspace Audit Log (`svc.audit` + `GET /api/v1/tenants/{id}/audit`)**:
  immutable, tenant-scoped activity trail (`actor_id`, `action`, `resource_kind`,
  `resource_id`, `metadata`, `created_at`) restricted to workspace administrators.
- [x] **Generic Metered Quotas & Entitlements (`svc.entitlements` + `access.enforce_quota`)**:
  extend usage metering beyond LLM tokens (`metric` + `quantity`, e.g. `api_calls`,
  `documents_processed`, `seats`) and enforce per-plan monthly/daily limits with
  structured `HTTP 402` (`code: "quota_exceeded"`) responses.
- [x] **Async Background Job Runner (`svc.jobs` + `/api/v1/jobs`)**: lightweight
  tenant-scoped job queue (`queued` -> `running` -> `succeeded` / `failed` / `cancelled`,
  progress 0–100%) backed by the collection store + event bus, for long-running AI
  pipelines, imports, and exports.
- [x] **Unified Pluggable Blob Upload (`POST /api/v1/blobs`)**: multipart upload with
  size limit, sanitized extension, CAS dedup, and automatic ACL registration for
  module-declared `blob_kinds`.
- [x] **Public Tenant Resource Rate Limiter (`access.enforce_public_rate_limit`)**:
  built-in per-IP sliding-window rate limiter (`HTTP 429`) for unauthenticated public
  endpoints (public forms, shared docs, status pages, booking links).
- [x] **Outbound Webhooks Module (`features/webhooks`)**: workspace-managed webhook
  subscriptions (`DELTASEED_WEBHOOKS_ENABLED=1`) with HMAC-SHA256 signing, encrypted
  secrets, SSRF-safe delivery, retries, and delivery logs.

---

## Phase 3 — Agent DX, Type Safety & Low-Code Assembly (Completed)

Make DeltaSeed effortless for both autonomous coding agents and human developers.

- [x] **End-to-End OpenAPI -> TypeScript Schema Sync (`scripts/sync_api_types.py` / `make api-types`)**:
  exports FastAPI's OpenAPI paths and Pydantic schemas to
  `frontend/src/api/openapi.generated.ts` with `--check` drift detection.
- [x] **SQL Migration Hook for Relational Modules (`SchemaMigration`)**: modules can
  attach versioned, idempotent SQLite + PostgreSQL DDL migrations (and `rls_tables`)
  to `Feature.migrations` without modifying core schema strings.
- [x] **White-Label Branding Parity**: backend `BrandConfig` (`DELTASEED_BRAND_NAME`,
  API title, health payload, email templates) paired with frontend `config/brand.ts`
  (`AppShell`, `PageTitleManager`, `OverviewPage`, `BrandLogo`, `AboutTab`).
- [x] **Reference SaaS Blueprint (`examples/tickets_blueprint.py`)**: tested golden-pattern
  module combining collections, SQL migrations, quotas, audit log, async jobs, blob
  attachments, and outbound webhooks.
- [x] **Doctor & Readiness CLI (`deltaseed-doctor` / `make doctor`)**: single command
  verifying Python, config, storage connectivity, feature flags, and SPA bundle with
  `--json` output for agents and CI.
