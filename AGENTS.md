# AGENTS.md — DeltaSeed Agent Operating Manual

DeltaSeed is an **agent-oriented full-stack low-code framework for SaaS platforms**
(FastAPI + React 19 + Vite + Tailwind 4 + SQLite/PostgreSQL).

Read this file first before modifying the repository. It documents the architecture,
extension points, invariants, and verification commands so you can build new SaaS
modules cleanly without guessing.

---

## 1. Repository Map

```text
src/deltaseed/
  config.py                  # Pydantic settings + DELTASEED_* env overrides
  service.py                 # DeltaSeedService facade (storage, collections, rbac, cas, audit, entitlements, jobs, usage, event_bus)
  auth.py                    # Multi-tenant RBAC, sessions, workspaces, invitations, permissions
  features/
    registry.py              # Feature registry (routes, middleware, permissions, api_scopes, blob_kinds)
    identity/                # Optional sign-in extras (verification, reset, OAuth, passkeys, terms)
    sso/                     # Optional enterprise OIDC SSO per workspace
    ai/                      # Optional OpenAI-compatible chat + conversations
    billing/                 # Optional Stripe Checkout, Portal, signed webhook
    webhooks/                # Optional outbound webhooks (HMAC-SHA256, SSRF guard, retries)
  storage/
    base.py                  # StorageBackend ABC
    sqlite.py / postgres.py  # Dual-backend implementations (+ Postgres RLS_TABLES)
    collections.py           # Tenant-scoped generic document store (svc.collections)
    migrations.py            # Idempotent SQL migration hook (SchemaMigration) for relational modules
    cas.py                   # Content-addressed blob store (local disk / S3)
    tenant_context.py        # ContextVar tenant scope + system_rls_bypass()
  interfaces/
    api.py                   # FastAPI app factory + SPA fallback
    deps.py                  # RequestAccess (auth, workspace permission, plan gating, API keys)
    routers/                 # Core routers (system, auth, team, settings, api_keys, usage, blobs)

frontend/src/
  config/brand.ts            # Centralized brand constants (PRODUCT_NAME, LOGO_URL, HOME_ROUTE, REPO_URL)
  modules/registry.ts        # ProductModule registry (routes, navItems, pageTitles, commands)
  App.tsx                    # Core routes + mounts PRODUCT_MODULES
  components/layout/AppShell.tsx  # Shell wiring + mounts PRODUCT_MODULES nav/commands/titles
  components/shell/          # Reusable config-driven shell kit (do not put product logic here)
  components/settings/       # Reusable settings kit
  api/client.ts & types.ts   # Shared HTTP client (components must not call fetch directly)
  stores/authStore.ts        # Auth & active workspace store
  i18n/                      # 7 locales (en, zh, zh-TW, ja, de, fr, es)
```

---

## 2. How to Add a New SaaS Business Module (Preferred Workflow)

### Fast path: use the scaffolder
```bash
python3 scripts/scaffold_module.py <module_name>
```
This creates:
- `src/deltaseed/features/<module_name>/router.py` (tenant-isolated CRUD using `svc.collections`)
- `tests/test_<module_name>.py` (isolation + permission tests)
- `frontend/src/modules/<module_name>/index.tsx` (ready to add to `PRODUCT_MODULES`)

### Manual / custom path

#### Backend (`src/deltaseed/features/<name>/`)
1. **Persistence**:
   - For rapid/low-code entities (tickets, projects, forms, jobs, etc.), use the built-in
     tenant-scoped collection store:
     ```python
     col = svc.collection("tickets")
     doc = await col.put(doc_id, {"title": "...", "status": "open"}, tenant_id=tenant_id, owner_user_id=user["user_id"])
     items = await col.list(tenant_id=tenant_id, limit=50, offset=0)
     ```
     This works identically on SQLite and PostgreSQL (including Postgres RLS) with zero
     schema boilerplate.
   - Only add dedicated SQL tables to `StorageBackend` + `sqlite.py` + `postgres.py` when
     you need complex relational joins or heavy indexing.
2. **Auth & Tenant Isolation**:
   - Always resolve the caller and active workspace through `access: RequestAccess`:
     - Session + workspace permission: `tenant_id, user = await access.require_workspace_permission(request, workspace_id, "workspace:write")`
     - Plan gate: `tenant_id, user, plan = await access.require_plan(request, workspace_id, min_plan="team")`
     - Metered quota gate: `tenant_id, user, receipt = await access.enforce_quota(request, workspace_id, metric="docs", limits={"personal": 10, "team": None})`
     - Public route rate limit: `access.enforce_public_rate_limit(request, bucket="public:form", limit=60, window_seconds=60)`
     - Audit log: `await svc.audit.record(tenant_id, actor_id=user["user_id"], action="item.created", resource_kind="item", resource_id=doc_id)`
     - Async jobs: `job = await svc.jobs.submit(tenant_id=tenant_id, owner_user_id=user["user_id"], kind="export", runner=my_coro)` (polled at `/api/v1/jobs/{job_id}`)
     - File uploads: `POST /api/v1/blobs` (declare `blob_kinds=("...",)` on your `Feature`)
     - API key / scoped endpoint: `ctx = await access.authorize_programmatic(request, scope="your_scope")`
   - Never trust a client-supplied `tenant_id` without validating membership via `RequestAccess`.
3. **Register the Feature** in `src/deltaseed/features/registry.py`:
   - Provide `router_factory`, `enabled`, and optionally:
     - `permissions={"admin": ("tickets:write",), "member": ("tickets:write",)}`
     - `api_scopes={"tickets:read": "Read workspace tickets."}`
     - `blob_kinds=("ticket_attachment",)` (authorizes tenant-scoped `/blobs/...` reads & uploads)
     - `migrations=(SchemaMigration(...),)` (idempotent SQLite + Postgres DDL + RLS on startup)
   - See `examples/tickets_blueprint.py` for a complete, tested golden-pattern module.

#### Frontend (`frontend/src/modules/<name>/`)
1. Create a `ProductModule` in `frontend/src/modules/<name>/index.tsx` exporting `id`,
   `routes`, `navItems`, `pageTitles`, and optional `commands`.
2. Add it to `PRODUCT_MODULES` in `frontend/src/modules/registry.ts`.
   - Do **not** hardcode product routes in `App.tsx` or product nav links in `AppShell.tsx`.
3. Use `api` helpers (or `request` in `api/client.ts`) instead of raw `fetch`.
4. To rebrand the product, edit `frontend/src/config/brand.ts` first.

---

## 3. Non-Negotiable Invariants

- **Tenant isolation**: Every business read/write must be scoped to `tenant_id`. Add a
  cross-workspace isolation test for every new module.
- **No business logic in routers**: Keep routers thin (HTTP parsing -> service/store call -> response).
- **Dual storage parity**: If you touch `StorageBackend`, implement both `sqlite.py` and
  `postgres.py` (and add new tenant tables to `RLS_TABLES` in `postgres.py`).
- **Demo mode safety**: Destructive/write endpoints should respect `svc.cfg.demo.enabled`
  when appropriate.
- **Strict typing & style**:
  - Backend: Python 3.11+, type hints on public functions, `ruff` (100-col limit).
  - Frontend: TypeScript `strict: true`, `tsc --noEmit` must pass.

---

## 4. Verification Commands

Run these before finishing any change:

```bash
# Backend lint + tests (fast, isolated SQLite per test)
uv run ruff check src/ tests/
uv run pytest -q tests/

# Frontend typecheck + unit tests + build
pnpm --dir frontend typecheck
pnpm --dir frontend test
pnpm --dir frontend build

# Sync OpenAPI Pydantic schemas to frontend/src/api/openapi.generated.ts
make api-types

# Environment & deployment readiness check (supports --json)
make doctor

# Full CI-equivalent smoke check
make smoke
```
