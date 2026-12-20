"""Workspace-scoped outbound webhook management endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from deltaseed.engine.demo_mode import reject_in_demo_mode
from deltaseed.features.webhooks.dispatcher import (
    DELIVERIES_COLLECTION,
    ENDPOINTS_COLLECTION,
    deliver_to_endpoint,
    generate_webhook_secret,
    validate_webhook_url,
)
from deltaseed.interfaces.deps import RequestAccess
from deltaseed.service import DeltaSeedService


class CreateWebhookRequest(BaseModel):
    url: str = Field(min_length=8, max_length=500)
    events: list[str] = Field(min_length=1, max_length=32)
    description: str = Field(default="", max_length=200)


def _public_endpoint_view(doc: dict[str, Any]) -> dict[str, Any]:
    data = doc["data"]
    return {
        "endpoint_id": doc["doc_id"],
        "tenant_id": doc["tenant_id"],
        "url": data.get("url", ""),
        "events": list(data.get("events") or []),
        "description": data.get("description", ""),
        "enabled": bool(data.get("enabled", True)),
        "created_at": doc["created_at"],
        "updated_at": doc["updated_at"],
    }


def create_router(svc: DeltaSeedService, access: RequestAccess) -> APIRouter:
    router = APIRouter(prefix="/api/v1/webhooks", tags=["webhooks"])
    endpoints_col = svc.collection(ENDPOINTS_COLLECTION)
    deliveries_col = svc.collection(DELIVERIES_COLLECTION)

    async def _require_admin(request: Request, workspace_id: str | None) -> tuple[str, dict[str, Any]]:
        tenant_id, user = await access.require_workspace_permission(
            request, workspace_id, "webhooks:manage"
        )
        return tenant_id, user

    @router.get("")
    async def list_webhooks(
        request: Request, workspace_id: str | None = None
    ) -> dict[str, Any]:
        tenant_id, _ = await _require_admin(request, workspace_id)
        docs = await endpoints_col.list(tenant_id=tenant_id, limit=100)
        return {"items": [_public_endpoint_view(doc) for doc in docs], "total": len(docs)}

    @router.post("", status_code=201)
    async def create_webhook(
        body: CreateWebhookRequest,
        request: Request,
        workspace_id: str | None = None,
    ) -> dict[str, Any]:
        reject_in_demo_mode(svc, "Webhook creation")
        tenant_id, user = await _require_admin(request, workspace_id)
        try:
            clean_url = validate_webhook_url(
                body.url, allow_local=svc.cfg.webhooks.allow_local_targets
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        events = sorted({e.strip() for e in body.events if e and e.strip()})
        if not events:
            raise HTTPException(status_code=400, detail="At least one event name is required.")
        secret = generate_webhook_secret()
        doc = await endpoints_col.create(
            {
                "url": clean_url,
                "events": events,
                "description": body.description.strip(),
                "enabled": True,
                "secret_enc": svc.secret_box.encrypt(secret),
            },
            tenant_id=tenant_id,
            owner_user_id=user["user_id"],
        )
        await svc.audit.record(
            tenant_id,
            actor_id=user["user_id"],
            action="webhook.created",
            resource_kind="webhook_endpoint",
            resource_id=doc["doc_id"],
            metadata={"url": clean_url, "events": events},
        )
        # Signing secret is shown once on creation and stored encrypted.
        return {"endpoint": _public_endpoint_view(doc), "signing_secret": secret}

    @router.delete("/{endpoint_id}")
    async def delete_webhook(
        endpoint_id: str,
        request: Request,
        workspace_id: str | None = None,
    ) -> dict[str, Any]:
        reject_in_demo_mode(svc, "Webhook deletion")
        tenant_id, user = await _require_admin(request, workspace_id)
        deleted = await endpoints_col.delete(endpoint_id, tenant_id=tenant_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="Webhook endpoint not found.")
        await svc.audit.record(
            tenant_id,
            actor_id=user["user_id"],
            action="webhook.deleted",
            resource_kind="webhook_endpoint",
            resource_id=endpoint_id,
        )
        return {"deleted": True}

    @router.post("/{endpoint_id}/test")
    async def test_webhook(
        endpoint_id: str,
        request: Request,
        workspace_id: str | None = None,
    ) -> dict[str, Any]:
        reject_in_demo_mode(svc, "Webhook test delivery")
        tenant_id, _ = await _require_admin(request, workspace_id)
        doc = await endpoints_col.get(endpoint_id, tenant_id=tenant_id)
        if doc is None:
            raise HTTPException(status_code=404, detail="Webhook endpoint not found.")
        return await deliver_to_endpoint(
            svc,
            tenant_id,
            doc,
            event="webhook.ping",
            payload={"ping": True},
        )

    @router.get("/deliveries")
    async def list_deliveries(
        request: Request,
        workspace_id: str | None = None,
        limit: int = Query(default=50, ge=1, le=200),
        offset: int = Query(default=0, ge=0),
    ) -> dict[str, Any]:
        tenant_id, _ = await _require_admin(request, workspace_id)
        docs = await deliveries_col.list(tenant_id=tenant_id, limit=limit, offset=offset)
        total = await deliveries_col.count(tenant_id=tenant_id)
        return {
            "items": [doc["data"] for doc in docs],
            "total": total,
            "limit": limit,
            "offset": offset,
        }

    return router
