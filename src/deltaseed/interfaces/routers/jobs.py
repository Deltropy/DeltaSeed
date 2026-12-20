"""Workspace-scoped background job polling and cancellation endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request

from deltaseed.engine.demo_mode import reject_in_demo_mode
from deltaseed.interfaces.deps import RequestAccess
from deltaseed.service import DeltaSeedService


def create_router(svc: DeltaSeedService, access: RequestAccess) -> APIRouter:
    router = APIRouter(prefix="/api/v1/jobs", tags=["jobs"])

    @router.get("")
    async def list_jobs(
        request: Request,
        workspace_id: str | None = None,
        limit: int = Query(default=50, ge=1, le=200),
        offset: int = Query(default=0, ge=0),
    ) -> dict[str, Any]:
        tenant_id, _ = await access.require_workspace_permission(
            request, workspace_id, "workspace:read"
        )
        return await svc.jobs.list(tenant_id=tenant_id, limit=limit, offset=offset)

    @router.get("/{job_id}")
    async def get_job(
        job_id: str, request: Request, workspace_id: str | None = None
    ) -> dict[str, Any]:
        tenant_id, _ = await access.require_workspace_permission(
            request, workspace_id, "workspace:read"
        )
        job = await svc.jobs.get(job_id, tenant_id=tenant_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Job not found.")
        return job

    @router.post("/{job_id}/cancel")
    async def cancel_job(
        job_id: str, request: Request, workspace_id: str | None = None
    ) -> dict[str, Any]:
        reject_in_demo_mode(svc, "Job cancellation")
        tenant_id, _ = await access.require_workspace_permission(
            request, workspace_id, "workspace:write"
        )
        job = await svc.jobs.cancel(job_id, tenant_id=tenant_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Job not found.")
        return job

    return router
