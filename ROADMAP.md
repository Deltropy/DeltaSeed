# DeltaSeed Roadmap / 路线图

DeltaSeed is an **agent-oriented full-stack low-code framework for SaaS platforms** — providing accounts, workspaces, roles, invitations, API keys, usage metering, content-addressed file storage, SaaS primitives, and production deployment out of the box.

Milestones below are ordered by delivery phase.

---

## 1. Stable Release Baseline (`v0.1.0`)

- [x] Single runtime container image supporting SQLite, PostgreSQL, and Redis profiles, verified in CI via health check, first-admin bootstrap, and usage endpoints.
- [x] Storage contract tests across both SQLite and PostgreSQL, verifying workspace isolation and optimistic-locking settings updates.
- [x] PostgreSQL Row-Level Security (RLS) verified with a restricted application role.
- [x] Upgrade path from StackSprout preserving accounts, workspaces, usage, blobs, and existing API keys.
- [x] Backup & restore verification for SQLite, PostgreSQL, blobs, and master keys.
- [x] Clean-environment build of wheel/sdist, SPA bundle, and deployment bundle with `SHA256SUMS`.
- [x] Published first stable release [v0.1.0](https://github.com/Deltropy/DeltaSeed/releases/tag/v0.1.0).

## 2. Runnable Agent Module Example (`v0.1.0`)

- [x] Implemented the opt-in `agent_example` text statistics tool across router, workspace permissions, config flag, Overview UI entry, and usage metering.
- [x] Demonstrated least-privilege API keys (`agent:example`), cross-workspace isolation, and 404 when disabled.
- [x] Documented enablement, first call, usage inspection, and Compose verification in CI.

## 3. Team Deployment & Operations Hardening (`v0.1.0`)

- [x] Reproducible tests covering Enterprise SSO test-before-enable, invitation-bound sign-in, and revocation, plus Stripe subscription transitions, redelivery, out-of-order events, and cancellation.
- [x] Deterministic usage accounting rules for interrupted streams and retries, keeping dashboard metrics aligned with daily CSV export.
- [x] Multi-replica Compose overlay, rolling upgrade, rollback, and backup-restore runbooks.

## 4. Agent-First Extension Core (`v0.1.1`)

- [x] **Agent operating manual (`AGENTS.md`)**: single-file architecture map, extension contracts, multi-tenant invariants, and verification commands.
- [x] **Tenant-scoped document collection store (`svc.collections` / `module_documents`)**: schemaless JSON persistence with automatic `tenant_id` isolation across SQLite and PostgreSQL (including Postgres RLS).
- [x] **Declarative `Feature` extensions**: per-module RBAC `permissions`, `api_scopes`, `blob_kinds`, and relational SQL migrations (`SchemaMigration`), plus `access.require_plan` workspace plan gating.
- [x] **Centralized frontend brand config & product module registry**: `frontend/src/config/brand.ts` and `frontend/src/modules/registry.ts` eliminate edits to `App.tsx` and `AppShell.tsx` when adding business verticals.
- [x] **Full-stack module scaffolder (`scripts/scaffold_module.py` / `make scaffold`)**: one-command generation of tenant-isolated backend CRUD, isolation tests, and frontend module entry.

## 5. Production SaaS Business Primitives (`v0.1.1`)

- [x] **Workspace audit log (`svc.audit` + `/api/v1/audit`)**: immutable, tenant-scoped administrator activity trail with filtering and pagination.
- [x] **Generic metered quotas & entitlements (`svc.entitlements` + `access.enforce_quota`)**: per-plan daily/monthly/lifetime enforcement on any business metric with structured `HTTP 402` (`quota_exceeded`).
- [x] **Tenant-scoped async background job runner (`svc.jobs` + `/api/v1/jobs`)**: `queued → running → succeeded / failed / cancelled` lifecycle, progress updates, event-bus publishing, and cancellation.
- [x] **Unified CAS blob upload (`POST /api/v1/blobs`) & public rate limiter (`access.enforce_public_rate_limit`)**: multipart uploads with module-declared `blob_kinds` and `HTTP 429` protection for unauthenticated public routes.
- [x] **Outbound webhooks module (`DELTASEED_WEBHOOKS_ENABLED=1`)**: workspace-managed endpoints with HMAC-SHA256 signing, encrypted secrets, SSRF guard, retries, and delivery logs.

## 6. Agent DX, Type Sync & White-Label Parity (`v0.1.1`)

- [x] **OpenAPI → TypeScript schema sync (`scripts/sync_api_types.py` / `make api-types`)**: exports FastAPI paths and Pydantic schemas to `frontend/src/api/openapi.generated.ts` with `--check` drift detection.
- [x] **White-label branding parity**: backend `BrandConfig` (`DELTASEED_BRAND_NAME`, API title, health output, SMTP mail templates) aligned with frontend `config/brand.ts`.
- [x] **Readiness CLI (`deltaseed-doctor` / `make doctor`)**: single command with `--json` output verifying Python, config, storage, feature flags, and SPA bundle.
- [x] **Tested reference SaaS blueprint (`examples/tickets_blueprint.py`)**: golden-pattern vertical module combining collections, migrations, quotas, audit, jobs, blobs, and webhooks.

---

## 7. Frontend Control Plane for SaaS Primitives (`v0.2.0` — Planned)

- [ ] **Settings → Webhooks tab**: workspace admin UI to create/revoke outbound webhook endpoints, copy one-time signing secrets, send test pings, and inspect delivery logs.
- [ ] **Settings → Audit Log tab**: searchable, filterable workspace activity viewer with CSV/JSON export for compliance teams.
- [ ] **Background Jobs Drawer & Live SSE Progress**: real-time progress indicator in the shell header subscribed to `svc.event_bus` job updates, with one-click cancellation.
- [ ] **Plan & Quota Usage Meter**: visual entitlement progress bars and upgrade prompts integrated with `svc.entitlements` and Stripe Billing.
- [ ] **Frontend Brand & Theme Tokens**: extend `frontend/src/config/brand.ts` with accent palette, legal links, and landing hero copy so full white-labeling stays in a single config file.

## 8. Agent Native Tooling & MCP Integration (`v0.2.x` — Planned)

- [ ] **DeltaSeed MCP Server (`deltaseed-mcp`)**: expose repository introspection, `doctor` diagnostics, module scaffolding, OpenAPI schema inspection, and test execution as MCP tools for coding agents.
- [ ] **Interactive Multi-Blueprint Generator**: expand `make scaffold` with `--template crud | ai-pipeline | metered-api | public-form` so agents start from the exact vertical pattern they need.
- [ ] **Typed Frontend SDK Generator**: extend `scripts/sync_api_types.py` to emit typed `api.<module>` request wrappers alongside `openapi.generated.ts`.
- [ ] **Multi-Channel Notification Dispatcher (`svc.notify`)**: unified notification interface supporting in-app inbox, SMTP email, and webhook/IM fan-out per workspace.

## 9. Ecosystem & Enterprise Scale (`v0.3.x` — Planned)

- [ ] **Distributed Job Workers**: optional Redis-backed worker pool for `svc.jobs` so long-running jobs scale horizontally across replicas.
- [ ] **Custom Roles & Fine-Grained Policy Engine**: workspace-defined custom roles beyond `admin` / `member` / `viewer`, backed by module-declared permission catalogs.
- [ ] **Blueprint Gallery**: curated, CI-tested reference SaaS templates (CRM, Issue Tracker, AI Document Workflow, Public Form Builder) ready for one-command assembly.

---

Document retrieval, chunking, embeddings, and vector search belong to [DeltaRAG](https://github.com/Deltropy/DeltaRAG). DeltaSeed stays focused on the reusable multi-tenant SaaS foundation and agent-oriented extension surface.
