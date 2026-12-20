# Changelog

All notable changes to **DeltaSeed** are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

A release entry states what changed for an operator, and why it changed. Entries are
grouped under `Added`, `Changed`, `Deprecated`, `Removed`, `Fixed`, `Security`.

## [Unreleased]

## [0.1.1] - 2026-12-20

Agent-oriented extension foundation, production SaaS business primitives, outbound webhooks,
and developer/agent tooling.

### Added

- **Agent operating manual (`AGENTS.md`)** and updated **`ROADMAP.md`** documenting the
  repository architecture, extension contracts, multi-tenant invariants, and verification
  commands.
- **Tenant-scoped generic document collection store (`svc.collections` / `svc.collection("<name>")`)**
  backed by a `module_documents` table in both SQLite and PostgreSQL (with PostgreSQL RLS
  protection), supporting `create`, `put`, `get`, `patch`, `list`, `count`, and `delete`
  so product modules can persist business entities without modifying `StorageBackend`.
- **Idempotent relational SQL migration hook (`SchemaMigration`)** on `Feature.migrations`,
  tracked in `schema_migrations` across SQLite and PostgreSQL and automatically applying
  PostgreSQL RLS policies for declared `rls_tables` on startup.
- **Declarative `Feature` extensions**: modules can declare custom RBAC `permissions`,
  `api_scopes`, and authorized `blob_kinds` on their `Feature` entry, plus
  `create_app(..., extra_features=...)` for per-instance mounting.
- **Workspace plan gating (`access.require_plan`)** and **generic metered quotas & plan
  entitlements (`svc.entitlements` / `access.enforce_quota`)** for enforcing per-plan
  monthly/daily limits on any business metric with structured `HTTP 402`
  (`code: "quota_exceeded"`) responses.
- **Workspace audit log (`svc.audit`)** with administrator-only read endpoints
  (`GET /api/v1/audit` and `GET /api/v1/tenants/{workspace_id}/audit`) supporting action and
  resource filtering.
- **Tenant-scoped async background job runner (`svc.jobs`)** with progress reporting,
  event-bus notifications, graceful shutdown, and REST endpoints (`GET /api/v1/jobs`,
  `GET /api/v1/jobs/{job_id}`, `POST /api/v1/jobs/{job_id}/cancel`).
- **Unified CAS blob upload endpoint (`POST /api/v1/blobs`)** with 20 MiB size cap,
  extension sanitization, SHA-256 deduplication, and automatic tenant ACL registration for
  module-declared `blob_kinds`.
- **Public route per-IP rate limiter (`access.enforce_public_rate_limit`)** returning
  `HTTP 429` for unauthenticated public tenant resources.
- **Outbound webhooks module (`DELTASEED_WEBHOOKS_ENABLED=1`, `features/webhooks`)**:
  workspace-managed webhook endpoints (`GET/POST/DELETE /api/v1/webhooks`,
  `POST /{id}/test`, `GET /deliveries`) with HMAC-SHA256 payload signing, `SecretBox`
  encryption at rest, SSRF URL validation, retries, delivery logs, and a shared
  `dispatch_event(...)` helper.
- **White-label branding parity**: backend `BrandConfig` (`DELTASEED_BRAND_NAME`, API
  title, `/api/v1/system/health`, and SMTP email templates) paired with frontend
  `frontend/src/config/brand.ts` (`AppShell`, `PageTitleManager`, `OverviewPage`,
  `BrandLogo`, `AboutTab`).
- **Frontend product module registry (`frontend/src/modules/registry.ts`)** wired into
  `App.tsx`, `AppShell.tsx`, and `PageTitleManager.tsx` so new SaaS modules register
  routes, navigation items, page titles, and ⌘K commands in one place.
- **Agent & developer tooling**: full-stack module scaffolder
  (`scripts/scaffold_module.py` / `make scaffold NAME=<name>`), OpenAPI → TypeScript
  schema sync (`scripts/sync_api_types.py` / `make api-types` →
  `frontend/src/api/openapi.generated.ts`), readiness CLI (`deltaseed-doctor` /
  `make doctor` with `--json`), and a tested end-to-end reference SaaS blueprint
  (`examples/tickets_blueprint.py`).

### Changed

- `GET /blobs/...` now authorizes built-in `avatar` ACLs plus any `resource_kind`
  explicitly declared by a mounted `Feature` via `blob_kinds`; undeclared kinds continue
  to answer 404.
- Replaced leftover retrieval-era wording ("knowledge bases") in workspace invitation
  emails with generic collaboration copy.

### Removed

- Unused legacy files left over from upstream extraction (`src/security.py` duplicate and
  `src/deltaseed/engine/benchmark_research_catalog.json`).

## [0.1.0] - 2026-12-17

First public extraction. The project starts from DeltaRAG Studio's account, tenancy and
operations layers, with the retrieval stack removed.

### Added

- Multi-tenant accounts: email + password, Passkey (WebAuthn), OAuth account binding,
  email verification, password reset codes, server-side sessions with a configurable TTL.
- Workspaces with `admin` / `member` / `viewer` / `pending` roles, per-tenant role
  overrides, workspace switching, invitation links and self-service join links.
- Platform layer: first-administrator bootstrap (with a one-time bootstrap token for
  network-bound hosts), administrator user management, access moderation with an appeal
  path, and a signup/session policy API.
- Scoped API keys (`ds_…`) hashed with SHA-256, per-workspace revocation, last-used
  tracking, and scope-to-permission mapping that narrows a key below its creator.
- Usage metering: events recorded per tenant, user, source and model, with a summary
  endpoint aggregating by source, model, member and day. Token counts are estimated
  locally when a provider does not report them; the `estimated` flag is preserved.
- Content-addressed blob store (local disk or S3-compatible) with per-resource ACLs.
- Storage abstraction with SQLite (default, WAL) and PostgreSQL backends, optional
  per-tenant row-level security, and an optimistic-locking settings store.
- React 19 + Vite + Tailwind 4 frontend: landing and sign-in, registration, legal pages,
  overview, member directory, usage dashboard, workspace settings with API key
  management, seven locales, light/dark themes, installable PWA shell.
- Operations surface: health and infrastructure endpoints, demo-mode guards, an
  in-memory rate limiter, SSRF guard for outbound HTTP, and structured logs.
- Build and release pipeline: three-stage container build with dependency-layer caching,
  a `development` target with hot reload, compose overlays for PostgreSQL, Redis and the
  published image, nginx and systemd templates, tag-driven multi-arch image publishing,
  and signed-off release artifacts with checksums.

- Added a Compose overlay and deployment guidance for single-host replicas, rolling
  upgrades and rollback with shared PostgreSQL, Redis and blob storage.
- Added an opt-in Agent example that counts text characters and lines on the Overview page
  and through a scoped API endpoint. Calls appear in workspace usage without model tokens.
- Usage now exports all recorded days in the selected scope and period as CSV.
  Breakdowns expand beyond eight rows. Refresh keeps the selected filters and
  flags stale results if the request fails.


- Settings → About (`/settings/about`) shows the web version, licence, enabled modules,
  project credits and installation options for all members.

- Identity module (`DELTASEED_IDENTITY_ENABLED`, on by default): the sign-in extras the
  template's own screen already offered but no route served — email verification,
  password reset, OAuth providers (GitHub, Google, custom OIDC), passkeys, and the terms
  gate for accounts an OAuth provider created. The service layer had survived the
  extraction; only the router was missing, so the sign-in screen was calling endpoints
  that answered 404. Each part still degrades on its own: password reset answers 404
  until SMTP allows it, and an OAuth provider is only offered once it is configured.
- Settings → Identity: the administrator screen for that module — the public origin,
  GitHub and Google apps, custom OIDC providers with icon upload, and SMTP with a test
  send. It is the DeltaRAG Studio form unchanged, minus the retrieval-era connector
  section, and the tab disappears when the deployment did not mount the module. The tab
  is gated to platform administrators, the same role the API requires.
- The feature registry can install module middleware, so a module owns its whole surface
  instead of asking the application to know about it.
- Backend tests for the identity module: what `/api/v1/auth/providers` reports, the
  administrator-only configuration, password reset staying unavailable without SMTP, the
  verification link signing an account in, registration failing closed when verification
  is configured but the module is off, the passkey register/login round trip (ES256 and
  RS256, loopback and a public origin), malformed passkey payloads, and the terms gate.
- A configuration round-trip test that saves exactly the payload the settings tab sends,
  so the form and `PUT /api/v1/identity/config` cannot drift apart unnoticed.

- AI module hardening: provider presets (`openai_compat`, `deepseek`, `ollama`, `vllm`,
  `none`) resolve the base URL and default model, `GET /api/v1/chat/models` reports what
  the configured provider exposes, and every upstream call passes an endpoint guard that
  rejects cloud-metadata hosts, embedded credentials and — when
  `DELTASEED_ALLOW_LOCAL_PROVIDER_URLS=false` — any host that does not resolve to a
  public address. Upstream error bodies are truncated and mapped to stable messages
  instead of being echoed to the browser.
- `DELTASEED_ALLOW_LOCAL_PROVIDER_URLS` (default `true`, pinned to `false` in demo mode)
  so a public deployment cannot be pointed at a model server on a private network.
- Backend tests for the AI module: provider resolution, endpoint guard, conversation CRUD,
  cross-workspace isolation and the streaming error frame.
- Shell kit (`frontend/src/components/shell`): the application shell decomposed into
  config-driven parts — `AppShell`, `Sidebar`, `SidebarBrand`, `SidebarNav`,
  `WorkspaceSwitcher`, `UserMenu`, `TopBar`, `MobileTabBar`, `CommandPalette`,
  `ThemeToggle`, `NewWorkspaceDialog` and `useShellState`. Navigation, workspaces, menu
  entries, commands and every label arrive as props, so the kit fetches nothing and knows
  nothing about the product. It restores DeltaRAG Studio's shell — floating sidebar,
  workspace switcher, account footer, ⌘K palette, mobile tab bar — which the previous
  hand-written sidebar had dropped.
- Render tests for the shell kit (`components/shell/shell.test.tsx`).
- Settings kit (`frontend/src/components/settings`): the settings area decomposed into
  reusable sections — `ProfileTab`, `ProfileAvatarEditor`, `ApiTab`, `ApiKeyCreateDialog`,
  `ApiToolExamples`, `TenantWorkspacePanel`, `AdminUsersPanel`, `AdminUserDialogs`,
  `UserAccessControl`, `WorkspaceAccessControl`, `AccessStatusDialog`,
  `AppealContactPicker`, `PlatformPolicyCard`, `WorkspaceCard`, `SettingsQueryState`,
  `SettingsSaveBar` and the `useAdminUsers` / `useTenantDirectory` / `useAccessModeration`
  hooks. Every section is importable on its own; `pages/SettingsPage.tsx` is only the tab
  list, the role gate and what each tab renders.
- `/settings/:tab` with `profile`, `workspace`, `api` and `users` tabs, restoring
  DeltaRAG Studio's tabbed settings layout. An unknown slug answers 404 and a gated tab
  answers 403, exactly as the shell does for a missing route.
- Tests for the settings area (`components/settings/settings.test.tsx`): the tab gate, the
  workspace directory rules, the new labels in all seven locales, and the rendered tabs.
- Enterprise SSO module (`DELTASEED_SSO_ENABLED`): one OIDC relying party per
  workspace. Administrators enter an issuer, client id and secret, must complete a test
  sign-in before enabling, and can hand out a workspace sign-in link. First sign-in is
  bound to an invitation; an existing account can link an enterprise identity explicitly.
  Provider metadata, token exchange and ID-token verification (RS256, PKCE S256, nonce,
  `azp`, `at_hash`) run against a public-address SSRF guard.
- Configuration surface: `DELTASEED_PUBLIC_BASE_URL` (callback origin),
  `DELTASEED_SSO_REQUIRED_PLAN` (default `enterprise`; empty allows every plan).
- Workspace settings page for SSO, plus a `/sso` entry on the sign-in screen that only
  appears when the deployment reports the feature as mounted.
- `interfaces/origin.py` and `interfaces/notifications.py`: one origin resolver shared by
  SSO, OAuth and invitations, and a mailer that degrades to returning the invite link when
  SMTP is not configured.
- Stripe billing module (`DELTASEED_BILLING_ENABLED`): Stripe Checkout and the hosted
  Billing Portal per workspace, plus `POST /api/v1/billing/webhook` as the only writer of
  a paid plan. The webhook is verified against the raw body (HMAC-SHA256 with a timestamp
  tolerance), applied exactly once through an event-id ledger, and refuses to move a
  Stripe customer between workspaces. A client names a plan and never a price id, the
  price comes from configuration. The module stays unmounted unless both Stripe keys are
  set, and demo mode pins it off.
- Configuration surface: `DELTASEED_STRIPE_SECRET_KEY`,
  `DELTASEED_STRIPE_WEBHOOK_SECRET`, `DELTASEED_STRIPE_PRICES`
  (`team=price_123,enterprise=price_456`) and `DELTASEED_BILLING_FREE_PLAN`
  (default `personal`).
- Backend tests for billing: signature rejection (missing header, wrong secret, tampered
  body, stale timestamp), plan grant and fallback, idempotent redelivery, cross-workspace
  isolation, administrator-only checkout and member-safe views.
- Workspace settings card for billing (`components/settings/WorkspaceBillingCard.tsx`),
  which renders nothing unless the deployment mounted the module, and only ever starts
  Checkout or the Billing Portal — the plan still comes from the webhook.
- Pluggable feature registry (`deltaseed.features`) so optional product modules —
  AI chat, enterprise SSO, billing — can be switched on without editing the router
  table. Each entry declares its configuration flag, its router factory and whether it
  is enabled by default, and `/api/v1/system/health` reports the effective set.

### Changed

- Permissions are expressed in workspace terms (`workspace:read`, `workspace:write`,
  `usage:read`, `chat:use`) instead of the retrieval-era `docs:*` / `collections:*`.
- The frontend serves a SaaS shell: the knowledge-base, document, chat, benchmark and
  editor surfaces were replaced by an overview and a workspace settings page.

- Renamed the project from StackSprout to DeltaSeed. The Python package is now
  `deltaseed`, the CLI is `deltaseed-api`, environment variables use the `DELTASEED_*`
  prefix, admin and bootstrap headers are `X-DeltaSeed-*`, API keys use the `ds_`
  prefix, and the logo, deployment files and config filename (`deltaseed.yaml`) follow
  the new name. The repository lives at https://github.com/DeltaRAG-Studio/DeltaSeed.
- Added the new DeltaSeed brand logo — a delta triangle with an emerald sprout on a
  light tile — and applied it to the app shell, README, offline page, PWA manifest and
  all generated app icons.
- Updated sign-in, demo and install metadata for DeltaSeed. The sign-in footer links
  to the changelog. Identity and About now have localized browser titles.

- The API client now describes only endpoints this template serves. 77 methods that
  called the retrieval stack — collections, documents, the editor, lineage versions,
  benchmarks, IM channels, skills, MCP servers, provider keys, conversation shares and
  the chat extras the AI module does not implement — are gone, together with the 68 type
  declarations nothing referenced any more: `api/client.ts` went from 1,329 to 627 lines
  and `api/types.ts` from 1,729 to 588. What remains still covers the routes a deployment
  actually mounts, including the ones no screen calls yet (chat conversations, identity
  configuration, OAuth unlinking).
- The sign-in screen offers passkeys only when the deployment reports them. With the
  identity module off the providers endpoint answers 404, and the default no longer shows
  a button that could only fail.
- The repository pill on the sign-in screen is a plain link. It used to show a live star
  count from an endpoint this template does not serve; the shape of the pill is unchanged.
- The container smoke test now asserts the identity module is mounted and that
  `/api/v1/auth/providers` answers, instead of asserting that no feature is enabled.
- Conversations no longer carry a `collection_name`: the field was a leftover from the
  retrieval stack and is gone from the storage contract, both backends and the API.
- `provider: none` now leaves the AI module unmounted even when `DELTASEED_AI_ENABLED`
  is set, instead of mounting routes that could only fail.
- Deleting a workspace now also drops its billing record, so a later Stripe event for
  that customer can no longer be attributed to a workspace that no longer exists.
- `components/layout/AppShell.tsx` is now only the DeltaSeed wiring (stores → props);
  the layout itself lives in the shell kit and is reused unchanged by future projects.
- `GET /blobs/...` authorizes avatar ACLs only. Rows left behind by a retrieval product
  (document chunks, editor images, chat attachments) now answer 404 instead of reaching a
  storage method this template does not have.
- A workspace view no longer reports `collection_count`; the field was a leftover from
  the retrieval stack and the workspace directory shows members only.
- Settings now lives under `/settings/:tab`; `/settings` redirects to `/settings/profile`.
  The workspace card, the SSO card and the billing card share one tab, and the platform
  policy card sits next to the user directory instead of at the bottom of a single page.
- `stores/workspaceStore.ts` keeps theme and locale only. Sidebar, chat-history, upload and
  tour state were unused leftovers from the retrieval stack; the shell persists its own
  collapse preference.
- Registration no longer imports a router that does not exist. An account created while
  SMTP verification was required raised an `ImportError` instead of sending the
  verification mail; the mailer now lives in `interfaces/notifications.py`, and
  registration answers 503 when verification is configured but the identity module is off,
  rather than creating an account nothing could verify.

### Removed

- The retrieval engine: document parsing, chunking, embeddings, vector search,
  bi-temporal versioning, cross-references and ingestion jobs.
- Connectors, MCP tooling, benchmarks, skills and the chat-with-documents experience.
- Model catalog, provider key pools and pricing tables; usage is reported in tokens only.

- Unused translations for retired screens across all seven locales and the unused
  document diff badge, reducing the initial JavaScript download.

- The update checker (`stores/updateStore.ts`, `hooks/useUpdateWatcher.tsx` and the
  release-notes parser). It polled `/api/v1/system/check-update`, which no deployment of
  this template serves, and nothing rendered it.
- DeltaRAG Studio's release notes (`components/settings/aboutContent.ts` and
  `rcReleaseNotes.ts`). `aboutContent.ts` now carries only the version and the repository
  URL — corrected to the repository this template actually lives at.
- Retrieval-era helpers with no caller: chat routes, conversation grouping, editor drafts,
  the benchmark stream hook and the markdown render throttle.
- The collection access-control layer in `auth.py` — the tenant map, per-collection
  grants, `access_level`, `annotate_collections`, `collection_access_detail` and
  `set_collection_access`, about 250 lines with no caller since the retrieval stack left
  the template. `collection_tenants` and `collection_acl` are no longer written to the
  RBAC state, and deleting a workspace no longer reports `removed_collections`.
- The orphan `ImChannelUpsert` request model, which described an IM channel bound to a
  knowledge collection and had no router.
- Frontend dependencies nothing imported: the rich-text editor (Tiptap), Markdown, KaTeX
  and Mermaid rendering, `diff`, the data table and resizable-panel libraries and the icon
  pack — 16 packages and 480 transitive installs. The Markdown, Mermaid, currency and
  reply-disclosure helpers went with them; each was referenced only by its own test. The
  production bundle is unchanged, because the bundler already dropped all of it.
- Styles for the views that left with the retrieval stack: chat Markdown, the Highlight.js
  theme, the editor prose rules, the thinking shimmer, the tab-slide transitions and four
  landing-page animations — 285 lines of CSS that no component referenced.

### Fixed

- Chat usage preserves provider-reported zeros and counts observed streaming output
  even after a disconnect. Failed streams without output or reported usage add no event.
- Delayed Stripe subscription webhooks no longer overwrite a newer plan or restore
  a subscription that has already ended.
- The deployment archive defaults to SQLite and includes the PostgreSQL and Redis
  overlays for deployments that need them.
- Existing StackSprout `ss_` API keys keep working after an upgrade to DeltaSeed.
  New keys use `ds_` and existing scopes and revocations continue to apply.
- Container images include the PostgreSQL and Redis drivers used by the Compose overlays.
  CI starts both services and verifies administrator signup and usage with the built image.
- Restored the logo used by the sign-in page, browser icon and offline page.
  Installed app shortcuts now open members, usage, workspace settings and API keys.
