"""PostgreSQL storage backend with optional row-level security."""

from __future__ import annotations

import json
import uuid
from collections.abc import Iterable
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Any

from deltaseed.config import validate_postgres_rls_role
from deltaseed.storage.base import StorageBackend
from deltaseed.storage.migrations import SchemaMigration
from deltaseed.storage.tenant_context import current_tenant_context

POSTGRES_SCHEMA = """
CREATE TABLE IF NOT EXISTS system_settings (
    key             TEXT PRIMARY KEY,
    value_json      JSONB NOT NULL,
    updated_at      TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS api_keys (
    key_id       TEXT PRIMARY KEY,
    name         TEXT NOT NULL,
    key_hash     TEXT UNIQUE NOT NULL,
    prefix       TEXT NOT NULL,
    tenant_id    TEXT NOT NULL DEFAULT 'default',
    created_by   TEXT NOT NULL DEFAULT '',
    scopes_json  JSONB NOT NULL DEFAULT '[]'::jsonb,
    last_used_at TIMESTAMPTZ,
    created_at   TIMESTAMPTZ NOT NULL,
    revoked_at   TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_api_keys_tenant ON api_keys(tenant_id);

CREATE TABLE IF NOT EXISTS usage_events (
    event_id       TEXT PRIMARY KEY,
    tenant_id      TEXT NOT NULL DEFAULT 'default',
    user_id        TEXT NOT NULL DEFAULT '',
    source         TEXT NOT NULL,
    provider       TEXT NOT NULL DEFAULT '',
    model          TEXT NOT NULL DEFAULT '',
    operation      TEXT NOT NULL DEFAULT '',
    prompt_tokens  INTEGER NOT NULL DEFAULT 0,
    output_tokens  INTEGER NOT NULL DEFAULT 0,
    total_tokens   INTEGER NOT NULL DEFAULT 0,
    estimated      BOOLEAN NOT NULL DEFAULT TRUE,
    ref_id         TEXT NOT NULL DEFAULT '',
    metadata_json  JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at     TIMESTAMPTZ NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_usage_tenant_time ON usage_events(tenant_id, created_at);
CREATE INDEX IF NOT EXISTS idx_usage_user_time ON usage_events(user_id, created_at);

CREATE TABLE IF NOT EXISTS blob_acl (
    blob_uri       TEXT NOT NULL,
    resource_kind  TEXT NOT NULL,
    resource_id    TEXT NOT NULL,
    tenant_id      TEXT NOT NULL DEFAULT 'default',
    owner_user_id  TEXT NOT NULL DEFAULT '',
    created_at     TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (blob_uri, resource_kind, resource_id)
);
CREATE INDEX IF NOT EXISTS idx_blob_acl_uri ON blob_acl(blob_uri);

CREATE TABLE IF NOT EXISTS chat_conversations (
    conversation_id TEXT PRIMARY KEY,
    tenant_id       TEXT NOT NULL DEFAULT 'default',
    owner_user_id   TEXT NOT NULL DEFAULT '',
    title           TEXT NOT NULL DEFAULT 'New chat',
    model           TEXT NOT NULL DEFAULT '',
    created_at      TIMESTAMPTZ NOT NULL,
    updated_at      TIMESTAMPTZ NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_chat_conv_tenant ON chat_conversations(tenant_id, updated_at);

CREATE TABLE IF NOT EXISTS chat_messages (
    message_id       TEXT PRIMARY KEY,
    conversation_id  TEXT NOT NULL REFERENCES chat_conversations(conversation_id) ON DELETE CASCADE,
    role             TEXT NOT NULL,
    content          TEXT NOT NULL DEFAULT '',
    thinking         TEXT NOT NULL DEFAULT '',
    tool_calls_json  JSONB NOT NULL DEFAULT '[]'::jsonb,
    attachments_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    model            TEXT NOT NULL DEFAULT '',
    reasoning_effort TEXT NOT NULL DEFAULT 'medium',
    follow_ups_json  JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at       TIMESTAMPTZ NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_chat_msg_conv ON chat_messages(conversation_id, created_at);

CREATE TABLE IF NOT EXISTS conversation_shares (
    token           TEXT PRIMARY KEY,
    conversation_id TEXT UNIQUE NOT NULL REFERENCES chat_conversations(conversation_id) ON DELETE CASCADE,
    tenant_id       TEXT NOT NULL DEFAULT 'default',
    scope           TEXT NOT NULL DEFAULT 'workspace',
    tenant_ids_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    allow_clone     BOOLEAN NOT NULL DEFAULT TRUE,
    created_by      TEXT NOT NULL DEFAULT '',
    created_at      TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS module_documents (
    tenant_id       TEXT NOT NULL DEFAULT 'default',
    collection      TEXT NOT NULL,
    doc_id          TEXT NOT NULL,
    owner_user_id   TEXT NOT NULL DEFAULT '',
    data_json       JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at      TIMESTAMPTZ NOT NULL,
    updated_at      TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (tenant_id, collection, doc_id)
);
CREATE INDEX IF NOT EXISTS idx_module_docs_tenant_col
    ON module_documents(tenant_id, collection, updated_at);

CREATE TABLE IF NOT EXISTS schema_migrations (
    id          TEXT PRIMARY KEY,
    applied_at  TIMESTAMPTZ NOT NULL
);
"""

# Tables that carry a tenant_id column and therefore can be protected by RLS.
RLS_TABLES = (
    "api_keys",
    "usage_events",
    "blob_acl",
    "chat_conversations",
    "conversation_shares",
    "module_documents",
)


def _now() -> datetime:
    return datetime.now(UTC)


def _as_dt(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=UTC)
    parsed = datetime.fromisoformat(str(value))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


class PostgresStorage(StorageBackend):
    """Storage backend for production deployments that need shared state."""

    backend_name = "postgres"

    def __init__(
        self,
        dsn: str,
        *,
        rls_enabled: bool = False,
        rls_role: str = "",
        pool_min_size: int = 1,
        pool_max_size: int = 10,
    ) -> None:
        self.dsn = dsn
        self.rls_enabled = rls_enabled
        self.rls_role = validate_postgres_rls_role(rls_role)
        self.pool_min_size = pool_min_size
        self.pool_max_size = pool_max_size
        self._pool: Any | None = None

    @property
    def pool(self) -> Any:
        if self._pool is None:
            raise RuntimeError("PostgresStorage not initialized; call await init() first.")
        return self._pool

    def _tenant(self) -> str:
        return current_tenant_context().tenant_id or "default"

    @asynccontextmanager
    async def acquire(self):
        from psycopg.rows import dict_row

        async with self.pool.connection() as conn:
            conn.row_factory = dict_row
            if self.rls_role:
                await conn.execute(f"SET LOCAL ROLE {self.rls_role}")
            await conn.execute("SELECT set_config('app.tenant_id', %s, true)", (self._tenant(),))
            async with conn.transaction():
                yield conn

    async def init(self) -> None:
        from psycopg.rows import dict_row
        from psycopg_pool import AsyncConnectionPool

        self._pool = AsyncConnectionPool(
            conninfo=self.dsn,
            min_size=self.pool_min_size,
            max_size=self.pool_max_size,
            kwargs={"row_factory": dict_row},
            open=False,
        )
        await self._pool.open(wait=True)
        try:
            async with self.pool.connection() as conn:
                await conn.execute(POSTGRES_SCHEMA)
                if self.rls_enabled:
                    await self._apply_rls(conn)
        except BaseException:
            await self.close()
            raise

    async def _apply_rls(self, conn: Any) -> None:
        for table in RLS_TABLES:
            await conn.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
            await conn.execute(
                f"""
                DO $$
                BEGIN
                    IF NOT EXISTS (
                        SELECT 1 FROM pg_policies
                        WHERE tablename = '{table}' AND policyname = '{table}_tenant_isolation'
                    ) THEN
                        CREATE POLICY {table}_tenant_isolation ON {table}
                            USING (tenant_id = current_setting('app.tenant_id', true))
                            WITH CHECK (tenant_id = current_setting('app.tenant_id', true));
                    END IF;
                END
                $$;
                """
            )

    async def close(self) -> None:
        if self._pool is not None:
            await self._pool.close()
            self._pool = None

    # --- settings --------------------------------------------------------
    async def get_setting(self, key: str) -> tuple[dict[str, Any], datetime] | None:
        async with self.acquire() as conn:
            cur = await conn.execute(
                "SELECT value_json, updated_at FROM system_settings WHERE key = %s", (key,)
            )
            row = await cur.fetchone()
        if row is None:
            return None
        value = row["value_json"]
        if isinstance(value, str):
            value = json.loads(value)
        return value, _as_dt(row["updated_at"]) or _now()

    async def put_setting(self, key: str, value: dict[str, Any]) -> datetime:
        stamp = _now()
        async with self.acquire() as conn:
            await conn.execute(
                "INSERT INTO system_settings(key, value_json, updated_at) VALUES(%s,%s,%s) "
                "ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json, "
                "updated_at=excluded.updated_at",
                (key, json.dumps(value, ensure_ascii=False), stamp),
            )
        return stamp

    async def compare_and_put_setting(
        self, key: str, value: dict[str, Any], expected: datetime | None
    ) -> bool:
        stamp = _now()
        payload = json.dumps(value, ensure_ascii=False)
        async with self.acquire() as conn:
            if expected is None:
                cur = await conn.execute(
                    "INSERT INTO system_settings(key, value_json, updated_at) VALUES(%s,%s,%s) "
                    "ON CONFLICT(key) DO NOTHING",
                    (key, payload, stamp),
                )
            else:
                cur = await conn.execute(
                    "UPDATE system_settings SET value_json=%s, updated_at=%s "
                    "WHERE key=%s AND updated_at=%s",
                    (payload, stamp, key, expected),
                )
            return cur.rowcount > 0

    # --- API keys --------------------------------------------------------
    async def create_api_key(
        self,
        *,
        key_id: str,
        name: str,
        key_hash: str,
        prefix: str,
        tenant_id: str,
        created_by: str,
        scopes: list[str],
    ) -> dict[str, Any]:
        stamp = _now()
        record = {
            "key_id": key_id,
            "name": name,
            "prefix": prefix,
            "tenant_id": tenant_id or "default",
            "created_by": created_by,
            "scopes": list(scopes),
            "created_at": stamp.isoformat(),
            "last_used_at": None,
            "revoked_at": None,
        }
        async with self.acquire() as conn:
            await conn.execute(
                "INSERT INTO api_keys(key_id, name, key_hash, prefix, tenant_id, created_by, "
                "scopes_json, created_at) VALUES(%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    key_id, name, key_hash, prefix, record["tenant_id"], created_by,
                    json.dumps(record["scopes"], ensure_ascii=False), stamp,
                ),
            )
        return record

    async def list_api_keys(self, tenant_id: str) -> list[dict[str, Any]]:
        async with self.acquire() as conn:
            cur = await conn.execute(
                "SELECT key_id, name, prefix, tenant_id, created_by, scopes_json, last_used_at, "
                "created_at, revoked_at FROM api_keys WHERE tenant_id = %s "
                "ORDER BY created_at DESC",
                (tenant_id,),
            )
            rows = await cur.fetchall()
        out = []
        for row in rows:
            item = dict(row)
            scopes = item.pop("scopes_json") or []
            item["scopes"] = json.loads(scopes) if isinstance(scopes, str) else scopes
            out.append(item)
        return out

    async def get_api_key_by_hash(self, key_hash: str) -> dict[str, Any] | None:
        async with self.acquire() as conn:
            cur = await conn.execute(
                "SELECT key_id, name, prefix, tenant_id, created_by, scopes_json, last_used_at, "
                "created_at, revoked_at FROM api_keys WHERE key_hash = %s",
                (key_hash,),
            )
            row = await cur.fetchone()
        if row is None:
            return None
        item = dict(row)
        scopes = item.pop("scopes_json") or []
        item["scopes"] = json.loads(scopes) if isinstance(scopes, str) else scopes
        return item

    async def touch_api_key(self, key_id: str) -> None:
        async with self.acquire() as conn:
            await conn.execute(
                "UPDATE api_keys SET last_used_at = %s WHERE key_id = %s", (_now(), key_id)
            )

    async def revoke_api_key(self, key_id: str, tenant_id: str) -> bool:
        async with self.acquire() as conn:
            cur = await conn.execute(
                "UPDATE api_keys SET revoked_at = %s WHERE key_id = %s AND tenant_id = %s "
                "AND revoked_at IS NULL",
                (_now(), key_id, tenant_id),
            )
            return cur.rowcount > 0

    # --- usage -----------------------------------------------------------
    async def record_usage(self, events: list[dict[str, Any]]) -> None:
        if not events:
            return
        async with self.acquire() as conn:
            for e in events:
                await conn.execute(
                    "INSERT INTO usage_events(event_id, tenant_id, user_id, source, provider, "
                    "model, operation, prompt_tokens, output_tokens, total_tokens, estimated, "
                    "ref_id, metadata_json, created_at) "
                    "VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) "
                    "ON CONFLICT(event_id) DO NOTHING",
                    (
                        e.get("event_id") or uuid.uuid4().hex,
                        e.get("tenant_id", "default"),
                        e.get("user_id", ""),
                        e.get("source", ""),
                        e.get("provider", ""),
                        e.get("model", ""),
                        e.get("operation", ""),
                        int(e.get("prompt_tokens") or 0),
                        int(e.get("output_tokens") or 0),
                        int(e.get("total_tokens") or 0),
                        bool(e.get("estimated", True)),
                        e.get("ref_id", ""),
                        json.dumps(e.get("metadata") or {}, ensure_ascii=False),
                        _as_dt(e.get("created_at")) or _now(),
                    ),
                )

    async def usage_rows(
        self, tenant_id: str, *, since: str, user_id: str = ""
    ) -> list[dict[str, Any]]:
        sql = (
            "SELECT event_id, tenant_id, user_id, source, provider, model, operation, "
            "prompt_tokens, output_tokens, total_tokens, estimated, ref_id, metadata_json, "
            "created_at FROM usage_events WHERE tenant_id = %s AND created_at >= %s"
        )
        args: list[Any] = [tenant_id, _as_dt(since)]
        if user_id:
            sql += " AND user_id = %s"
            args.append(user_id)
        async with self.acquire() as conn:
            cur = await conn.execute(sql + " ORDER BY created_at DESC", tuple(args))
            rows = await cur.fetchall()
        out = []
        for row in rows:
            item = dict(row)
            meta = item.pop("metadata_json") or {}
            item["metadata"] = json.loads(meta) if isinstance(meta, str) else meta
            item["created_at"] = _as_dt(item["created_at"]).isoformat()
            out.append(item)
        return out

    # --- blob ACLs -------------------------------------------------------
    async def add_blob_acl(
        self,
        *,
        blob_uri: str,
        resource_kind: str,
        resource_id: str,
        tenant_id: str,
        owner_user_id: str = "",
    ) -> None:
        async with self.acquire() as conn:
            await conn.execute(
                "INSERT INTO blob_acl(blob_uri, resource_kind, resource_id, tenant_id, "
                "owner_user_id, created_at) VALUES(%s,%s,%s,%s,%s,%s) "
                "ON CONFLICT(blob_uri, resource_kind, resource_id) DO NOTHING",
                (blob_uri, resource_kind, resource_id, tenant_id, owner_user_id, _now()),
            )

    async def list_blob_acls(self, blob_uri: str) -> list[dict[str, Any]]:
        async with self.acquire() as conn:
            cur = await conn.execute(
                "SELECT blob_uri, resource_kind, resource_id, tenant_id, owner_user_id, created_at "
                "FROM blob_acl WHERE blob_uri = %s",
                (blob_uri,),
            )
            return [dict(r) for r in await cur.fetchall()]

    async def delete_blob_acls_for_resource(self, resource_kind: str, resource_id: str) -> None:
        async with self.acquire() as conn:
            await conn.execute(
                "DELETE FROM blob_acl WHERE resource_kind = %s AND resource_id = %s",
                (resource_kind, resource_id),
            )

    # --- conversations ---------------------------------------------------
    async def create_conversation(
        self,
        *,
        conversation_id: str,
        title: str,
        model: str = "",
        tenant_id: str = "default",
        owner_user_id: str = "",
    ) -> dict[str, Any]:
        stamp = _now()
        async with self.acquire() as conn:
            await conn.execute(
                "INSERT INTO chat_conversations(conversation_id, tenant_id, owner_user_id, title, "
                "model, created_at, updated_at) VALUES(%s,%s,%s,%s,%s,%s,%s)",
                (conversation_id, tenant_id, owner_user_id, title or "New chat", model, stamp, stamp),
            )
        return {
            "conversation_id": conversation_id,
            "tenant_id": tenant_id,
            "owner_user_id": owner_user_id,
            "title": title or "New chat",
            "model": model,
            "created_at": stamp.isoformat(),
            "updated_at": stamp.isoformat(),
        }

    def _conv(self, row: Any) -> dict[str, Any]:
        item = dict(row)
        for key in ("created_at", "updated_at"):
            if item.get(key) is not None:
                item[key] = _as_dt(item[key]).isoformat()
        return item

    async def get_conversation(self, conversation_id: str) -> dict[str, Any] | None:
        async with self.acquire() as conn:
            cur = await conn.execute(
                "SELECT conversation_id, tenant_id, owner_user_id, title, model, created_at, "
                "updated_at FROM chat_conversations WHERE conversation_id = %s",
                (conversation_id,),
            )
            row = await cur.fetchone()
        return self._conv(row) if row is not None else None

    async def list_conversations(
        self,
        limit: int = 50,
        *,
        tenant_id: str | None = None,
        owner_user_id: str | None = None,
    ) -> list[dict[str, Any]]:
        sql = (
            "SELECT conversation_id, tenant_id, owner_user_id, title, model, created_at, "
            "updated_at FROM chat_conversations WHERE TRUE"
        )
        args: list[Any] = []
        if tenant_id is not None:
            sql += " AND tenant_id = %s"
            args.append(tenant_id)
        if owner_user_id is not None:
            sql += " AND owner_user_id = %s"
            args.append(owner_user_id)
        sql += " ORDER BY updated_at DESC LIMIT %s"
        args.append(max(1, min(int(limit), 500)))
        async with self.acquire() as conn:
            cur = await conn.execute(sql, tuple(args))
            return [self._conv(r) for r in await cur.fetchall()]

    async def update_conversation(
        self,
        conversation_id: str,
        *,
        title: str | None = None,
        model: str | None = None,
    ) -> dict[str, Any] | None:
        sets, args = ["updated_at = %s"], [_now()]
        if title is not None:
            sets.append("title = %s")
            args.append(title)
        if model is not None:
            sets.append("model = %s")
            args.append(model)
        args.append(conversation_id)
        async with self.acquire() as conn:
            await conn.execute(
                f"UPDATE chat_conversations SET {', '.join(sets)} WHERE conversation_id = %s",
                tuple(args),
            )
        return await self.get_conversation(conversation_id)

    async def update_conversation_ownership(
        self, conversation_id: str, *, tenant_id: str, owner_user_id: str = ""
    ) -> None:
        async with self.acquire() as conn:
            await conn.execute(
                "UPDATE chat_conversations SET tenant_id = %s, owner_user_id = %s "
                "WHERE conversation_id = %s",
                (tenant_id, owner_user_id, conversation_id),
            )

    async def delete_conversation(self, conversation_id: str) -> bool:
        async with self.acquire() as conn:
            cur = await conn.execute(
                "DELETE FROM chat_conversations WHERE conversation_id = %s", (conversation_id,)
            )
            return cur.rowcount > 0

    async def find_conversation_owner(self, conversation_id: str) -> str | None:
        async with self.acquire() as conn:
            cur = await conn.execute(
                "SELECT tenant_id FROM chat_conversations WHERE conversation_id = %s",
                (conversation_id,),
            )
            row = await cur.fetchone()
        return row["tenant_id"] if row is not None else None

    async def append_chat_message(
        self,
        *,
        message_id: str,
        conversation_id: str,
        role: str,
        content: str,
        thinking: str = "",
        tool_calls: list[dict[str, Any]] | None = None,
        attachments: list[dict[str, Any]] | None = None,
        model: str = "",
        reasoning_effort: str = "medium",
    ) -> dict[str, Any]:
        stamp = _now()
        record = {
            "message_id": message_id,
            "conversation_id": conversation_id,
            "role": role,
            "content": content,
            "thinking": thinking,
            "tool_calls": tool_calls or [],
            "attachments": attachments or [],
            "model": model,
            "reasoning_effort": reasoning_effort,
            "follow_ups": [],
            "created_at": stamp.isoformat(),
        }
        async with self.acquire() as conn:
            await conn.execute(
                "INSERT INTO chat_messages(message_id, conversation_id, role, content, thinking, "
                "tool_calls_json, attachments_json, model, reasoning_effort, follow_ups_json, "
                "created_at) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    message_id, conversation_id, role, content, thinking,
                    json.dumps(record["tool_calls"], ensure_ascii=False),
                    json.dumps(record["attachments"], ensure_ascii=False),
                    model, reasoning_effort, "[]", stamp,
                ),
            )
            await conn.execute(
                "UPDATE chat_conversations SET updated_at = %s WHERE conversation_id = %s",
                (stamp, conversation_id),
            )
        return record

    async def list_chat_messages(self, conversation_id: str) -> list[dict[str, Any]]:
        async with self.acquire() as conn:
            cur = await conn.execute(
                "SELECT message_id, conversation_id, role, content, thinking, tool_calls_json, "
                "attachments_json, model, reasoning_effort, follow_ups_json, created_at "
                "FROM chat_messages WHERE conversation_id = %s ORDER BY created_at ASC",
                (conversation_id,),
            )
            rows = await cur.fetchall()
        out = []
        for row in rows:
            item = dict(row)
            for key in ("tool_calls", "attachments", "follow_ups"):
                raw = item.pop(f"{key}_json") or []
                item[key] = json.loads(raw) if isinstance(raw, str) else raw
            item["created_at"] = _as_dt(item["created_at"]).isoformat()
            out.append(item)
        return out

    async def delete_chat_message(self, conversation_id: str, message_id: str) -> bool:
        async with self.acquire() as conn:
            cur = await conn.execute(
                "DELETE FROM chat_messages WHERE conversation_id = %s AND message_id = %s",
                (conversation_id, message_id),
            )
            return cur.rowcount > 0

    async def save_chat_follow_ups(
        self, conversation_id: str, message_id: str, questions: list[str]
    ) -> None:
        async with self.acquire() as conn:
            await conn.execute(
                "UPDATE chat_messages SET follow_ups_json = %s WHERE conversation_id = %s "
                "AND message_id = %s",
                (json.dumps(questions, ensure_ascii=False), conversation_id, message_id),
            )

    # --- shares ----------------------------------------------------------
    def _share(self, row: Any) -> dict[str, Any]:
        item = dict(row)
        raw = item.pop("tenant_ids_json", []) or []
        item["tenant_ids"] = json.loads(raw) if isinstance(raw, str) else raw
        item["allow_clone"] = bool(item.get("allow_clone"))
        if item.get("created_at") is not None:
            item["created_at"] = _as_dt(item["created_at"]).isoformat()
        return item

    async def upsert_conversation_share(
        self,
        *,
        conversation_id: str,
        tenant_id: str,
        scope: str,
        tenant_ids: list[str],
        allow_clone: bool,
        created_by: str = "",
    ) -> dict[str, Any]:
        async with self.acquire() as conn:
            cur = await conn.execute(
                "SELECT token, created_at FROM conversation_shares WHERE conversation_id = %s",
                (conversation_id,),
            )
            existing = await cur.fetchone()
            token = existing["token"] if existing else uuid.uuid4().hex
            created_at = existing["created_at"] if existing else _now()
            await conn.execute(
                "INSERT INTO conversation_shares(token, conversation_id, tenant_id, scope, "
                "tenant_ids_json, allow_clone, created_by, created_at) "
                "VALUES(%s,%s,%s,%s,%s,%s,%s,%s) "
                "ON CONFLICT(conversation_id) DO UPDATE SET tenant_id=excluded.tenant_id, "
                "scope=excluded.scope, tenant_ids_json=excluded.tenant_ids_json, "
                "allow_clone=excluded.allow_clone",
                (
                    token, conversation_id, tenant_id, scope,
                    json.dumps(tenant_ids, ensure_ascii=False), bool(allow_clone),
                    created_by, created_at,
                ),
            )
        return {
            "token": token,
            "conversation_id": conversation_id,
            "tenant_id": tenant_id,
            "scope": scope,
            "tenant_ids": list(tenant_ids),
            "allow_clone": bool(allow_clone),
            "created_by": created_by,
            "created_at": _as_dt(created_at).isoformat(),
        }

    async def get_conversation_share(self, conversation_id: str) -> dict[str, Any] | None:
        async with self.acquire() as conn:
            cur = await conn.execute(
                "SELECT token, conversation_id, tenant_id, scope, tenant_ids_json, allow_clone, "
                "created_by, created_at FROM conversation_shares WHERE conversation_id = %s",
                (conversation_id,),
            )
            row = await cur.fetchone()
        return self._share(row) if row is not None else None

    async def get_share_by_token(self, token: str) -> dict[str, Any] | None:
        async with self.acquire() as conn:
            cur = await conn.execute(
                "SELECT token, conversation_id, tenant_id, scope, tenant_ids_json, allow_clone, "
                "created_by, created_at FROM conversation_shares WHERE token = %s",
                (token,),
            )
            row = await cur.fetchone()
        return self._share(row) if row is not None else None

    async def delete_conversation_share(self, conversation_id: str) -> bool:
        async with self.acquire() as conn:
            cur = await conn.execute(
                "DELETE FROM conversation_shares WHERE conversation_id = %s", (conversation_id,)
            )
            return cur.rowcount > 0

    # --- tenant-scoped module documents ---------------------------------
    @staticmethod
    def _module_doc(row: dict[str, Any]) -> dict[str, Any]:
        raw = row.get("data_json")
        data = json.loads(raw) if isinstance(raw, str) else (raw or {})
        return {
            "tenant_id": row["tenant_id"],
            "collection": row["collection"],
            "doc_id": row["doc_id"],
            "owner_user_id": row["owner_user_id"],
            "data": data,
            "created_at": _as_dt(row["created_at"]).isoformat(),
            "updated_at": _as_dt(row["updated_at"]).isoformat(),
        }

    async def put_module_document(
        self,
        *,
        collection: str,
        doc_id: str,
        tenant_id: str,
        data: dict[str, Any],
        owner_user_id: str = "",
    ) -> dict[str, Any]:
        now = _now()
        payload = json.dumps(data, ensure_ascii=False)
        async with self.acquire() as conn:
            cur = await conn.execute(
                "INSERT INTO module_documents(tenant_id, collection, doc_id, owner_user_id, "
                "data_json, created_at, updated_at) VALUES(%s,%s,%s,%s,%s::jsonb,%s,%s) "
                "ON CONFLICT(tenant_id, collection, doc_id) DO UPDATE SET "
                "data_json = excluded.data_json, "
                "owner_user_id = CASE WHEN excluded.owner_user_id <> '' THEN excluded.owner_user_id "
                "ELSE module_documents.owner_user_id END, "
                "updated_at = excluded.updated_at "
                "RETURNING tenant_id, collection, doc_id, owner_user_id, data_json, "
                "created_at, updated_at",
                (tenant_id, collection, doc_id, owner_user_id, payload, now, now),
            )
            row = await cur.fetchone()
        assert row is not None
        return self._module_doc(row)

    async def get_module_document(
        self, *, collection: str, doc_id: str, tenant_id: str
    ) -> dict[str, Any] | None:
        async with self.acquire() as conn:
            cur = await conn.execute(
                "SELECT tenant_id, collection, doc_id, owner_user_id, data_json, created_at, "
                "updated_at FROM module_documents "
                "WHERE tenant_id = %s AND collection = %s AND doc_id = %s",
                (tenant_id, collection, doc_id),
            )
            row = await cur.fetchone()
        return self._module_doc(row) if row is not None else None

    async def list_module_documents(
        self,
        *,
        collection: str,
        tenant_id: str,
        limit: int = 50,
        offset: int = 0,
        owner_user_id: str | None = None,
    ) -> list[dict[str, Any]]:
        clauses = ["tenant_id = %s", "collection = %s"]
        params: list[Any] = [tenant_id, collection]
        if owner_user_id is not None:
            clauses.append("owner_user_id = %s")
            params.append(owner_user_id)
        params.extend([max(1, int(limit)), max(0, int(offset))])
        async with self.acquire() as conn:
            cur = await conn.execute(
                f"SELECT tenant_id, collection, doc_id, owner_user_id, data_json, created_at, "
                f"updated_at FROM module_documents WHERE {' AND '.join(clauses)} "
                f"ORDER BY updated_at DESC, doc_id ASC LIMIT %s OFFSET %s",
                tuple(params),
            )
            rows = await cur.fetchall()
        return [self._module_doc(row) for row in rows]

    async def count_module_documents(
        self,
        *,
        collection: str,
        tenant_id: str,
        owner_user_id: str | None = None,
    ) -> int:
        clauses = ["tenant_id = %s", "collection = %s"]
        params: list[Any] = [tenant_id, collection]
        if owner_user_id is not None:
            clauses.append("owner_user_id = %s")
            params.append(owner_user_id)
        async with self.acquire() as conn:
            cur = await conn.execute(
                f"SELECT COUNT(*) AS cnt FROM module_documents WHERE {' AND '.join(clauses)}",
                tuple(params),
            )
            row = await cur.fetchone()
        return int(row["cnt"]) if row is not None else 0

    async def delete_module_document(
        self, *, collection: str, doc_id: str, tenant_id: str
    ) -> bool:
        async with self.acquire() as conn:
            cur = await conn.execute(
                "DELETE FROM module_documents WHERE tenant_id = %s AND collection = %s "
                "AND doc_id = %s",
                (tenant_id, collection, doc_id),
            )
            return cur.rowcount > 0

    async def apply_migrations(self, migrations: Iterable[SchemaMigration]) -> list[str]:
        applied: list[str] = []
        async with self.pool.connection() as conn:
            for mig in migrations:
                cur = await conn.execute(
                    "SELECT 1 FROM schema_migrations WHERE id = %s", (mig.id,)
                )
                if await cur.fetchone() is not None:
                    continue
                if mig.postgres_sql.strip():
                    await conn.execute(mig.postgres_sql)
                if self.rls_enabled and mig.rls_tables:
                    for table in mig.rls_tables:
                        await conn.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
                        await conn.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
                        await conn.execute(
                            f"DROP POLICY IF EXISTS tenant_isolation_{table} ON {table}"
                        )
                        await conn.execute(
                            f"CREATE POLICY tenant_isolation_{table} ON {table} "
                            "USING (current_setting('app.rls_bypass', true) = 'on' "
                            "OR tenant_id = current_setting('app.current_tenant', true))"
                        )
                await conn.execute(
                    "INSERT INTO schema_migrations(id, applied_at) VALUES(%s, %s)",
                    (mig.id, _now()),
                )
                await conn.commit()
                applied.append(mig.id)
        return applied
