"""Tenant-scoped workspace audit log backed by the collection store."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from deltaseed.storage.collections import CollectionStore


class AuditLogService:
    """Append-only workspace activity trail for compliance and debugging."""

    COLLECTION = "audit_logs"

    def __init__(self, collections: CollectionStore) -> None:
        self._col = collections.collection(self.COLLECTION)

    async def record(
        self,
        tenant_id: str,
        *,
        actor_id: str,
        action: str,
        resource_kind: str = "",
        resource_id: str = "",
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Record an immutable audit event scoped to ``tenant_id``."""
        clean_action = (action or "").strip()
        if not clean_action:
            raise ValueError("Audit action must be a non-empty string.")
        now = datetime.now(UTC).isoformat()
        # Time-prefixed id keeps natural ordering stable alongside updated_at.
        event_id = f"{now}_{uuid.uuid4().hex[:12]}"
        payload = {
            "actor_id": actor_id or "",
            "action": clean_action,
            "resource_kind": (resource_kind or "").strip(),
            "resource_id": (resource_id or "").strip(),
            "metadata": dict(metadata or {}),
            "timestamp": now,
        }
        doc = await self._col.put(
            event_id,
            payload,
            tenant_id=tenant_id,
            owner_user_id=actor_id or "",
        )
        return self._format(doc)

    async def list(
        self,
        tenant_id: str,
        *,
        limit: int = 50,
        offset: int = 0,
        action: str | None = None,
        resource_kind: str | None = None,
    ) -> dict[str, Any]:
        """List audit events for a workspace, newest first."""
        bounded_limit = max(1, min(int(limit), 200))
        bounded_offset = max(0, int(offset))
        if not action and not resource_kind:
            docs = await self._col.list(
                tenant_id=tenant_id, limit=bounded_limit, offset=bounded_offset
            )
            total = await self._col.count(tenant_id=tenant_id)
            return {
                "items": [self._format(doc) for doc in docs],
                "total": total,
                "limit": bounded_limit,
                "offset": bounded_offset,
            }

        # Filtered scan over recent events (bounded to prevent unbounded memory growth).
        all_docs = await self._col.list(tenant_id=tenant_id, limit=2000, offset=0)
        filtered = [
            doc
            for doc in all_docs
            if (not action or doc["data"].get("action") == action)
            and (not resource_kind or doc["data"].get("resource_kind") == resource_kind)
        ]
        page = filtered[bounded_offset : bounded_offset + bounded_limit]
        return {
            "items": [self._format(doc) for doc in page],
            "total": len(filtered),
            "limit": bounded_limit,
            "offset": bounded_offset,
        }

    @staticmethod
    def _format(doc: dict[str, Any]) -> dict[str, Any]:
        data = doc["data"]
        return {
            "event_id": doc["doc_id"],
            "tenant_id": doc["tenant_id"],
            "actor_id": data.get("actor_id", ""),
            "action": data.get("action", ""),
            "resource_kind": data.get("resource_kind", ""),
            "resource_id": data.get("resource_id", ""),
            "metadata": data.get("metadata") or {},
            "created_at": data.get("timestamp") or doc["created_at"],
        }
