"""Tenant-scoped generic document collections for product modules.

Product modules (tickets, projects, forms, jobs, webhooks, ...) can persist structured
JSON records without modifying ``StorageBackend``, ``sqlite.py``, or ``postgres.py``.
Every read and write requires an explicit ``tenant_id`` and runs inside ``tenant_scope``
so PostgreSQL row-level security and SQLite behave identically.
"""

from __future__ import annotations

import re
import uuid
from typing import Any

from deltaseed.storage.base import StorageBackend
from deltaseed.storage.tenant_context import tenant_scope

_COLLECTION_RE = re.compile(r"^[a-z][a-z0-9_-]{0,63}$")


def validate_collection_name(name: str) -> str:
    clean = (name or "").strip()
    if not _COLLECTION_RE.fullmatch(clean):
        raise ValueError(
            "Collection name must match ^[a-z][a-z0-9_-]{0,63}$ (lowercase, 1-64 chars)."
        )
    return clean


def _validate_doc_id(doc_id: str) -> str:
    clean = (doc_id or "").strip()
    if not clean or len(clean) > 128:
        raise ValueError("doc_id must be a non-empty string of at most 128 characters.")
    return clean


def _validate_tenant_id(tenant_id: str) -> str:
    clean = (tenant_id or "").strip()
    if not clean:
        raise ValueError("tenant_id is required for collection operations.")
    return clean


class CollectionHandle:
    """Ergonomic facade bound to a single named collection."""

    def __init__(self, storage: StorageBackend, name: str) -> None:
        self._storage = storage
        self.name = validate_collection_name(name)

    async def create(
        self,
        data: dict[str, Any],
        *,
        tenant_id: str,
        owner_user_id: str = "",
        doc_id: str | None = None,
    ) -> dict[str, Any]:
        """Insert a new document (auto-generating a UUID hex id when omitted)."""
        return await self.put(
            doc_id or uuid.uuid4().hex,
            data,
            tenant_id=tenant_id,
            owner_user_id=owner_user_id,
        )

    async def put(
        self,
        doc_id: str,
        data: dict[str, Any],
        *,
        tenant_id: str,
        owner_user_id: str = "",
    ) -> dict[str, Any]:
        tid = _validate_tenant_id(tenant_id)
        did = _validate_doc_id(doc_id)
        with tenant_scope(tid):
            return await self._storage.put_module_document(
                collection=self.name,
                doc_id=did,
                tenant_id=tid,
                data=dict(data),
                owner_user_id=owner_user_id,
            )

    async def get(self, doc_id: str, *, tenant_id: str) -> dict[str, Any] | None:
        tid = _validate_tenant_id(tenant_id)
        did = _validate_doc_id(doc_id)
        with tenant_scope(tid):
            return await self._storage.get_module_document(
                collection=self.name, doc_id=did, tenant_id=tid
            )

    async def patch(
        self,
        doc_id: str,
        updates: dict[str, Any],
        *,
        tenant_id: str,
    ) -> dict[str, Any] | None:
        """Shallow-merge ``updates`` into an existing document; return None if missing."""
        tid = _validate_tenant_id(tenant_id)
        did = _validate_doc_id(doc_id)
        with tenant_scope(tid):
            existing = await self._storage.get_module_document(
                collection=self.name, doc_id=did, tenant_id=tid
            )
            if existing is None:
                return None
            merged = {**existing["data"], **updates}
            return await self._storage.put_module_document(
                collection=self.name,
                doc_id=did,
                tenant_id=tid,
                data=merged,
                owner_user_id=existing.get("owner_user_id", ""),
            )

    async def list(
        self,
        *,
        tenant_id: str,
        limit: int = 50,
        offset: int = 0,
        owner_user_id: str | None = None,
    ) -> list[dict[str, Any]]:
        tid = _validate_tenant_id(tenant_id)
        with tenant_scope(tid):
            return await self._storage.list_module_documents(
                collection=self.name,
                tenant_id=tid,
                limit=limit,
                offset=offset,
                owner_user_id=owner_user_id,
            )

    async def count(
        self,
        *,
        tenant_id: str,
        owner_user_id: str | None = None,
    ) -> int:
        tid = _validate_tenant_id(tenant_id)
        with tenant_scope(tid):
            return await self._storage.count_module_documents(
                collection=self.name,
                tenant_id=tid,
                owner_user_id=owner_user_id,
            )

    async def delete(self, doc_id: str, *, tenant_id: str) -> bool:
        tid = _validate_tenant_id(tenant_id)
        did = _validate_doc_id(doc_id)
        with tenant_scope(tid):
            return await self._storage.delete_module_document(
                collection=self.name, doc_id=did, tenant_id=tid
            )


class CollectionStore:
    """Factory for named tenant-scoped collections attached to ``DeltaSeedService``."""

    def __init__(self, storage: StorageBackend) -> None:
        self._storage = storage

    def __getitem__(self, name: str) -> CollectionHandle:
        return CollectionHandle(self._storage, name)

    def collection(self, name: str) -> CollectionHandle:
        return CollectionHandle(self._storage, name)
