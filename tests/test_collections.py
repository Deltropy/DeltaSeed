"""Tests for the tenant-scoped generic document collection store."""

from __future__ import annotations

import pytest

from deltaseed.storage.collections import CollectionStore
from deltaseed.storage.sqlite import SqliteStorage


async def test_collection_crud_pagination_and_tenant_isolation(tmp_path) -> None:
    storage = SqliteStorage(tmp_path / "collections.db")
    await storage.init()
    try:
        store = CollectionStore(storage)
        tickets = store.collection("tickets")

        created = await tickets.put(
            "t-1", {"title": "Fix SSO", "status": "open"}, tenant_id="ws_a", owner_user_id="u1"
        )
        assert created["doc_id"] == "t-1"
        assert created["tenant_id"] == "ws_a"
        assert created["data"] == {"title": "Fix SSO", "status": "open"}

        # Same doc_id in another workspace is completely isolated.
        other = await tickets.put(
            "t-1", {"title": "Other WS", "status": "closed"}, tenant_id="ws_b", owner_user_id="u2"
        )
        assert other["data"]["title"] == "Other WS"
        assert (await tickets.get("t-1", tenant_id="ws_a"))["data"]["title"] == "Fix SSO"

        # Patch merges fields without losing untouched keys or owner_user_id.
        patched = await tickets.patch("t-1", {"status": "in_progress"}, tenant_id="ws_a")
        assert patched is not None
        assert patched["data"] == {"title": "Fix SSO", "status": "in_progress"}
        assert patched["owner_user_id"] == "u1"
        assert await tickets.patch("missing", {"status": "x"}, tenant_id="ws_a") is None

        # Additional documents + owner filter + pagination.
        await tickets.create({"title": "Second"}, tenant_id="ws_a", owner_user_id="u2")
        await tickets.create({"title": "Third"}, tenant_id="ws_a", owner_user_id="u1")

        assert await tickets.count(tenant_id="ws_a") == 3
        assert await tickets.count(tenant_id="ws_a", owner_user_id="u1") == 2
        assert await tickets.count(tenant_id="ws_b") == 1

        page1 = await tickets.list(tenant_id="ws_a", limit=2, offset=0)
        page2 = await tickets.list(tenant_id="ws_a", limit=2, offset=2)
        assert len(page1) == 2
        assert len(page2) == 1
        assert len({item["doc_id"] for item in page1 + page2}) == 3

        # Delete is strictly tenant-scoped.
        assert await tickets.delete("t-1", tenant_id="ws_a") is True
        assert await tickets.delete("t-1", tenant_id="ws_a") is False
        assert await tickets.get("t-1", tenant_id="ws_a") is None
        assert await tickets.get("t-1", tenant_id="ws_b") is not None
    finally:
        await storage.close()


async def test_collection_validates_identifiers(tmp_path) -> None:
    storage = SqliteStorage(tmp_path / "validate.db")
    await storage.init()
    try:
        store = CollectionStore(storage)
        with pytest.raises(ValueError):
            store.collection("Bad Name!")
        col = store.collection("valid_col-1")
        with pytest.raises(ValueError):
            await col.put("id1", {}, tenant_id="")
        with pytest.raises(ValueError):
            await col.put("", {}, tenant_id="ws_a")
    finally:
        await storage.close()
