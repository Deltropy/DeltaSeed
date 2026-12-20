"""Storage abstraction for DeltaSeed.

The template deliberately keeps a small surface: a versioned key/value settings
store (which also backs the RBAC identity document), API keys, usage events,
blob ACLs, and chat transcripts for the optional AI module.

Every backend must implement this interface. Tenant scoping is applied by the
implementation through ``deltaseed.storage.tenant_context``.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterable
from datetime import datetime
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from deltaseed.storage.migrations import SchemaMigration


class StorageBackend(ABC):
    """Persistence contract shared by the SQLite and PostgreSQL backends."""

    # --- lifecycle -------------------------------------------------------
    @abstractmethod
    async def init(self) -> None: ...

    @abstractmethod
    async def close(self) -> None: ...

    # --- versioned settings / RBAC document ------------------------------
    @abstractmethod
    async def get_setting(self, key: str) -> tuple[dict[str, Any], datetime] | None: ...

    @abstractmethod
    async def put_setting(self, key: str, value: dict[str, Any]) -> datetime: ...

    @abstractmethod
    async def compare_and_put_setting(
        self, key: str, value: dict[str, Any], expected: datetime | None
    ) -> bool:
        """Optimistic write: returns False when ``expected`` no longer matches."""

    # --- API keys --------------------------------------------------------
    @abstractmethod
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
    ) -> dict[str, Any]: ...

    @abstractmethod
    async def list_api_keys(self, tenant_id: str) -> list[dict[str, Any]]: ...

    @abstractmethod
    async def get_api_key_by_hash(self, key_hash: str) -> dict[str, Any] | None: ...

    @abstractmethod
    async def touch_api_key(self, key_id: str) -> None: ...

    @abstractmethod
    async def revoke_api_key(self, key_id: str, tenant_id: str) -> bool: ...

    # --- usage events ----------------------------------------------------
    @abstractmethod
    async def record_usage(self, events: list[dict[str, Any]]) -> None: ...

    @abstractmethod
    async def usage_rows(
        self, tenant_id: str, *, since: str, user_id: str = ""
    ) -> list[dict[str, Any]]: ...

    # --- blob ACLs -------------------------------------------------------
    @abstractmethod
    async def add_blob_acl(
        self,
        *,
        blob_uri: str,
        resource_kind: str,
        resource_id: str,
        tenant_id: str,
        owner_user_id: str = "",
    ) -> None: ...

    @abstractmethod
    async def list_blob_acls(self, blob_uri: str) -> list[dict[str, Any]]: ...

    @abstractmethod
    async def delete_blob_acls_for_resource(self, resource_kind: str, resource_id: str) -> None: ...

    # --- conversations (optional AI module) ------------------------------
    @abstractmethod
    async def create_conversation(
        self,
        *,
        conversation_id: str,
        title: str,
        model: str = "",
        tenant_id: str = "default",
        owner_user_id: str = "",
    ) -> dict[str, Any]: ...

    @abstractmethod
    async def get_conversation(self, conversation_id: str) -> dict[str, Any] | None: ...

    @abstractmethod
    async def list_conversations(
        self,
        limit: int = 50,
        *,
        tenant_id: str | None = None,
        owner_user_id: str | None = None,
    ) -> list[dict[str, Any]]: ...

    @abstractmethod
    async def update_conversation(
        self,
        conversation_id: str,
        *,
        title: str | None = None,
        model: str | None = None,
    ) -> dict[str, Any] | None: ...

    @abstractmethod
    async def update_conversation_ownership(
        self, conversation_id: str, *, tenant_id: str, owner_user_id: str = ""
    ) -> None: ...

    @abstractmethod
    async def delete_conversation(self, conversation_id: str) -> bool: ...

    @abstractmethod
    async def find_conversation_owner(self, conversation_id: str) -> str | None: ...

    @abstractmethod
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
    ) -> dict[str, Any]: ...

    @abstractmethod
    async def list_chat_messages(self, conversation_id: str) -> list[dict[str, Any]]: ...

    @abstractmethod
    async def delete_chat_message(self, conversation_id: str, message_id: str) -> bool: ...

    @abstractmethod
    async def save_chat_follow_ups(
        self, conversation_id: str, message_id: str, questions: list[str]
    ) -> None: ...

    # --- shared conversations -------------------------------------------
    @abstractmethod
    async def upsert_conversation_share(
        self,
        *,
        conversation_id: str,
        tenant_id: str,
        scope: str,
        tenant_ids: list[str],
        allow_clone: bool,
        created_by: str = "",
    ) -> dict[str, Any]: ...

    @abstractmethod
    async def get_conversation_share(self, conversation_id: str) -> dict[str, Any] | None: ...

    @abstractmethod
    async def get_share_by_token(self, token: str) -> dict[str, Any] | None: ...

    @abstractmethod
    async def delete_conversation_share(self, conversation_id: str) -> bool: ...

    # --- tenant-scoped module documents (generic extension store) --------
    @abstractmethod
    async def put_module_document(
        self,
        *,
        collection: str,
        doc_id: str,
        tenant_id: str,
        data: dict[str, Any],
        owner_user_id: str = "",
    ) -> dict[str, Any]: ...

    @abstractmethod
    async def get_module_document(
        self, *, collection: str, doc_id: str, tenant_id: str
    ) -> dict[str, Any] | None: ...

    @abstractmethod
    async def list_module_documents(
        self,
        *,
        collection: str,
        tenant_id: str,
        limit: int = 50,
        offset: int = 0,
        owner_user_id: str | None = None,
    ) -> list[dict[str, Any]]: ...

    @abstractmethod
    async def count_module_documents(
        self,
        *,
        collection: str,
        tenant_id: str,
        owner_user_id: str | None = None,
    ) -> int: ...

    @abstractmethod
    async def delete_module_document(
        self, *, collection: str, doc_id: str, tenant_id: str
    ) -> bool: ...

    # --- module SQL migrations ------------------------------------------
    @abstractmethod
    async def apply_migrations(self, migrations: Iterable[SchemaMigration]) -> list[str]:
        """Apply any unapplied module SQL migrations and return newly applied IDs."""
