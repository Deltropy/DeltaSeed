"""Scoped API keys for calling DeltaSeed tools over HTTP.

Keys are shown once, stored as SHA-256 digests, and bound to one workspace. A key is
the machine equivalent of a member session: it can only read what its workspace owns,
and every scope has to be granted explicitly.
"""

from __future__ import annotations

import hashlib
import secrets
from typing import Any

from deltaseed.auth import has_permission

KEY_PREFIX = "ds_"
_ACCEPTED_KEY_PREFIXES = (KEY_PREFIX, "ss_")
AGENT_EXAMPLE_SCOPE = "agent:example"

# scope -> human description. Keep this list small and stable: it is the public contract
# for the API key page and for third-party clients.
API_SCOPES: dict[str, str] = {
    "workspace:read": "Read workspace metadata and list members.",
    "workspace:write": "Create and modify workspace resources.",
    "usage:read": "Read token usage aggregates for the workspace.",
    "chat:use": "Call the chat completion endpoints.",
    AGENT_EXAMPLE_SCOPE: "Run the optional Agent example tool.",
}

SCOPE_PERMISSIONS = {
    "workspace:read": "workspace:read",
    "workspace:write": "workspace:write",
    "usage:read": "usage:read",
    "chat:use": "chat:use",
    AGENT_EXAMPLE_SCOPE: "workspace:write",
}

ALL_SCOPES = frozenset(API_SCOPES)
WILDCARD_SCOPE = "*"
LEGACY_WILDCARD_SCOPES = frozenset({"workspace:read", "usage:read", "chat:use"})


def generate_key() -> tuple[str, str, str]:
    """Return (plaintext, sha256 digest, display prefix)."""
    plaintext = f"{KEY_PREFIX}{secrets.token_hex(24)}"
    return plaintext, hash_key(plaintext), display_prefix(plaintext)


def hash_key(plaintext: str) -> str:
    return hashlib.sha256(plaintext.strip().encode("utf-8")).hexdigest()


def display_prefix(plaintext: str) -> str:
    # Enough to recognise a key in a list, never enough to reconstruct it.
    return plaintext[:11]


def looks_like_api_key(token: str) -> bool:
    return any(
        token.startswith(prefix) and len(token) >= len(prefix) + 16
        for prefix in _ACCEPTED_KEY_PREFIXES
    )


def normalise_scopes(
    scopes: list[str], *, extra_scopes: dict[str, str] | None = None
) -> list[str]:
    cleaned = {s.strip() for s in scopes if s and s.strip()}
    if WILDCARD_SCOPE in cleaned:
        return [WILDCARD_SCOPE]
    allowed = ALL_SCOPES | (frozenset(extra_scopes) if extra_scopes else frozenset())
    unknown = cleaned - allowed
    if unknown:
        raise ValueError(f"Unknown scope(s): {', '.join(sorted(unknown))}")
    if not cleaned:
        raise ValueError("At least one scope is required.")
    return sorted(cleaned)


def key_can(key: dict[str, Any], scope: str) -> bool:
    scopes = set(key.get("scopes") or [])
    return scope in scopes or (WILDCARD_SCOPE in scopes and scope in LEGACY_WILDCARD_SCOPES)


def account_allows_scope(
    user: dict[str, Any],
    scope: str,
    *,
    extra_permissions: dict[str, set[str]] | None = None,
    extra_scopes: dict[str, str] | None = None,
) -> bool:
    permission = SCOPE_PERMISSIONS.get(scope)
    if permission is None and extra_scopes and scope in extra_scopes:
        permission = scope
    if permission is None:
        return False
    role = user["role"]
    return has_permission(role, permission, extra_permissions=extra_permissions) and has_permission(
        user.get("effective_role") or role, permission, extra_permissions=extra_permissions
    )


def public_key_view(key: dict[str, Any]) -> dict[str, Any]:
    return {
        "key_id": key["key_id"],
        "name": key["name"],
        "prefix": key["prefix"],
        "scopes": list(key.get("scopes") or []),
        "created_by": key.get("created_by") or "",
        "created_at": key.get("created_at"),
        "last_used_at": key.get("last_used_at"),
        "revoked": bool(key.get("revoked_at")),
    }
