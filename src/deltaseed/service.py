"""Application service facade.

Every HTTP router receives one ``DeltaSeedService``. It owns the durable pieces a
SaaS needs — storage, tenant/RBAC state, API keys, usage accounting, blob storage —
and nothing else. Product features (chat, uploads, ...) are layered on top by routers.
"""

from __future__ import annotations

import logging
import uuid
from pathlib import Path
from typing import Any

from deltaseed import __version__
from deltaseed.auth import RBACManager
from deltaseed.config import DeltaSeedConfig, enforce_demo_config, load_config
from deltaseed.engine.api_keys import (
    API_SCOPES,
    generate_key,
    hash_key,
    key_can,
    looks_like_api_key,
    normalise_scopes,
    public_key_view,
)
from deltaseed.engine.audit import AuditLogService
from deltaseed.engine.demo_mode import DemoRateLimiter
from deltaseed.engine.entitlements import EntitlementService
from deltaseed.engine.jobs import JobRunner
from deltaseed.engine.usage import UsageRecorder
from deltaseed.features.registry import FEATURES
from deltaseed.security import SecretBox
from deltaseed.storage.adapters import InMemoryEventBus, RedisEventBus
from deltaseed.storage.cas import LocalCAS, create_cas
from deltaseed.storage.collections import CollectionHandle, CollectionStore
from deltaseed.storage.factory import create_storage
from deltaseed.storage.migrations import SchemaMigration

logger = logging.getLogger(__name__)


class DeltaSeedService:
    """High-level application facade shared by the REST API and background workers."""

    def __init__(self, cfg: DeltaSeedConfig | None = None) -> None:
        self.cfg = enforce_demo_config(cfg or load_config())
        self.storage = create_storage(self.cfg.storage)
        self.collections = CollectionStore(self.storage)
        self.cas: LocalCAS = create_cas(self.cfg.storage)
        self.secret_box = SecretBox(key_path=self._resolve_master_key_path())
        self.rbac = RBACManager(
            self.storage,
            session_ttl_hours=self.cfg.auth.session_ttl_hours,
            allow_open_signup=self.cfg.auth.allow_open_signup,
            sso_required_plan=self.cfg.sso.required_plan,
        )
        self.demo_limiter = DemoRateLimiter()
        self.usage = UsageRecorder(self.storage, offline=self.cfg.demo.enabled)
        self.event_bus = (
            RedisEventBus(self.cfg.storage.redis_url, prefix=self.cfg.storage.redis_prefix)
            if self.cfg.storage.cache_backend == "redis"
            else InMemoryEventBus()
        )
        self.audit = AuditLogService(self.collections)
        self.entitlements = EntitlementService(self.collections)
        self.jobs = JobRunner(self.collections, event_bus=self.event_bus)
        self._initialized = False
        self.extra_permissions: dict[str, set[str]] = {}
        self.extra_api_scopes: dict[str, str] = {}
        self.allowed_blob_kinds: set[str] = set()
        self.pending_migrations: list[SchemaMigration] = []

    def register_feature_extensions(
        self,
        *,
        permissions: dict[str, tuple[str, ...]] | None = None,
        api_scopes: dict[str, str] | None = None,
        blob_kinds: tuple[str, ...] | None = None,
        migrations: tuple[SchemaMigration, ...] | None = None,
    ) -> None:
        """Register permissions, API scopes, blob kinds, and SQL migrations declared by a Feature."""
        for role, perms in (permissions or {}).items():
            self.extra_permissions.setdefault(role, set()).update(perms)
        if api_scopes:
            self.extra_api_scopes.update(api_scopes)
        if blob_kinds:
            self.allowed_blob_kinds.update(kind for kind in blob_kinds if kind)
        if migrations:
            existing_ids = {m.id for m in self.pending_migrations}
            for mig in migrations:
                if mig.id not in existing_ids:
                    self.pending_migrations.append(mig)
                    existing_ids.add(mig.id)

    def available_api_scopes(self) -> dict[str, str]:
        return {**API_SCOPES, **self.extra_api_scopes}

    def _resolve_master_key_path(self) -> Path:
        if self.cfg.storage.backend == "sqlite":
            return Path(self.cfg.storage.sqlite_path).parent / ".master.key"
        return Path(self.cfg.storage.cas_dir).parent / ".master.key"

    async def start(self) -> None:
        if self._initialized:
            return
        await self.storage.init()
        if self.pending_migrations:
            await self.storage.apply_migrations(self.pending_migrations)
        await self.rbac.backfill_home_workspaces()
        self._initialized = True

    async def stop(self) -> None:
        await self.jobs.shutdown()
        await self.storage.close()
        self._initialized = False

    def collection(self, name: str) -> CollectionHandle:
        """Return a tenant-scoped document collection for a product module."""
        return self.collections.collection(name)

    # --- API keys --------------------------------------------------------
    async def authenticate_api_key(self, token: str) -> dict[str, Any] | None:
        if not token or not looks_like_api_key(token):
            return None
        key = await self.storage.get_api_key_by_hash(hash_key(token))
        if key is None or key.get("revoked_at"):
            return None
        await self.storage.touch_api_key(key["key_id"])
        return key

    def api_key_can(self, key: dict[str, Any], scope: str) -> bool:
        return key_can(key, scope)

    async def list_api_keys(self, tenant_id: str) -> list[dict[str, Any]]:
        return await self.storage.list_api_keys(tenant_id)

    async def create_api_key(
        self, *, name: str, scopes: list[str], tenant_id: str, created_by: str
    ) -> tuple[dict[str, Any], str]:
        """Create a key and return ``(public view, plaintext)``. Plaintext is never stored."""
        clean = normalise_scopes(scopes, extra_scopes=self.extra_api_scopes)
        plaintext, digest, prefix = generate_key()
        record = await self.storage.create_api_key(
            key_id=uuid.uuid4().hex,
            name=name,
            key_hash=digest,
            prefix=prefix,
            tenant_id=tenant_id,
            created_by=created_by,
            scopes=clean,
        )
        return public_key_view(record), plaintext

    async def revoke_api_key(self, key_id: str, tenant_id: str) -> bool:
        return await self.storage.revoke_api_key(key_id, tenant_id)

    # --- health ----------------------------------------------------------
    async def health(self) -> dict[str, Any]:
        return {
            "status": "ok",
            "version": __version__,
            "brand": {"name": self.cfg.brand.name},
            "initialized": self._initialized,
            "storage": self.cfg.storage.backend,
            "cache": self.cfg.storage.cache_backend,
            "ai_enabled": self.cfg.models.llm.enabled,
            "features": [f.key for f in FEATURES if f.is_enabled(self.cfg)],
        }

    def infrastructure_status(self) -> list[dict[str, Any]]:
        return [
            {
                "id": "database",
                "name": "SQLite" if self.cfg.storage.backend == "sqlite" else "PostgreSQL",
                "active": True,
                "mode": self.cfg.storage.backend,
                "endpoint": self.cfg.storage.sqlite_path
                if self.cfg.storage.backend == "sqlite"
                else "postgres",
            },
            {
                "id": "cache",
                "name": "In-memory" if self.cfg.storage.cache_backend == "memory" else "Redis",
                "active": self.cfg.storage.cache_backend == "redis",
                "mode": self.cfg.storage.cache_backend,
                "endpoint": "",
            },
        ]

    # --- usage -----------------------------------------------------------
    async def usage_summary(
        self,
        tenant_id: str,
        *,
        days: int = 30,
        user_id: str = "",
        refresh_pricing: bool = False,
    ) -> dict[str, Any]:
        """`refresh_pricing` is accepted for API compatibility; this template does not
        fetch external price lists, so usage is reported in tokens only."""
        return await self.usage.summary(tenant_id, days=days, user_id=user_id)
