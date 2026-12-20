"""Request-level authentication and tenant resolution.

`RequestAccess` is the single place that turns a cookie/bearer token into an
authenticated actor + active workspace. Routers depend on it rather than on the
RBAC manager directly, so the policy lives in one file.
"""

from __future__ import annotations

import logging
import secrets
import time
from collections import deque
from typing import Any, ClassVar

from fastapi import HTTPException, Request

from deltaseed.access_moderation import blocked_http
from deltaseed.auth import SESSION_COOKIE_NAME, has_permission
from deltaseed.engine.api_keys import SCOPE_PERMISSIONS, account_allows_scope, looks_like_api_key
from deltaseed.engine.entitlements import QuotaExceededError, QuotaPeriod
from deltaseed.engine.usage import bind_usage_actor
from deltaseed.interfaces.request_tenant import bind_request_tenant
from deltaseed.service import DeltaSeedService

logger = logging.getLogger(__name__)


class RequestAccess:
    def __init__(self, service: DeltaSeedService) -> None:
        self.service = service
        self.cfg = service.cfg
        self._public_hits: dict[str, deque[float]] = {}

    # --- session helpers -------------------------------------------------
    def extract_session_token(self, request: Request) -> str | None:
        auth_h = request.headers.get("Authorization", "")
        if auth_h.lower().startswith("bearer "):
            return auth_h[7:].strip()
        cookie = request.cookies.get(SESSION_COOKIE_NAME)
        if cookie:
            return cookie.strip()
        return None

    @staticmethod
    def _raise_user_block(status: dict[str, Any]) -> None:
        block = status.get("access_block") or {}
        if block.get("scope") == "user":
            raise blocked_http(block)

    @staticmethod
    def _raise_saved_block(status: dict[str, Any]) -> None:
        block = status.get("access_block")
        if block:
            raise blocked_http(block)

    async def _raise_workspace_block(self, tenant_id: str, *, implicit_appeal: bool) -> None:
        hold = await self.service.rbac.block_for_workspace_id(
            tenant_id, implicit_appeal=implicit_appeal
        )
        if hold:
            raise blocked_http(hold)

    # --- authorization entry points --------------------------------------
    async def require_workspace_permission(
        self, request: Request, workspace_id: str | None, permission: str
    ) -> tuple[str, dict[str, Any]]:
        status = await self.service.rbac.get_status(self.extract_session_token(request))
        user = status.get("current_user")
        if user is None:
            raise HTTPException(status_code=401, detail="A signed-in user session is required.")
        self._raise_user_block(status)
        tenant_id = workspace_id or (status.get("active_tenant") or {}).get("tenant_id")
        if not tenant_id or not any(item["tenant_id"] == tenant_id for item in status["tenants"]):
            raise HTTPException(status_code=403, detail="Workspace access denied.")
        role = user["role"]
        if role not in {"admin", "pending"}:
            role = user["tenant_roles"].get(tenant_id, role)
        if not has_permission(
            role, permission, extra_permissions=self.service.extra_permissions
        ):
            raise HTTPException(
                status_code=403, detail=f"Insufficient permissions: requires '{permission}'."
            )
        await self._raise_workspace_block(
            tenant_id, implicit_appeal=not bool(status.get("session_is_demo"))
        )
        bind_request_tenant(tenant_id)
        return tenant_id, {**user, "effective_role": role}

    PLAN_ORDER: ClassVar[dict[str, int]] = {"personal": 0, "team": 1, "enterprise": 2}

    async def require_plan(
        self, request: Request, workspace_id: str | None, *, min_plan: str
    ) -> tuple[str, dict[str, Any], str]:
        """Require the workspace to be on ``min_plan`` or higher (raises HTTP 402 otherwise)."""
        if min_plan not in self.PLAN_ORDER:
            raise ValueError(f"Unknown plan '{min_plan}'.")
        status = await self.service.rbac.get_status(self.extract_session_token(request))
        user = status.get("current_user")
        if user is None:
            raise HTTPException(status_code=401, detail="A signed-in user session is required.")
        self._raise_user_block(status)
        tenant_id = workspace_id or (status.get("active_tenant") or {}).get("tenant_id")
        tenant = next(
            (item for item in status["tenants"] if item["tenant_id"] == tenant_id), None
        )
        if not tenant_id or tenant is None:
            raise HTTPException(status_code=403, detail="Workspace access denied.")
        role = user["role"]
        if role not in {"admin", "pending"}:
            role = user["tenant_roles"].get(tenant_id, role)
        if not has_permission(
            role, "workspace:read", extra_permissions=self.service.extra_permissions
        ):
            raise HTTPException(
                status_code=403, detail="Insufficient permissions: requires 'workspace:read'."
            )
        await self._raise_workspace_block(
            tenant_id, implicit_appeal=not bool(status.get("session_is_demo"))
        )
        current_plan = str(tenant.get("plan") or "personal")
        if self.PLAN_ORDER.get(current_plan, 0) < self.PLAN_ORDER[min_plan]:
            raise HTTPException(
                status_code=402,
                detail=f"Workspace plan '{min_plan}' or higher is required.",
            )
        bind_request_tenant(tenant_id)
        return tenant_id, {**user, "effective_role": role}, current_plan

    async def enforce_quota(
        self,
        request: Request,
        workspace_id: str | None,
        *,
        metric: str,
        limits: dict[str, int | None],
        quantity: int = 1,
        period: QuotaPeriod = "month",
    ) -> tuple[str, dict[str, Any], dict[str, Any]]:
        """Check workspace membership, resolve plan, and consume metered quota (HTTP 402 if exceeded)."""
        tenant_id, user, plan = await self.require_plan(
            request, workspace_id, min_plan="personal"
        )
        try:
            receipt = await self.service.entitlements.consume(
                tenant_id,
                plan=plan,
                metric=metric,
                limits=limits,
                quantity=quantity,
                period=period,
            )
        except QuotaExceededError as exc:
            raise HTTPException(status_code=402, detail=exc.to_detail()) from exc
        return tenant_id, user, receipt

    def enforce_public_rate_limit(
        self,
        request: Request,
        *,
        bucket: str,
        limit: int = 60,
        window_seconds: int = 60,
    ) -> None:
        """Sliding-window per-IP rate limiter for unauthenticated public tenant routes (HTTP 429)."""
        client_ip = request.client.host if request.client and request.client.host else "unknown"
        key = f"{bucket}:{client_ip}"
        now = time.monotonic()
        cutoff = now - max(1, window_seconds)
        window = self._public_hits.setdefault(key, deque())
        while window and window[0] <= cutoff:
            window.popleft()
        if len(window) >= max(1, limit):
            raise HTTPException(
                status_code=429,
                detail="Too many requests. Please slow down and try again later.",
            )
        window.append(now)

    async def require_settings_access(self, request: Request) -> bool:
        """Return whether settings access was granted by platform credentials."""
        return await self._require_platform_access(request, allow_local_setup=True)

    async def require_platform_admin(self, request: Request) -> None:
        await self._require_platform_access(request, allow_local_setup=False)

    async def require_platform_admin_session(self, request: Request) -> dict[str, Any]:
        status = await self.service.rbac.get_status(self.extract_session_token(request))
        if not (user := status.get("current_user")):
            raise HTTPException(status_code=401, detail="A platform administrator session is required.")
        self._raise_user_block(status)
        if user["role"] != "admin" or status.get("session_is_demo"):
            raise HTTPException(status_code=403, detail="Platform admin role required.")
        return status

    def valid_admin_token(self, request: Request) -> bool:
        admin_token = self.service.cfg.server.resolved_admin_token()
        supplied = request.headers.get("X-DeltaSeed-Admin-Token", "").strip()
        auth_header = request.headers.get("Authorization", "")
        bearer = auth_header[7:].strip() if auth_header.lower().startswith("bearer ") else ""
        candidate = supplied or bearer
        return bool(
            admin_token
            and candidate
            and secrets.compare_digest(candidate.encode(), admin_token.encode())
        )

    async def _require_platform_access(self, request: Request, *, allow_local_setup: bool) -> bool:
        if self.valid_admin_token(request):
            return True

        status = await self.service.rbac.get_status(self.extract_session_token(request))
        if status["initialized"] and (user := status.get("current_user")):
            self._raise_user_block(status)
            if not has_permission(user["role"], "settings:write"):
                raise HTTPException(status_code=403, detail="Platform admin role required.")
            return True

        # A forwarded client address does not establish administrative trust.
        if (
            status["initialized"]
            or self.service.cfg.server.resolved_admin_token()
            or not allow_local_setup
        ):
            raise HTTPException(
                status_code=401,
                detail="Platform admin authentication or a valid admin token required.",
            )
        if not self.service.cfg.server.is_loopback_bound():
            raise HTTPException(
                status_code=403,
                detail="Register the first platform administrator or configure DELTASEED_ADMIN_TOKEN.",
            )
        return False

    async def require_admin_user(self, request: Request) -> dict[str, Any] | None:
        status = await self.service.rbac.get_status(self.extract_session_token(request))
        if not status["initialized"]:
            # Administration must never be reachable anonymously on a network-bound
            # instance. Loopback keeps the zero-config first-run experience.
            if not self.service.cfg.server.is_loopback_bound():
                raise HTTPException(
                    status_code=401,
                    detail=(
                        "Authentication required. Register the first platform administrator account "
                        "before using administration endpoints."
                    ),
                )
            return None
        user = status["current_user"]
        if not user:
            raise HTTPException(status_code=401, detail="Authentication required.")
        self._raise_user_block(status)
        if not has_permission(user["role"], "users:manage"):
            raise HTTPException(status_code=403, detail="Platform admin role required.")
        return user

    async def authorize_workspace_creation(
        self, request: Request, plan: str
    ) -> tuple[dict[str, Any] | None, str]:
        """Decide who may create a workspace and which plan is stored."""
        status = await self.service.rbac.get_status(self.extract_session_token(request))
        if not status["initialized"]:
            if not self.service.cfg.server.is_loopback_bound():
                raise HTTPException(
                    status_code=401,
                    detail=(
                        "Authentication required. Register the first platform administrator account "
                        "before creating a workspace."
                    ),
                )
            return None, plan if plan in {"personal", "team", "enterprise"} else "team"
        user = status.get("current_user")
        if not user:
            raise HTTPException(status_code=401, detail="Authentication required.")
        self._raise_user_block(status)
        if status.get("session_is_demo") or user.get("role") == "pending" or user.get("sso_workspace_id"):
            raise HTTPException(status_code=403, detail="This account cannot create a workspace.")
        chosen = plan if plan in {"personal", "team", "enterprise"} else "team"
        if user.get("role") == "admin":
            return user, chosen
        if self.service.cfg.demo.enabled or not status.get("allow_workspace_creation", True):
            raise HTTPException(
                status_code=403,
                detail="Workspace creation is disabled by the platform administrator.",
            )
        return user, "team"

    async def resolve_tenant_context(
        self, request: Request, *, required_permission: str | None = None
    ) -> tuple[bool, str, dict[str, Any] | None, dict[str, Any] | None]:
        """Resolve (rbac_enabled, active_tenant_id, active_tenant, user)."""
        status = await self.service.rbac.get_status(self.extract_session_token(request))
        if not status["initialized"]:
            if not self.service.cfg.server.is_loopback_bound():
                raise HTTPException(
                    status_code=401,
                    detail="Authentication required. Register the first administrator account to access workspace data.",
                )
            bind_request_tenant("default")
            return False, "default", status.get("active_tenant"), None
        user = status.get("current_user")
        if not user:
            raise HTTPException(status_code=401, detail="Authentication required.")
        self._raise_saved_block(status)
        eff_role = user.get("effective_role") or user["role"]
        if eff_role == "pending":
            raise HTTPException(
                status_code=403, detail="Account is pending platform administrator approval."
            )
        if required_permission and not has_permission(
            eff_role, required_permission, extra_permissions=self.service.extra_permissions
        ):
            raise HTTPException(
                status_code=403,
                detail=f"Insufficient permissions: requires '{required_permission}'.",
            )
        active_tenant = status.get("active_tenant") or {"tenant_id": "default", "slug": "default"}
        bind_request_tenant(str(active_tenant["tenant_id"]))
        bind_usage_actor(str(active_tenant["tenant_id"]), user["user_id"])
        return True, str(active_tenant["tenant_id"]), active_tenant, user

    SCOPE_PERMISSIONS: ClassVar[dict[str, str]] = SCOPE_PERMISSIONS

    async def authorize_programmatic(
        self, request: Request, *, scope: str | None
    ) -> dict[str, Any]:
        """Accept a scoped API key or a signed-in member session for the same call.

        API keys are strictly narrower than sessions: the key must carry the scope.
        """
        token = self.extract_session_token(request)
        if token and looks_like_api_key(token):
            key = await self.service.authenticate_api_key(token)
            if key is None:
                raise HTTPException(status_code=401, detail="Invalid or revoked API key.")
            hold = await self.service.rbac.block_for_api_key(key)
            if hold:
                raise blocked_http(hold)
            if scope is not None and not self.service.api_key_can(key, scope):
                raise HTTPException(
                    status_code=403, detail=f"This API key lacks the '{scope}' scope."
                )
            key_actor = None
            if key.get("created_by"):
                key_actor = await self.service.rbac.api_key_actor(key)
                if key_actor is None or (
                    scope
                    and not account_allows_scope(
                        key_actor,
                        scope,
                        extra_permissions=self.service.extra_permissions,
                        extra_scopes=self.service.extra_api_scopes,
                    )
                ):
                    raise HTTPException(
                        status_code=403,
                        detail="The API key owner no longer has the required access.",
                    )
            bind_request_tenant(key["tenant_id"])
            bind_usage_actor(key["tenant_id"], f"api_key:{key['key_id']}")
            return {
                "tenant_id": key["tenant_id"],
                "actor": f"api_key:{key['prefix']}",
                "user": None,
                "key_actor": key_actor,
                "scopes": list(key.get("scopes") or []),
                "api_key_id": key["key_id"],
            }

        permission = self.SCOPE_PERMISSIONS.get(scope or "")
        if permission is None:
            permission = scope if scope and scope in self.service.extra_api_scopes else "settings:read"
        _, tenant_id, _, user = await self.resolve_tenant_context(
            request, required_permission=permission
        )
        if user is None:
            raise HTTPException(status_code=401, detail="Authentication required.")
        if not has_permission(
            user.get("effective_role") or user["role"],
            permission,
            extra_permissions=self.service.extra_permissions,
        ):
            raise HTTPException(
                status_code=403, detail=f"Insufficient permissions: requires '{permission}'."
            )
        return {
            "tenant_id": tenant_id,
            "actor": f"user:{user.get('user_id', 'anonymous')}",
            "user": user,
            "key_actor": None,
            "scopes": [],
            "api_key_id": "",
        }

    async def require_api_key_owner(
        self, request: Request, tenant_id: str
    ) -> dict[str, Any]:
        """API key management requires a workspace administrator session (not a key)."""
        _, tid, _, user = await self.resolve_tenant_context(
            request, required_permission="api_keys:manage"
        )
        if tid != tenant_id:
            raise HTTPException(status_code=403, detail="API keys belong to another workspace.")
        return user or {}
