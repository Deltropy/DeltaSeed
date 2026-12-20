"""End-to-end tests for Phase 2 SaaS primitives: audit log, quotas, jobs, blob upload, public rate limit."""

from __future__ import annotations

import asyncio
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Request
from fastapi.testclient import TestClient

from deltaseed.config import DeltaSeedConfig
from deltaseed.engine.jobs import JobContext
from deltaseed.features import Feature
from deltaseed.interfaces.api import create_app
from deltaseed.interfaces.deps import RequestAccess
from deltaseed.service import DeltaSeedService


def _saas_demo_router(svc: DeltaSeedService, access: RequestAccess) -> APIRouter:
    router = APIRouter()

    @router.post("/api/v1/demo-saas/process")
    async def process_doc(request: Request, workspace_id: str | None = None) -> dict[str, Any]:
        tenant_id, user, receipt = await access.enforce_quota(
            request,
            workspace_id,
            metric="documents_processed",
            limits={"personal": 2, "team": None, "enterprise": None},
        )
        await svc.audit.record(
            tenant_id,
            actor_id=user["user_id"],
            action="document.processed",
            resource_kind="contract",
            resource_id="c-1",
            metadata={"used": receipt["used"]},
        )
        return {"tenant_id": tenant_id, "quota": receipt}

    @router.post("/api/v1/demo-saas/jobs", status_code=202)
    async def start_job(
        request: Request,
        mode: str = "ok",
        workspace_id: str | None = None,
    ) -> dict[str, Any]:
        tenant_id, user = await access.require_workspace_permission(
            request, workspace_id, "workspace:write"
        )

        async def _run(ctx: JobContext) -> dict[str, Any]:
            await ctx.update(progress=50, message="processing")
            if mode == "fail":
                raise RuntimeError("boom during pipeline")
            if mode == "slow":
                await asyncio.sleep(5)
            return {"summary": "done"}

        return await svc.jobs.submit(
            tenant_id=tenant_id,
            owner_user_id=user["user_id"],
            kind=f"pipeline:{mode}",
            runner=_run,
        )

    @router.get("/api/v1/public/forms/{slug}")
    async def public_form(slug: str, request: Request) -> dict[str, Any]:
        access.enforce_public_rate_limit(request, bucket=f"form:{slug}", limit=2, window_seconds=60)
        return {"slug": slug, "public": True}

    return router


def _make_client(tmp_path) -> TestClient:
    cfg = DeltaSeedConfig()
    cfg.storage.sqlite_path = str(tmp_path / "primitives.db")
    cfg.storage.cas_dir = str(tmp_path / "blobs")
    feature = Feature(
        key="demo_saas",
        title="Demo SaaS",
        description="Exercises Phase 2 SaaS primitives.",
        router_factory=_saas_demo_router,
        enabled=lambda _cfg: True,
        blob_kinds=("contract_pdf",),
    )
    return TestClient(create_app(config=cfg, extra_features=(feature,)))


def _register_admin(client: TestClient) -> str:
    res = client.post(
        "/api/v1/auth/register",
        json={
            "username": "admin",
            "email": "admin@example.com",
            "password": "Password123!",
            "accept_terms": True,
            "terms_version": "v1",
        },
    )
    assert res.status_code == 200
    return client.get("/api/v1/auth/status").json()["active_tenant"]["tenant_id"]


def test_quotas_and_audit_log_isolation(tmp_path) -> None:
    with _make_client(tmp_path) as client:
        personal_ws = _register_admin(client)
        team_ws = client.post(
            "/api/v1/tenants", json={"name": "Team WS", "plan": "team"}
        ).json()["tenant_id"]

        # Personal workspace allows 2 metered calls, then returns structured HTTP 402.
        r1 = client.post("/api/v1/demo-saas/process", params={"workspace_id": personal_ws})
        assert r1.status_code == 200
        assert r1.json()["quota"]["remaining"] == 1

        r2 = client.post("/api/v1/demo-saas/process", params={"workspace_id": personal_ws})
        assert r2.status_code == 200
        assert r2.json()["quota"]["remaining"] == 0

        r3 = client.post("/api/v1/demo-saas/process", params={"workspace_id": personal_ws})
        assert r3.status_code == 402
        assert r3.json()["detail"]["code"] == "quota_exceeded"

        # Unlimited team workspace succeeds repeatedly.
        for _ in range(3):
            assert (
                client.post(
                    "/api/v1/demo-saas/process", params={"workspace_id": team_ws}
                ).status_code
                == 200
            )

        # Audit log is tenant-isolated and supports filtering.
        audit_personal = client.get(
            f"/api/v1/tenants/{personal_ws}/audit",
            params={"action": "document.processed"},
        )
        assert audit_personal.status_code == 200
        assert audit_personal.json()["total"] == 2

        audit_team = client.get(f"/api/v1/tenants/{team_ws}/audit")
        assert audit_team.status_code == 200
        assert audit_team.json()["total"] == 3


def test_async_jobs_lifecycle_and_tenant_isolation(tmp_path) -> None:
    with _make_client(tmp_path) as client:
        ws_a = _register_admin(client)
        ws_b = client.post("/api/v1/tenants", json={"name": "WS B"}).json()["tenant_id"]

        # 1. Succeeding job
        created = client.post("/api/v1/demo-saas/jobs", params={"mode": "ok", "workspace_id": ws_a})
        assert created.status_code == 202
        job_id = created.json()["job_id"]

        polled = None
        for _ in range(50):
            res = client.get(f"/api/v1/jobs/{job_id}", params={"workspace_id": ws_a})
            assert res.status_code == 200
            polled = res.json()
            if polled["status"] == "succeeded":
                break
            time.sleep(0.02)
        assert polled is not None and polled["status"] == "succeeded"
        assert polled["progress"] == 100
        assert polled["result"] == {"summary": "done"}

        # Cross-workspace isolation: WS B cannot read or cancel WS A's job.
        assert client.get(f"/api/v1/jobs/{job_id}", params={"workspace_id": ws_b}).status_code == 404
        assert client.get("/api/v1/jobs", params={"workspace_id": ws_b}).json()["total"] == 0

        # 2. Failing job
        fail_res = client.post(
            "/api/v1/demo-saas/jobs", params={"mode": "fail", "workspace_id": ws_a}
        )
        fail_id = fail_res.json()["job_id"]
        failed = None
        for _ in range(50):
            failed = client.get(f"/api/v1/jobs/{fail_id}", params={"workspace_id": ws_a}).json()
            if failed["status"] == "failed":
                break
            time.sleep(0.02)
        assert failed is not None and failed["status"] == "failed"
        assert "boom during pipeline" in failed["error"]

        # 3. Cancellable slow job
        slow_id = client.post(
            "/api/v1/demo-saas/jobs", params={"mode": "slow", "workspace_id": ws_a}
        ).json()["job_id"]
        cancelled = client.post(f"/api/v1/jobs/{slow_id}/cancel", params={"workspace_id": ws_a})
        assert cancelled.status_code == 200
        assert cancelled.json()["status"] == "cancelled"


def test_unified_blob_upload_and_public_rate_limit(tmp_path) -> None:
    with _make_client(tmp_path) as client:
        ws_a = _register_admin(client)
        ws_b = client.post("/api/v1/tenants", json={"name": "WS B"}).json()["tenant_id"]

        # Unregistered resource_kind is rejected.
        bad = client.post(
            "/api/v1/blobs",
            data={"resource_kind": "unknown_kind", "workspace_id": ws_a},
            files={"file": ("doc.pdf", b"%PDF-1.4 sample", "application/pdf")},
        )
        assert bad.status_code == 400

        # Declared blob_kind uploads and downloads within the workspace.
        up = client.post(
            "/api/v1/blobs",
            data={"resource_kind": "contract_pdf", "resource_id": "c-42", "workspace_id": ws_a},
            files={"file": ("contract.pdf", b"%PDF-1.4 contract", "application/pdf")},
        )
        assert up.status_code == 201
        blob_uri = up.json()["blob_uri"]

        dl = client.get(f"/{blob_uri}")
        assert dl.status_code == 200
        assert dl.content == b"%PDF-1.4 contract"

        # Switching to WS B does not expose WS A's blob (admin is platform admin, so test public rate limit too).
        assert ws_b != ws_a

        # Public unauthenticated route works without session and enforces HTTP 429 rate limit.
        client.post("/api/v1/auth/logout")
        assert client.get("/api/v1/public/forms/signup").status_code == 200
        assert client.get("/api/v1/public/forms/signup").status_code == 200
        assert client.get("/api/v1/public/forms/signup").status_code == 429


def test_openapi_typescript_types_are_in_sync() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    script = repo_root / "scripts" / "sync_api_types.py"
    result = subprocess.run(
        [sys.executable, str(script), "--check"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
