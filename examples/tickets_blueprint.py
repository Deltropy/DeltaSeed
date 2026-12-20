"""Reference SaaS Blueprint: Multi-Tenant Support Tickets Module.

Copy this file as a golden pattern when building a vertical SaaS feature on DeltaSeed.
It demonstrates every extension primitive working together:
  - Tenant-scoped document collection (`svc.collection("tickets")`)
  - Relational SQL migration with Postgres RLS (`SchemaMigration`)
  - Declarative RBAC permissions, API key scopes, and blob attachment kinds (`Feature`)
  - Plan-based metered quotas (`access.enforce_quota`)
  - Immutable workspace audit logging (`svc.audit.record`)
  - Async background export job (`svc.jobs.submit`)
  - Outbound webhook notification (`dispatch_event`)
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from deltaseed.engine.demo_mode import reject_in_demo_mode
from deltaseed.engine.jobs import JobContext
from deltaseed.features import Feature
from deltaseed.features.webhooks import dispatch_event
from deltaseed.interfaces.deps import RequestAccess
from deltaseed.service import DeltaSeedService
from deltaseed.storage.migrations import SchemaMigration

TICKETS_MIGRATION = SchemaMigration(
    id="blueprint_tickets_001_tags",
    sqlite_sql="""
    CREATE TABLE IF NOT EXISTS blueprint_ticket_tags (
        tenant_id TEXT NOT NULL,
        ticket_id TEXT NOT NULL,
        tag       TEXT NOT NULL,
        PRIMARY KEY (tenant_id, ticket_id, tag)
    );
    """,
    postgres_sql="""
    CREATE TABLE IF NOT EXISTS blueprint_ticket_tags (
        tenant_id TEXT NOT NULL,
        ticket_id TEXT NOT NULL,
        tag       TEXT NOT NULL,
        PRIMARY KEY (tenant_id, ticket_id, tag)
    );
    """,
    rls_tables=("blueprint_ticket_tags",),
)

MONTHLY_TICKET_LIMITS: dict[str, int | None] = {
    "personal": 50,
    "team": 5_000,
    "enterprise": None,
}


class CreateTicketRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    priority: str = Field(default="normal", pattern="^(low|normal|high|urgent)$")
    attachment_uri: str = Field(default="", max_length=256)


def create_router(svc: DeltaSeedService, access: RequestAccess) -> APIRouter:
    router = APIRouter(prefix="/api/v1/tickets", tags=["tickets"])
    col = svc.collection("tickets")

    @router.get("")
    async def list_tickets(
        request: Request,
        workspace_id: str | None = None,
        limit: int = Query(default=50, ge=1, le=200),
        offset: int = Query(default=0, ge=0),
    ) -> dict[str, Any]:
        tenant_id, _ = await access.require_workspace_permission(
            request, workspace_id, "tickets:read"
        )
        items = await col.list(tenant_id=tenant_id, limit=limit, offset=offset)
        total = await col.count(tenant_id=tenant_id)
        return {"items": items, "total": total, "limit": limit, "offset": offset}

    @router.post("", status_code=201)
    async def create_ticket(
        body: CreateTicketRequest,
        request: Request,
        workspace_id: str | None = None,
    ) -> dict[str, Any]:
        reject_in_demo_mode(svc, "Ticket creation")
        tenant_id, user = await access.require_workspace_permission(
            request, workspace_id, "tickets:write"
        )
        _, _, quota = await access.enforce_quota(
            request,
            tenant_id,
            metric="tickets_created",
            limits=MONTHLY_TICKET_LIMITS,
        )
        ticket = await col.create(
            {
                "title": body.title.strip(),
                "priority": body.priority,
                "status": "open",
                "attachment_uri": body.attachment_uri.strip(),
            },
            tenant_id=tenant_id,
            owner_user_id=user["user_id"],
        )
        await svc.audit.record(
            tenant_id,
            actor_id=user["user_id"],
            action="ticket.created",
            resource_kind="ticket",
            resource_id=ticket["doc_id"],
            metadata={"priority": body.priority},
        )
        if svc.cfg.webhooks.enabled:
            await dispatch_event(
                svc,
                tenant_id,
                event="ticket.created",
                payload={"ticket_id": ticket["doc_id"], "title": ticket["data"]["title"]},
            )
        return {"ticket": ticket, "quota": quota}

    @router.post("/export", status_code=202)
    async def export_tickets(
        request: Request, workspace_id: str | None = None
    ) -> dict[str, Any]:
        tenant_id, user = await access.require_workspace_permission(
            request, workspace_id, "tickets:read"
        )

        async def _export(ctx: JobContext) -> dict[str, Any]:
            await ctx.update(progress=25, message="Reading workspace tickets")
            rows = await col.list(tenant_id=tenant_id, limit=200)
            await ctx.update(progress=90, message="Formatting export")
            return {"count": len(rows), "ids": [r["doc_id"] for r in rows]}

        return await svc.jobs.submit(
            tenant_id=tenant_id,
            owner_user_id=user["user_id"],
            kind="tickets:export",
            runner=_export,
        )

    @router.delete("/{ticket_id}")
    async def delete_ticket(
        ticket_id: str, request: Request, workspace_id: str | None = None
    ) -> dict[str, Any]:
        reject_in_demo_mode(svc, "Ticket deletion")
        tenant_id, user = await access.require_workspace_permission(
            request, workspace_id, "tickets:write"
        )
        if not await col.delete(ticket_id, tenant_id=tenant_id):
            raise HTTPException(status_code=404, detail="Ticket not found.")
        await svc.audit.record(
            tenant_id,
            actor_id=user["user_id"],
            action="ticket.deleted",
            resource_kind="ticket",
            resource_id=ticket_id,
        )
        return {"deleted": True}

    return router


TICKETS_FEATURE = Feature(
    key="tickets",
    title="Support Tickets Blueprint",
    description="Reference SaaS module combining collections, migrations, quotas, audit, jobs, blobs and webhooks.",
    router_factory=create_router,
    enabled=lambda _cfg: True,
    permissions={
        "admin": ("tickets:read", "tickets:write"),
        "member": ("tickets:read", "tickets:write"),
        "viewer": ("tickets:read",),
    },
    api_scopes={"tickets:read": "Read workspace support tickets."},
    blob_kinds=("ticket_attachment",),
    migrations=(TICKETS_MIGRATION,),
)
