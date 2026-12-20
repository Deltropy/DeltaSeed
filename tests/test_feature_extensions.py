"""Tests for declarative Feature extensions: permissions, API scopes, blob kinds, plan gating."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Request
from fastapi.testclient import TestClient

from deltaseed.config import DeltaSeedConfig
from deltaseed.features import Feature
from deltaseed.interfaces.api import create_app
from deltaseed.interfaces.deps import RequestAccess
from deltaseed.service import DeltaSeedService


def _sample_feature_router(svc: DeltaSeedService, access: RequestAccess) -> APIRouter:
    router = APIRouter(prefix="/api/v1/sample")

    @router.post("/triage")
    async def triage(request: Request, workspace_id: str | None = None) -> dict[str, Any]:
        tenant_id, user = await access.require_workspace_permission(
            request, workspace_id, "sample:triage"
        )
        return {"tenant_id": tenant_id, "user_id": user["user_id"]}

    @router.get("/pro-only")
    async def pro_only(request: Request, workspace_id: str | None = None) -> dict[str, Any]:
        tenant_id, _, plan = await access.require_plan(request, workspace_id, min_plan="team")
        return {"tenant_id": tenant_id, "plan": plan}

    @router.get("/programmatic")
    async def programmatic(request: Request) -> dict[str, Any]:
        ctx = await access.authorize_programmatic(request, scope="sample:read")
        return {"tenant_id": ctx["tenant_id"], "actor": ctx["actor"]}

    return router


def _sample_feature() -> Feature:
    return Feature(
        key="sample",
        title="Sample SaaS Module",
        description="Exercises declarative Feature extensions.",
        router_factory=_sample_feature_router,
        enabled=lambda _cfg: True,
        permissions={
            "admin": ("sample:triage", "sample:read"),
            "member": ("sample:triage", "sample:read"),
            "viewer": ("sample:read",),
        },
        api_scopes={"sample:read": "Read sample module resources."},
        blob_kinds=("sample_attachment",),
    )


def _client_with_sample(tmp_path) -> TestClient:
    cfg = DeltaSeedConfig()
    cfg.storage.sqlite_path = str(tmp_path / "ext.db")
    cfg.storage.cas_dir = str(tmp_path / "blobs")
    return TestClient(create_app(config=cfg, extra_features=(_sample_feature(),)))


def test_feature_custom_permissions_scopes_blobs_and_plan_gate(tmp_path) -> None:
    with _client_with_sample(tmp_path) as client:
        # 1. Register platform admin (gets personal home workspace).
        reg = client.post(
            "/api/v1/auth/register",
            json={
                "username": "admin",
                "email": "admin@example.com",
                "password": "Password123!",
                "accept_terms": True,
                "terms_version": "v1",
            },
        )
        assert reg.status_code == 200
        personal_ws = client.get("/api/v1/auth/status").json()["active_tenant"]["tenant_id"]

        # Custom permission works for admin.
        assert client.post("/api/v1/sample/triage").status_code == 200

        # 2. Plan gating: personal workspace gets 402; team workspace gets 200.
        assert client.get("/api/v1/sample/pro-only", params={"workspace_id": personal_ws}).status_code == 402
        team_ws = client.post(
            "/api/v1/tenants", json={"name": "Team WS", "plan": "team"}
        ).json()["tenant_id"]
        ok_plan = client.get("/api/v1/sample/pro-only", params={"workspace_id": team_ws})
        assert ok_plan.status_code == 200
        assert ok_plan.json()["plan"] == "team"

        # 3. Custom API scope is listed, accepted when creating a key, and works for programmatic calls.
        scopes = client.get("/api/v1/api-keys/scopes").json()
        assert any(item["scope"] == "sample:read" for item in scopes)

        created_key = client.post(
            f"/api/v1/workspaces/{team_ws}/api-keys",
            json={"name": "Sample Key", "scopes": ["sample:read"]},
        )
        assert created_key.status_code == 200
        plaintext = created_key.json()["plaintext"]

        prog = client.get(
            "/api/v1/sample/programmatic", headers={"Authorization": f"Bearer {plaintext}"}
        )
        assert prog.status_code == 200
        assert prog.json()["tenant_id"] == team_ws

        # 4. Custom blob_kinds are authorized for workspace members, while undeclared kinds stay 404.
        svc: DeltaSeedService = client.app.state.service
        blob_uri, _, _ = svc.cas.put_bytes(b"hello attachment", ext="txt")
        undeclared_uri, _, _ = svc.cas.put_bytes(b"secret", ext="txt")
        import asyncio

        async def _seed_acls() -> None:
            await svc.storage.add_blob_acl(
                blob_uri=blob_uri,
                resource_kind="sample_attachment",
                resource_id="doc-1",
                tenant_id=team_ws,
            )
            await svc.storage.add_blob_acl(
                blob_uri=undeclared_uri,
                resource_kind="undeclared_kind",
                resource_id="doc-2",
                tenant_id=team_ws,
            )

        asyncio.run(_seed_acls())

        # Switch active workspace to team_ws and verify blob access.
        assert client.post("/api/v1/auth/switch-tenant", json={"tenant_id": team_ws}).status_code == 200
        allowed = client.get(f"/{blob_uri}")
        assert allowed.status_code == 200
        assert allowed.content == b"hello attachment"
        assert client.get(f"/{undeclared_uri}").status_code == 404


def test_scaffold_module_dry_run() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    script = repo_root / "scripts" / "scaffold_module.py"
    result = subprocess.run(
        [sys.executable, str(script), "crm_deals", "--dry-run"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0
    assert "src/deltaseed/features/crm_deals/router.py" in result.stdout
    assert "tests/test_crm_deals.py" in result.stdout
    assert "frontend/src/modules/crm_deals/index.tsx" in result.stdout
