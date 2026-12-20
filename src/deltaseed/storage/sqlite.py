"""SQLite storage backend (zero-dependency default)."""

from __future__ import annotations

import json
import uuid
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import aiosqlite

from deltaseed.storage.base import StorageBackend
from deltaseed.storage.migrations import SchemaMigration

SQLITE_SCHEMA = """
CREATE TABLE IF NOT EXISTS system_settings (
    key             TEXT PRIMARY KEY,
    value_json      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS api_keys (
    key_id       TEXT PRIMARY KEY,
    name         TEXT NOT NULL,
    key_hash     TEXT UNIQUE NOT NULL,
    prefix       TEXT NOT NULL,
    tenant_id    TEXT NOT NULL DEFAULT 'default',
    created_by   TEXT NOT NULL DEFAULT '',
    scopes_json  TEXT NOT NULL DEFAULT '[]',
    last_used_at TEXT,
    created_at   TEXT NOT NULL,
    revoked_at   TEXT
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
    estimated      INTEGER NOT NULL DEFAULT 1,
    ref_id         TEXT NOT NULL DEFAULT '',
    metadata_json  TEXT NOT NULL DEFAULT '{}',
    created_at     TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_usage_tenant_time ON usage_events(tenant_id, created_at);
CREATE INDEX IF NOT EXISTS idx_usage_user_time ON usage_events(user_id, created_at);

CREATE TABLE IF NOT EXISTS blob_acl (
    blob_uri       TEXT NOT NULL,
    resource_kind  TEXT NOT NULL,
    resource_id    TEXT NOT NULL,
    tenant_id      TEXT NOT NULL DEFAULT 'default',
    owner_user_id  TEXT NOT NULL DEFAULT '',
    created_at     TEXT NOT NULL,
    PRIMARY KEY (blob_uri, resource_kind, resource_id)
);
CREATE INDEX IF NOT EXISTS idx_blob_acl_uri ON blob_acl(blob_uri);

CREATE TABLE IF NOT EXISTS chat_conversations (
    conversation_id TEXT PRIMARY KEY,
    tenant_id       TEXT NOT NULL DEFAULT 'default',
    owner_user_id   TEXT NOT NULL DEFAULT '',
    title           TEXT NOT NULL DEFAULT 'New chat',
    model           TEXT NOT NULL DEFAULT '',
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_chat_conv_tenant ON chat_conversations(tenant_id, updated_at);

CREATE TABLE IF NOT EXISTS chat_messages (
    message_id       TEXT PRIMARY KEY,
    conversation_id  TEXT NOT NULL REFERENCES chat_conversations(conversation_id) ON DELETE CASCADE,
    role             TEXT NOT NULL,
    content          TEXT NOT NULL DEFAULT '',
    thinking         TEXT NOT NULL DEFAULT '',
    tool_calls_json  TEXT NOT NULL DEFAULT '[]',
    attachments_json TEXT NOT NULL DEFAULT '[]',
    model            TEXT NOT NULL DEFAULT '',
    reasoning_effort TEXT NOT NULL DEFAULT 'medium',
    follow_ups_json  TEXT NOT NULL DEFAULT '[]',
    created_at       TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_chat_msg_conv ON chat_messages(conversation_id, created_at);

CREATE TABLE IF NOT EXISTS conversation_shares (
    token           TEXT PRIMARY KEY,
    conversation_id TEXT UNIQUE NOT NULL REFERENCES chat_conversations(conversation_id) ON DELETE CASCADE,
    tenant_id       TEXT NOT NULL DEFAULT 'default',
    scope           TEXT NOT NULL DEFAULT 'workspace',
    tenant_ids_json TEXT NOT NULL DEFAULT '[]',
    allow_clone     INTEGER NOT NULL DEFAULT 1,
    created_by      TEXT NOT NULL DEFAULT '',
    created_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS module_documents (
    tenant_id       TEXT NOT NULL DEFAULT 'default',
    collection      TEXT NOT NULL,
    doc_id          TEXT NOT NULL,
    owner_user_id   TEXT NOT NULL DEFAULT '',
    data_json       TEXT NOT NULL DEFAULT '{}',
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL,
    PRIMARY KEY (tenant_id, collection, doc_id)
);
CREATE INDEX IF NOT EXISTS idx_module_docs_tenant_col
    ON module_documents(tenant_id, collection, updated_at);

CREATE TABLE IF NOT EXISTS schema_migrations (
    id          TEXT PRIMARY KEY,
    applied_at  TEXT NOT NULL
);
"""


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    dt = datetime.fromisoformat(value)
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def _row(row: Any) -> dict[str, Any]:
    return dict(row) if row is not None else {}


class SqliteStorage(StorageBackend):
    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self._conn: aiosqlite.Connection | None = None

    @property
    def conn(self) -> aiosqlite.Connection:
        if self._conn is None:
            raise RuntimeError("Storage is not initialised.")
        return self._conn

    async def init(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = await aiosqlite.connect(str(self.db_path))
        self._conn.row_factory = aiosqlite.Row
        try:
            await self.conn.execute("PRAGMA journal_mode=WAL;")
            await self.conn.execute("PRAGMA foreign_keys=ON;")
            await self.conn.executescript(SQLITE_SCHEMA)
            await self.conn.commit()
        except BaseException:
            await self.close()
            raise

    async def close(self) -> None:
        if self._conn is not None:
            await self._conn.close()
            self._conn = None

    # --- settings --------------------------------------------------------
    async def get_setting(self, key: str) -> tuple[dict[str, Any], datetime] | None:
        cur = await self.conn.execute(
            "SELECT value_json, updated_at FROM system_settings WHERE key = ?", (key,)
        )
        row = await cur.fetchone()
        if row is None:
            return None
        return json.loads(row["value_json"] or "{}"), _parse_dt(row["updated_at"]) or datetime.now(UTC)

    async def put_setting(self, key: str, value: dict[str, Any]) -> datetime:
        stamp = _now()
        await self.conn.execute(
            "INSERT INTO system_settings(key, value_json, updated_at) VALUES(?,?,?) "
            "ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json, "
            "updated_at=excluded.updated_at",
            (key, json.dumps(value, ensure_ascii=False), stamp),
        )
        await self.conn.commit()
        return _parse_dt(stamp) or datetime.now(UTC)

    async def compare_and_put_setting(
        self, key: str, value: dict[str, Any], expected: datetime | None
    ) -> bool:
        stamp = _now()
        payload = json.dumps(value, ensure_ascii=False)
        if expected is None:
            cur = await self.conn.execute(
                "INSERT OR IGNORE INTO system_settings(key, value_json, updated_at) VALUES(?,?,?)",
                (key, payload, stamp),
            )
        else:
            cur = await self.conn.execute(
                "UPDATE system_settings SET value_json=?, updated_at=? WHERE key=? AND updated_at=?",
                (payload, stamp, key, expected.isoformat()),
            )
        await self.conn.commit()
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
        record = {
            "key_id": key_id,
            "name": name,
            "prefix": prefix,
            "tenant_id": tenant_id or "default",
            "created_by": created_by,
            "scopes": list(scopes),
            "created_at": _now(),
            "last_used_at": None,
            "revoked_at": None,
        }
        await self.conn.execute(
            "INSERT INTO api_keys(key_id, name, key_hash, prefix, tenant_id, created_by, "
            "scopes_json, created_at) VALUES(?,?,?,?,?,?,?,?)",
            (
                key_id, name, key_hash, prefix, record["tenant_id"], created_by,
                json.dumps(record["scopes"], ensure_ascii=False), record["created_at"],
            ),
        )
        await self.conn.commit()
        return record

    async def list_api_keys(self, tenant_id: str) -> list[dict[str, Any]]:
        cur = await self.conn.execute(
            "SELECT key_id, name, prefix, tenant_id, created_by, scopes_json, last_used_at, "
            "created_at, revoked_at FROM api_keys WHERE tenant_id = ? ORDER BY created_at DESC",
            (tenant_id,),
        )
        out = []
        for row in await cur.fetchall():
            item = _row(row)
            item["scopes"] = json.loads(item.pop("scopes_json") or "[]")
            out.append(item)
        return out

    async def get_api_key_by_hash(self, key_hash: str) -> dict[str, Any] | None:
        cur = await self.conn.execute(
            "SELECT key_id, name, prefix, tenant_id, created_by, scopes_json, last_used_at, "
            "created_at, revoked_at FROM api_keys WHERE key_hash = ?",
            (key_hash,),
        )
        row = await cur.fetchone()
        if row is None:
            return None
        item = _row(row)
        item["scopes"] = json.loads(item.pop("scopes_json") or "[]")
        return item

    async def touch_api_key(self, key_id: str) -> None:
        await self.conn.execute(
            "UPDATE api_keys SET last_used_at = ? WHERE key_id = ?", (_now(), key_id)
        )
        await self.conn.commit()

    async def revoke_api_key(self, key_id: str, tenant_id: str) -> bool:
        cur = await self.conn.execute(
            "UPDATE api_keys SET revoked_at = ? WHERE key_id = ? AND tenant_id = ? "
            "AND revoked_at IS NULL",
            (_now(), key_id, tenant_id),
        )
        await self.conn.commit()
        return cur.rowcount > 0

    # --- usage -----------------------------------------------------------
    async def record_usage(self, events: list[dict[str, Any]]) -> None:
        if not events:
            return
        rows = [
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
                1 if e.get("estimated", True) else 0,
                e.get("ref_id", ""),
                json.dumps(e.get("metadata") or {}, ensure_ascii=False),
                e.get("created_at") or _now(),
            )
            for e in events
        ]
        await self.conn.executemany(
            "INSERT OR IGNORE INTO usage_events(event_id, tenant_id, user_id, source, provider, "
            "model, operation, prompt_tokens, output_tokens, total_tokens, estimated, ref_id, "
            "metadata_json, created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            rows,
        )
        await self.conn.commit()

    async def usage_rows(
        self, tenant_id: str, *, since: str, user_id: str = ""
    ) -> list[dict[str, Any]]:
        sql = (
            "SELECT event_id, tenant_id, user_id, source, provider, model, operation, "
            "prompt_tokens, output_tokens, total_tokens, estimated, ref_id, metadata_json, "
            "created_at FROM usage_events WHERE tenant_id = ? AND created_at >= ?"
        )
        args: list[Any] = [tenant_id, since]
        if user_id:
            sql += " AND user_id = ?"
            args.append(user_id)
        cur = await self.conn.execute(sql + " ORDER BY created_at DESC", tuple(args))
        out = []
        for row in await cur.fetchall():
            item = _row(row)
            item["metadata"] = json.loads(item.pop("metadata_json") or "{}")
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
        await self.conn.execute(
            "INSERT OR REPLACE INTO blob_acl(blob_uri, resource_kind, resource_id, tenant_id, "
            "owner_user_id, created_at) VALUES(?,?,?,?,?,?)",
            (blob_uri, resource_kind, resource_id, tenant_id, owner_user_id, _now()),
        )
        await self.conn.commit()

    async def list_blob_acls(self, blob_uri: str) -> list[dict[str, Any]]:
        cur = await self.conn.execute(
            "SELECT blob_uri, resource_kind, resource_id, tenant_id, owner_user_id, created_at "
            "FROM blob_acl WHERE blob_uri = ?",
            (blob_uri,),
        )
        return [_row(r) for r in await cur.fetchall()]

    async def delete_blob_acls_for_resource(self, resource_kind: str, resource_id: str) -> None:
        await self.conn.execute(
            "DELETE FROM blob_acl WHERE resource_kind = ? AND resource_id = ?",
            (resource_kind, resource_id),
        )
        await self.conn.commit()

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
        await self.conn.execute(
            "INSERT INTO chat_conversations(conversation_id, tenant_id, owner_user_id, title, "
            "model, created_at, updated_at) VALUES(?,?,?,?,?,?,?)",
            (conversation_id, tenant_id, owner_user_id, title or "New chat", model, stamp, stamp),
        )
        await self.conn.commit()
        return {
            "conversation_id": conversation_id,
            "tenant_id": tenant_id,
            "owner_user_id": owner_user_id,
            "title": title or "New chat",
            "model": model,
            "created_at": stamp,
            "updated_at": stamp,
        }

    async def get_conversation(self, conversation_id: str) -> dict[str, Any] | None:
        cur = await self.conn.execute(
            "SELECT conversation_id, tenant_id, owner_user_id, title, model, created_at, "
            "updated_at FROM chat_conversations WHERE conversation_id = ?",
            (conversation_id,),
        )
        row = await cur.fetchone()
        return _row(row) if row is not None else None

    async def list_conversations(
        self,
        limit: int = 50,
        *,
        tenant_id: str | None = None,
        owner_user_id: str | None = None,
    ) -> list[dict[str, Any]]:
        sql = (
            "SELECT conversation_id, tenant_id, owner_user_id, title, model, created_at, "
            "updated_at FROM chat_conversations WHERE 1=1"
        )
        args: list[Any] = []
        if tenant_id is not None:
            sql += " AND tenant_id = ?"
            args.append(tenant_id)
        if owner_user_id is not None:
            sql += " AND owner_user_id = ?"
            args.append(owner_user_id)
        sql += " ORDER BY updated_at DESC LIMIT ?"
        args.append(max(1, min(int(limit), 500)))
        cur = await self.conn.execute(sql, tuple(args))
        return [_row(r) for r in await cur.fetchall()]

    async def update_conversation(
        self,
        conversation_id: str,
        *,
        title: str | None = None,
        model: str | None = None,
    ) -> dict[str, Any] | None:
        sets, args = ["updated_at = ?"], [_now()]
        if title is not None:
            sets.append("title = ?")
            args.append(title)
        if model is not None:
            sets.append("model = ?")
            args.append(model)
        args.append(conversation_id)
        await self.conn.execute(
            f"UPDATE chat_conversations SET {', '.join(sets)} WHERE conversation_id = ?",
            tuple(args),
        )
        await self.conn.commit()
        return await self.get_conversation(conversation_id)

    async def update_conversation_ownership(
        self, conversation_id: str, *, tenant_id: str, owner_user_id: str = ""
    ) -> None:
        await self.conn.execute(
            "UPDATE chat_conversations SET tenant_id = ?, owner_user_id = ? "
            "WHERE conversation_id = ?",
            (tenant_id, owner_user_id, conversation_id),
        )
        await self.conn.commit()

    async def delete_conversation(self, conversation_id: str) -> bool:
        cur = await self.conn.execute(
            "DELETE FROM chat_conversations WHERE conversation_id = ?", (conversation_id,)
        )
        await self.conn.commit()
        return cur.rowcount > 0

    async def find_conversation_owner(self, conversation_id: str) -> str | None:
        cur = await self.conn.execute(
            "SELECT tenant_id FROM chat_conversations WHERE conversation_id = ?",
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
            "created_at": stamp,
        }
        await self.conn.execute(
            "INSERT INTO chat_messages(message_id, conversation_id, role, content, thinking, "
            "tool_calls_json, attachments_json, model, reasoning_effort, follow_ups_json, "
            "created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (
                message_id, conversation_id, role, content, thinking,
                json.dumps(record["tool_calls"], ensure_ascii=False),
                json.dumps(record["attachments"], ensure_ascii=False),
                model, reasoning_effort, "[]", stamp,
            ),
        )
        await self.conn.execute(
            "UPDATE chat_conversations SET updated_at = ? WHERE conversation_id = ?",
            (stamp, conversation_id),
        )
        await self.conn.commit()
        return record

    async def list_chat_messages(self, conversation_id: str) -> list[dict[str, Any]]:
        cur = await self.conn.execute(
            "SELECT message_id, conversation_id, role, content, thinking, tool_calls_json, "
            "attachments_json, model, reasoning_effort, follow_ups_json, created_at "
            "FROM chat_messages WHERE conversation_id = ? ORDER BY created_at ASC",
            (conversation_id,),
        )
        out = []
        for row in await cur.fetchall():
            item = _row(row)
            item["tool_calls"] = json.loads(item.pop("tool_calls_json") or "[]")
            item["attachments"] = json.loads(item.pop("attachments_json") or "[]")
            item["follow_ups"] = json.loads(item.pop("follow_ups_json") or "[]")
            out.append(item)
        return out

    async def delete_chat_message(self, conversation_id: str, message_id: str) -> bool:
        cur = await self.conn.execute(
            "DELETE FROM chat_messages WHERE conversation_id = ? AND message_id = ?",
            (conversation_id, message_id),
        )
        await self.conn.commit()
        return cur.rowcount > 0

    async def save_chat_follow_ups(
        self, conversation_id: str, message_id: str, questions: list[str]
    ) -> None:
        await self.conn.execute(
            "UPDATE chat_messages SET follow_ups_json = ? WHERE conversation_id = ? "
            "AND message_id = ?",
            (json.dumps(questions, ensure_ascii=False), conversation_id, message_id),
        )
        await self.conn.commit()

    # --- shares ----------------------------------------------------------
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
        cur = await self.conn.execute(
            "SELECT token, created_at FROM conversation_shares WHERE conversation_id = ?",
            (conversation_id,),
        )
        existing = await cur.fetchone()
        token = existing["token"] if existing else uuid.uuid4().hex
        record = {
            "token": token,
            "conversation_id": conversation_id,
            "tenant_id": tenant_id,
            "scope": scope,
            "tenant_ids": list(tenant_ids),
            "allow_clone": bool(allow_clone),
            "created_by": created_by,
            "created_at": existing["created_at"] if existing else _now(),
        }
        await self.conn.execute(
            "INSERT INTO conversation_shares(token, conversation_id, tenant_id, scope, "
            "tenant_ids_json, allow_clone, created_by, created_at) VALUES(?,?,?,?,?,?,?,?) "
            "ON CONFLICT(conversation_id) DO UPDATE SET tenant_id=excluded.tenant_id, "
            "scope=excluded.scope, tenant_ids_json=excluded.tenant_ids_json, "
            "allow_clone=excluded.allow_clone",
            (
                token, conversation_id, tenant_id, scope,
                json.dumps(record["tenant_ids"], ensure_ascii=False),
                1 if allow_clone else 0, created_by, record["created_at"],
            ),
        )
        await self.conn.commit()
        return record

    def _share_row(self, row: Any) -> dict[str, Any]:
        item = _row(row)
        item["tenant_ids"] = json.loads(item.pop("tenant_ids_json") or "[]")
        item["allow_clone"] = bool(item.get("allow_clone"))
        return item

    async def get_conversation_share(self, conversation_id: str) -> dict[str, Any] | None:
        cur = await self.conn.execute(
            "SELECT token, conversation_id, tenant_id, scope, tenant_ids_json, allow_clone, "
            "created_by, created_at FROM conversation_shares WHERE conversation_id = ?",
            (conversation_id,),
        )
        row = await cur.fetchone()
        return self._share_row(row) if row is not None else None

    async def get_share_by_token(self, token: str) -> dict[str, Any] | None:
        cur = await self.conn.execute(
            "SELECT token, conversation_id, tenant_id, scope, tenant_ids_json, allow_clone, "
            "created_by, created_at FROM conversation_shares WHERE token = ?",
            (token,),
        )
        row = await cur.fetchone()
        return self._share_row(row) if row is not None else None

    async def delete_conversation_share(self, conversation_id: str) -> bool:
        cur = await self.conn.execute(
            "DELETE FROM conversation_shares WHERE conversation_id = ?", (conversation_id,)
        )
        await self.conn.commit()
        return cur.rowcount > 0

    # --- tenant-scoped module documents ---------------------------------
    @staticmethod
    def _module_doc_row(row: Any) -> dict[str, Any]:
        item = _row(row)
        item["data"] = json.loads(item.pop("data_json") or "{}")
        return item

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
        await self.conn.execute(
            "INSERT INTO module_documents(tenant_id, collection, doc_id, owner_user_id, "
            "data_json, created_at, updated_at) VALUES(?,?,?,?,?,?,?) "
            "ON CONFLICT(tenant_id, collection, doc_id) DO UPDATE SET "
            "data_json = excluded.data_json, "
            "owner_user_id = CASE WHEN excluded.owner_user_id != '' THEN excluded.owner_user_id "
            "ELSE module_documents.owner_user_id END, "
            "updated_at = excluded.updated_at",
            (tenant_id, collection, doc_id, owner_user_id, payload, now, now),
        )
        await self.conn.commit()
        saved = await self.get_module_document(
            collection=collection, doc_id=doc_id, tenant_id=tenant_id
        )
        assert saved is not None
        return saved

    async def get_module_document(
        self, *, collection: str, doc_id: str, tenant_id: str
    ) -> dict[str, Any] | None:
        cur = await self.conn.execute(
            "SELECT tenant_id, collection, doc_id, owner_user_id, data_json, created_at, "
            "updated_at FROM module_documents "
            "WHERE tenant_id = ? AND collection = ? AND doc_id = ?",
            (tenant_id, collection, doc_id),
        )
        row = await cur.fetchone()
        return self._module_doc_row(row) if row is not None else None

    async def list_module_documents(
        self,
        *,
        collection: str,
        tenant_id: str,
        limit: int = 50,
        offset: int = 0,
        owner_user_id: str | None = None,
    ) -> list[dict[str, Any]]:
        clauses = ["tenant_id = ?", "collection = ?"]
        params: list[Any] = [tenant_id, collection]
        if owner_user_id is not None:
            clauses.append("owner_user_id = ?")
            params.append(owner_user_id)
        params.extend([max(1, int(limit)), max(0, int(offset))])
        cur = await self.conn.execute(
            f"SELECT tenant_id, collection, doc_id, owner_user_id, data_json, created_at, "
            f"updated_at FROM module_documents WHERE {' AND '.join(clauses)} "
            f"ORDER BY updated_at DESC, doc_id ASC LIMIT ? OFFSET ?",
            tuple(params),
        )
        return [self._module_doc_row(row) for row in await cur.fetchall()]

    async def count_module_documents(
        self,
        *,
        collection: str,
        tenant_id: str,
        owner_user_id: str | None = None,
    ) -> int:
        clauses = ["tenant_id = ?", "collection = ?"]
        params: list[Any] = [tenant_id, collection]
        if owner_user_id is not None:
            clauses.append("owner_user_id = ?")
            params.append(owner_user_id)
        cur = await self.conn.execute(
            f"SELECT COUNT(*) AS cnt FROM module_documents WHERE {' AND '.join(clauses)}",
            tuple(params),
        )
        row = await cur.fetchone()
        return int(row["cnt"]) if row is not None else 0

    async def delete_module_document(
        self, *, collection: str, doc_id: str, tenant_id: str
    ) -> bool:
        cur = await self.conn.execute(
            "DELETE FROM module_documents WHERE tenant_id = ? AND collection = ? AND doc_id = ?",
            (tenant_id, collection, doc_id),
        )
        await self.conn.commit()
        return cur.rowcount > 0

    async def apply_migrations(self, migrations: Iterable[SchemaMigration]) -> list[str]:
        applied: list[str] = []
        for mig in migrations:
            cur = await self.conn.execute(
                "SELECT 1 FROM schema_migrations WHERE id = ?", (mig.id,)
            )
            if await cur.fetchone() is not None:
                continue
            if mig.sqlite_sql.strip():
                await self.conn.executescript(mig.sqlite_sql)
            await self.conn.execute(
                "INSERT INTO schema_migrations(id, applied_at) VALUES(?, ?)",
                (mig.id, _now()),
            )
            await self.conn.commit()
            applied.append(mig.id)
        return applied
