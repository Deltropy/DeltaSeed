#!/usr/bin/env python3
"""Scaffold a full-stack, tenant-isolated DeltaSeed product module.

Usage:
    python3 scripts/scaffold_module.py <module_name> [--force] [--dry-run]

Generates:
    - src/deltaseed/features/<name>/__init__.py
    - src/deltaseed/features/<name>/router.py
    - tests/test_<name>.py
    - frontend/src/modules/<name>/index.tsx
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

NAME_RE = re.compile(r"^[a-z][a-z0-9_]{1,31}$")
REPO_ROOT = Path(__file__).resolve().parents[1]


def _pascal(name: str) -> str:
    return "".join(part.capitalize() for part in name.split("_") if part)


def _camel(name: str) -> str:
    parts = [part for part in name.split("_") if part]
    return parts[0] + "".join(part.capitalize() for part in parts[1:])


def _title(name: str) -> str:
    return " ".join(part.capitalize() for part in name.split("_") if part)


def _slug(name: str) -> str:
    return name.replace("_", "-")


def render_files(name: str) -> dict[Path, str]:
    pascal = _pascal(name)
    camel = _camel(name)
    title = _title(name)
    slug = _slug(name)

    backend_init = f'''"""Optional {title} product module."""

from deltaseed.features.{name}.router import create_router

__all__ = ["create_router"]
'''

    backend_router = f'''"""Tenant-isolated CRUD router for the {title} module."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from deltaseed.engine.demo_mode import reject_in_demo_mode
from deltaseed.interfaces.deps import RequestAccess
from deltaseed.service import DeltaSeedService


class Create{pascal}Request(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    data: dict[str, Any] = Field(default_factory=dict)


class Update{pascal}Request(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    data: dict[str, Any] | None = None


def create_router(svc: DeltaSeedService, access: RequestAccess) -> APIRouter:
    router = APIRouter(prefix="/api/v1/{slug}", tags=["{slug}"])
    col = svc.collection("{name}")

    @router.get("")
    async def list_items(
        request: Request,
        workspace_id: str | None = None,
        limit: int = Query(default=50, ge=1, le=200),
        offset: int = Query(default=0, ge=0),
    ) -> dict[str, Any]:
        tenant_id, _ = await access.require_workspace_permission(
            request, workspace_id, "workspace:read"
        )
        items = await col.list(tenant_id=tenant_id, limit=limit, offset=offset)
        total = await col.count(tenant_id=tenant_id)
        return {{"items": items, "total": total, "limit": limit, "offset": offset}}

    @router.post("", status_code=201)
    async def create_item(
        body: Create{pascal}Request,
        request: Request,
        workspace_id: str | None = None,
    ) -> dict[str, Any]:
        reject_in_demo_mode(svc, "{title} creation")
        tenant_id, user = await access.require_workspace_permission(
            request, workspace_id, "workspace:write"
        )
        payload = {{"title": body.title.strip(), **body.data}}
        return await col.create(payload, tenant_id=tenant_id, owner_user_id=user["user_id"])

    @router.get("/{{doc_id}}")
    async def get_item(
        doc_id: str, request: Request, workspace_id: str | None = None
    ) -> dict[str, Any]:
        tenant_id, _ = await access.require_workspace_permission(
            request, workspace_id, "workspace:read"
        )
        item = await col.get(doc_id, tenant_id=tenant_id)
        if item is None:
            raise HTTPException(status_code=404, detail="{title} item not found.")
        return item

    @router.patch("/{{doc_id}}")
    async def update_item(
        doc_id: str,
        body: Update{pascal}Request,
        request: Request,
        workspace_id: str | None = None,
    ) -> dict[str, Any]:
        reject_in_demo_mode(svc, "{title} update")
        tenant_id, _ = await access.require_workspace_permission(
            request, workspace_id, "workspace:write"
        )
        updates: dict[str, Any] = {{}}
        if body.title is not None:
            updates["title"] = body.title.strip()
        if body.data is not None:
            updates.update(body.data)
        item = await col.patch(doc_id, updates, tenant_id=tenant_id)
        if item is None:
            raise HTTPException(status_code=404, detail="{title} item not found.")
        return item

    @router.delete("/{{doc_id}}")
    async def delete_item(
        doc_id: str, request: Request, workspace_id: str | None = None
    ) -> dict[str, Any]:
        reject_in_demo_mode(svc, "{title} deletion")
        tenant_id, _ = await access.require_workspace_permission(
            request, workspace_id, "workspace:write"
        )
        deleted = await col.delete(doc_id, tenant_id=tenant_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="{title} item not found.")
        return {{"deleted": True}}

    return router
'''

    backend_test = f'''"""CRUD and cross-workspace isolation tests for the {title} module."""

from __future__ import annotations

from fastapi.testclient import TestClient

from deltaseed.config import DeltaSeedConfig
from deltaseed.features import Feature
from deltaseed.features.{name} import create_router
from deltaseed.interfaces.api import create_app


def _make_client(tmp_path) -> TestClient:
    cfg = DeltaSeedConfig()
    cfg.storage.sqlite_path = str(tmp_path / "{name}.db")
    cfg.storage.cas_dir = str(tmp_path / "blobs")
    feature = Feature(
        key="{name}",
        title="{title}",
        description="{title} module",
        router_factory=create_router,
        enabled=lambda _cfg: True,
    )
    return TestClient(create_app(config=cfg, extra_features=(feature,)))


def test_{name}_crud_and_tenant_isolation(tmp_path) -> None:
    with _make_client(tmp_path) as client:
        reg = client.post(
            "/api/v1/auth/register",
            json={{
                "username": "owner",
                "email": "owner@example.com",
                "password": "Password123!",
                "accept_terms": True,
                "terms_version": "v1",
            }},
        )
        assert reg.status_code == 200
        ws_a = client.get("/api/v1/auth/status").json()["active_tenant"]["tenant_id"]

        created = client.post("/api/v1/{slug}", json={{"title": "First item"}})
        assert created.status_code == 201
        doc_id = created.json()["doc_id"]

        ws_b = client.post("/api/v1/tenants", json={{"name": "Second WS"}}).json()["tenant_id"]

        # Workspace B must not see Workspace A's record.
        assert client.get(f"/api/v1/{slug}/{{doc_id}}", params={{"workspace_id": ws_b}}).status_code == 404
        assert client.get("/api/v1/{slug}", params={{"workspace_id": ws_b}}).json()["total"] == 0

        # Workspace A can read, update, and delete its own record.
        patched = client.patch(
            f"/api/v1/{slug}/{{doc_id}}",
            params={{"workspace_id": ws_a}},
            json={{"title": "Renamed"}},
        )
        assert patched.status_code == 200
        assert patched.json()["data"]["title"] == "Renamed"

        deleted = client.delete(f"/api/v1/{slug}/{{doc_id}}", params={{"workspace_id": ws_a}})
        assert deleted.status_code == 200
        assert deleted.json()["deleted"] is True
'''

    frontend_module = f'''import {{ Boxes }} from "lucide-react";
import {{ Card }} from "@/components/ui/primitives";
import {{ localize }} from "@/lib/copy";
import {{ useI18n }} from "@/i18n";
import type {{ ProductModule }} from "@/modules/registry";

export function {pascal}Page() {{
  const {{ locale }} = useI18n();
  return (
    <div className="mx-auto max-w-5xl space-y-5">
      <div>
        <h1 className="text-lg font-semibold text-fg">{title}</h1>
        <p className="mt-0.5 text-xs text-fg-muted">
          {{localize(
            locale,
            "已接入工作区隔离的 {title} 模块，后端接口位于 /api/v1/{slug}。",
            "Workspace-scoped {title} module backed by /api/v1/{slug}.",
          )}}
        </p>
      </div>
      <Card className="p-5 text-sm text-fg-secondary">
        {{localize(locale, "在此构建你的业务界面。", "Build your module UI here.")}}
      </Card>
    </div>
  );
}}

export const {camel}Module: ProductModule = {{
  id: "{name}",
  routes: [{{ path: "/{slug}", component: {pascal}Page }}],
  navItems: [
    {{
      to: "/{slug}",
      label: () => "{title}",
      icon: Boxes,
    }},
  ],
  resolveTitle: (pathname) => (pathname.startsWith("/{slug}") ? "{title}" : null),
}};
'''

    return {
        REPO_ROOT / "src" / "deltaseed" / "features" / name / "__init__.py": backend_init,
        REPO_ROOT / "src" / "deltaseed" / "features" / name / "router.py": backend_router,
        REPO_ROOT / "tests" / f"test_{name}.py": backend_test,
        REPO_ROOT / "frontend" / "src" / "modules" / name / "index.tsx": frontend_module,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Scaffold a DeltaSeed product module.")
    parser.add_argument("name", help="Snake-case module name (e.g. tickets, crm_deals).")
    parser.add_argument("--force", action="store_true", help="Overwrite existing files.")
    parser.add_argument("--dry-run", action="store_true", help="Print paths without writing.")
    args = parser.parse_args(argv)

    name = args.name.strip().lower()
    if not NAME_RE.fullmatch(name):
        print(f"Error: module name '{name}' must match {NAME_RE.pattern}", file=sys.stderr)
        return 2

    files = render_files(name)
    if not args.force and not args.dry_run:
        existing = [p for p in files if p.exists()]
        if existing:
            for path in existing:
                print(f"Error: already exists: {path.relative_to(REPO_ROOT)}", file=sys.stderr)
            print("Pass --force to overwrite.", file=sys.stderr)
            return 1

    for path, content in files.items():
        rel = path.relative_to(REPO_ROOT)
        if args.dry_run:
            print(f"[dry-run] would write {rel}")
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        print(f"created {rel}")

    camel = _camel(name)
    title = _title(name)
    print("\nNext steps:")
    print(f"  1. Register Feature('{name}', ...) in src/deltaseed/features/registry.py")
    print(f"  2. Add {camel}Module to PRODUCT_MODULES in frontend/src/modules/registry.ts")
    print(f"  3. Run: uv run pytest -q tests/test_{name}.py  # ({title} isolation test)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
