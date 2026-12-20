from __future__ import annotations

import asyncio
import re
import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response

from deltaseed.engine.demo_mode import reject_in_demo_mode
from deltaseed.interfaces.deps import RequestAccess
from deltaseed.service import DeltaSeedService
from deltaseed.storage.tenant_context import system_rls_bypass

MAX_BLOB_UPLOAD_BYTES = 20 * 1024 * 1024  # 20 MiB default safety cap
_EXT_RE = re.compile(r"^[a-z0-9]{1,10}$")


def create_router(svc: DeltaSeedService, access: RequestAccess) -> APIRouter:
    router = APIRouter()

    @router.post("/api/v1/blobs", status_code=201)
    async def upload_blob(
        request: Request,
        file: UploadFile = File(...),
        resource_kind: str = Form(...),
        resource_id: str = Form(default=""),
        workspace_id: str | None = Form(default=None),
    ) -> dict[str, Any]:
        """Upload a tenant-scoped file to CAS and register its blob ACL.

        ``resource_kind`` must be declared by a mounted Feature via ``blob_kinds``
        (or be ``avatar``).
        """
        reject_in_demo_mode(svc, "Blob upload")
        tenant_id, user = await access.require_workspace_permission(
            request, workspace_id, "workspace:write"
        )
        kind = (resource_kind or "").strip()
        if kind != "avatar" and kind not in svc.allowed_blob_kinds:
            raise HTTPException(
                status_code=400,
                detail=f"Resource kind '{kind}' is not registered by any active module.",
            )
        raw = await file.read(MAX_BLOB_UPLOAD_BYTES + 1)
        if not raw:
            raise HTTPException(status_code=400, detail="Uploaded file is empty.")
        if len(raw) > MAX_BLOB_UPLOAD_BYTES:
            raise HTTPException(
                status_code=413,
                detail=f"File exceeds the {MAX_BLOB_UPLOAD_BYTES // (1024 * 1024)} MiB upload limit.",
            )
        suffix = Path(file.filename or "").suffix.lstrip(".").lower()
        ext = suffix if _EXT_RE.fullmatch(suffix) else "bin"
        blob_uri, sha256, size_bytes = await asyncio.to_thread(svc.cas.put_bytes, raw, ext)
        rid = (resource_id or "").strip() or uuid.uuid4().hex
        await svc.storage.add_blob_acl(
            blob_uri=blob_uri,
            resource_kind=kind,
            resource_id=rid,
            tenant_id=tenant_id,
            owner_user_id=user["user_id"],
        )
        return {
            "blob_uri": blob_uri,
            "sha256": sha256,
            "size_bytes": size_bytes,
            "resource_kind": kind,
            "resource_id": rid,
            "tenant_id": tenant_id,
        }

    @router.get("/blobs/{blob_path:path}")
    async def get_blob(blob_path: str, request: Request) -> Response:
        blob_uri = f"blobs/{blob_path.lstrip('/')}"
        status = await svc.rbac.get_status(access.extract_session_token(request))
        if not status["initialized"] and not svc.cfg.server.is_loopback_bound():
            raise HTTPException(status_code=401, detail="Authentication required.")
        if status["initialized"]:
            user = status.get("current_user")
            if not user:
                raise HTTPException(status_code=401, detail="Authentication required.")
            if status.get("access_block"):
                raise HTTPException(status_code=403, detail=status["access_block"])
            eff_role = user.get("effective_role") or user["role"]
            if eff_role == "pending":
                raise HTTPException(status_code=403, detail="Account pending approval.")
            active_tenant = status.get("active_tenant") or {"tenant_id": "default"}
            active_tid = str(active_tenant["tenant_id"])
            uid = user["user_id"]
            is_platform_admin = user["role"] == "admin"

            # Avatar owners and platform admins may read across workspace boundaries.
            # The ACL checks below still gate every blob read.
            with system_rls_bypass("Authenticated blob ACL lookup"):
                acls = await svc.storage.list_blob_acls(blob_uri)
            # Authorize built-in avatars plus any resource_kind explicitly declared by a
            # mounted Feature via ``blob_kinds``. Unknown kinds always answer 404.
            authorized = False
            for acl in acls:
                kind = acl["resource_kind"]
                if kind == "avatar":
                    if (
                        is_platform_admin
                        or acl["owner_user_id"] == uid
                        or acl["tenant_id"] == active_tid
                    ):
                        authorized = True
                        break
                elif kind in svc.allowed_blob_kinds and (
                    is_platform_admin or acl["tenant_id"] == active_tid
                ):
                    authorized = True
                    break
            if not authorized:
                # Return 404 for unauthorized or nonexistent blobs to prevent existence oracle
                raise HTTPException(status_code=404, detail="Blob not found")

        try:
            data = await asyncio.to_thread(svc.cas.read_bytes, blob_uri)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if data is None:
            raise HTTPException(status_code=404, detail="Blob not found")
        ext = Path(blob_path).suffix.lower()
        media_map = {
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".webp": "image/webp",
            ".gif": "image/gif",
            ".svg": "image/svg+xml",
        }
        headers = (
            {"Content-Security-Policy": "default-src 'none'; sandbox", "X-Content-Type-Options": "nosniff"}
            if ext == ".svg" else None
        )
        return Response(content=data, media_type=media_map.get(ext, "application/octet-stream"), headers=headers)

    return router
