"""Tests for outbound webhooks, SQL migrations, white-label branding, doctor CLI, and tickets blueprint."""

from __future__ import annotations

import asyncio
import importlib.util
import json
import subprocess
import sys
import time
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

from deltaseed.config import DeltaSeedConfig
from deltaseed.doctor import run_doctor
from deltaseed.features.webhooks import (
    dispatch_event,
    sign_payload,
    verify_signature,
)
from deltaseed.interfaces.api import create_app
from deltaseed.mail_templates import render_invite_email, render_verification_email
from deltaseed.service import DeltaSeedService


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


def test_webhooks_crud_ssrf_signing_and_dispatch(tmp_path) -> None:
    cfg = DeltaSeedConfig()
    cfg.storage.sqlite_path = str(tmp_path / "webhooks.db")
    cfg.storage.cas_dir = str(tmp_path / "blobs")
    cfg.webhooks.enabled = True
    cfg.webhooks.max_attempts = 2

    with TestClient(create_app(config=cfg)) as client:
        ws_a = _register_admin(client)
        ws_b = client.post("/api/v1/tenants", json={"name": "WS B"}).json()["tenant_id"]

        # SSRF guard blocks metadata & private URLs by default.
        assert (
            client.post(
                "/api/v1/webhooks",
                json={"url": "http://169.254.169.254/latest/meta-data", "events": ["*"]},
            ).status_code
            == 400
        )
        assert (
            client.post(
                "/api/v1/webhooks",
                json={"url": "http://127.0.0.1:9999/hook", "events": ["*"]},
            ).status_code
            == 400
        )

        # Valid HTTPS endpoint succeeds and returns signing secret once.
        created = client.post(
            "/api/v1/webhooks",
            params={"workspace_id": ws_a},
            json={"url": "https://hooks.example.com/receive", "events": ["ticket.created"]},
        )
        assert created.status_code == 201
        secret = created.json()["signing_secret"]
        endpoint_id = created.json()["endpoint"]["endpoint_id"]
        assert secret.startswith("whsec_")

        # Listing never leaks signing_secret and is tenant-isolated.
        listed = client.get("/api/v1/webhooks", params={"workspace_id": ws_a}).json()
        assert listed["total"] == 1
        assert "secret_enc" not in listed["items"][0]
        assert "signing_secret" not in listed["items"][0]
        assert client.get("/api/v1/webhooks", params={"workspace_id": ws_b}).json()["total"] == 0

        # Dispatch with retry (500 then 200) and verify HMAC-SHA256 signature.
        seen: list[tuple[bytes, str]] = []

        def _handler(request: httpx.Request) -> httpx.Response:
            seen.append((request.content, request.headers["X-DeltaSeed-Signature"]))
            if len(seen) == 1:
                return httpx.Response(500, text="retry me")
            return httpx.Response(200, json={"ok": True})

        svc: DeltaSeedService = client.app.state.service

        async def _dispatch() -> list[dict]:
            async with httpx.AsyncClient(transport=httpx.MockTransport(_handler)) as mock_http:
                return await dispatch_event(
                    svc,
                    ws_a,
                    event="ticket.created",
                    payload={"ticket_id": "t-1"},
                    http_client=mock_http,
                )

        deliveries = asyncio.run(_dispatch())
        assert len(deliveries) == 1
        assert deliveries[0]["ok"] is True
        assert deliveries[0]["attempts"] == 2
        assert len(seen) == 2
        body, sig = seen[1]
        assert verify_signature(secret, body, sig) is True
        assert verify_signature("wrong-secret", body, sig) is False

        # Delivery log is persisted and tenant-isolated.
        logs_a = client.get("/api/v1/webhooks/deliveries", params={"workspace_id": ws_a}).json()
        assert logs_a["total"] == 1
        assert logs_a["items"][0]["event"] == "ticket.created"
        assert (
            client.get("/api/v1/webhooks/deliveries", params={"workspace_id": ws_b}).json()["total"]
            == 0
        )

        # Delete endpoint.
        assert (
            client.delete(
                f"/api/v1/webhooks/{endpoint_id}", params={"workspace_id": ws_a}
            ).status_code
            == 200
        )


def test_webhook_signature_round_trip() -> None:
    sig = sign_payload("whsec_test", b'{"hello":"world"}', timestamp=1_700_000_000)
    assert verify_signature("whsec_test", b'{"hello":"world"}', sig, now=1_700_000_050) is True
    assert verify_signature("whsec_test", b'{"hello":"world"}', sig, now=1_700_001_000) is False


def test_white_label_branding_and_doctor(tmp_path) -> None:
    cfg = DeltaSeedConfig()
    cfg.storage.sqlite_path = str(tmp_path / "brand.db")
    cfg.storage.cas_dir = str(tmp_path / "blobs")
    cfg.brand.name = "AcmeFlow"

    app = create_app(config=cfg)
    assert app.title == "AcmeFlow API"
    with TestClient(app) as client:
        health = client.get("/api/v1/system/health").json()
        assert health["brand"]["name"] == "AcmeFlow"

    subj, text, html_body = render_verification_email(
        username="alice", verify_url="https://acme.test/verify", brand_name="AcmeFlow"
    )
    assert "AcmeFlow" in subj and "AcmeFlow" in text and "AcmeFlow" in html_body
    inv_subj, _, inv_html = render_invite_email(
        workspace="Core", invite_url="https://acme.test/inv", role="member", brand_name="AcmeFlow"
    )
    assert "AcmeFlow" in inv_subj
    assert "knowledge bases" not in inv_html

    report = asyncio.run(run_doctor(cfg))
    assert report["ok"] is True
    assert report["brand"] == "AcmeFlow"
    assert any(c["name"] == "storage" and c["status"] == "ok" for c in report["checks"])

    repo_root = Path(__file__).resolve().parents[1]
    cli = subprocess.run(
        [sys.executable, "-m", "deltaseed.doctor", "--json"],
        cwd=str(repo_root),
        capture_output=True,
        text=True,
        check=False,
    )
    assert cli.returncode == 0
    parsed = json.loads(cli.stdout)
    assert parsed["ok"] is True


def test_reference_tickets_blueprint_and_sql_migrations(tmp_path) -> None:
    repo_root = Path(__file__).resolve().parents[1]
    blueprint_path = repo_root / "examples" / "tickets_blueprint.py"
    spec = importlib.util.spec_from_file_location("tickets_blueprint", blueprint_path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    cfg = DeltaSeedConfig()
    cfg.storage.sqlite_path = str(tmp_path / "blueprint.db")
    cfg.storage.cas_dir = str(tmp_path / "blobs")

    with TestClient(create_app(config=cfg, extra_features=(mod.TICKETS_FEATURE,))) as client:
        ws = _register_admin(client)
        svc: DeltaSeedService = client.app.state.service

        # SQL migration ran idempotently on startup and created blueprint_ticket_tags.
        async def _check_migration() -> list[str]:
            cur = await svc.storage.conn.execute(  # type: ignore[attr-defined]
                "SELECT name FROM sqlite_master WHERE type='table' AND name='blueprint_ticket_tags'"
            )
            assert await cur.fetchone() is not None
            return await svc.storage.apply_migrations([mod.TICKETS_MIGRATION])

        assert asyncio.run(_check_migration()) == []

        # Upload attachment using blueprint's declared blob_kinds.
        up = client.post(
            "/api/v1/blobs",
            data={"resource_kind": "ticket_attachment", "workspace_id": ws},
            files={"file": ("screenshot.png", b"\x89PNG\r\n", "image/png")},
        )
        assert up.status_code == 201
        blob_uri = up.json()["blob_uri"]

        # Create ticket (collection + quota + audit).
        created = client.post(
            "/api/v1/tickets",
            params={"workspace_id": ws},
            json={"title": "Login slow", "priority": "high", "attachment_uri": blob_uri},
        )
        assert created.status_code == 201
        ticket_id = created.json()["ticket"]["doc_id"]

        # Async export job succeeds.
        job_id = client.post("/api/v1/tickets/export", params={"workspace_id": ws}).json()["job_id"]
        job = None
        for _ in range(50):
            job = client.get(f"/api/v1/jobs/{job_id}", params={"workspace_id": ws}).json()
            if job["status"] == "succeeded":
                break
            time.sleep(0.02)
        assert job is not None and job["status"] == "succeeded"
        assert job["result"]["count"] == 1

        # Audit log recorded creation, then delete ticket.
        audit = client.get(f"/api/v1/tenants/{ws}/audit", params={"action": "ticket.created"}).json()
        assert audit["total"] == 1
        assert client.delete(f"/api/v1/tickets/{ticket_id}", params={"workspace_id": ws}).status_code == 200
