"""Workspace audit log read endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request

from deltaseed.interfaces.deps import RequestAccess
from deltaseed.service import DeltaSeedService


def create_router(svc: DeltaSeedService, access: RequestAccess) -> APIRouter:
    router = APIRouter(tags=["audit"])

    @router.get("/api/v1/audit")
    @router.get("/api/v1/tenants/{workspace_id}/audit")
    async def list_audit_events(
        request: Request,
        workspace_id: str | None = None,
        limit: int = Query(default=50, ge=1, le=200),
        offset: int = Query(default=0, ge=0),
        action: str | None = None,
        resource_kind: str | None = None,
    ) -> dict[str, Any]:
        tenant_id, user = await access.require_workspace_permission(
            request, workspace_id, "workspace:read"
        )
        if user.get("role") != "admin" and user.get("effective_role") != "admin":
            raise HTTPException(
                status_code=403, detail="Only workspace administrators can read audit logs."
            )
        return await svc.audit.list(
            tenant_id,
            limit=limit,
            offset=offset,
            action=action,
            resource_kind=resource_kind,
        )

    return router
