"""Signed, SSRF-guarded outbound webhook delivery and delivery log persistence."""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import time
import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

import httpx

from deltaseed.security import validate_provider_base_url

if TYPE_CHECKING:
    from deltaseed.service import DeltaSeedService

ENDPOINTS_COLLECTION = "webhook_endpoints"
DELIVERIES_COLLECTION = "webhook_deliveries"
SIGNATURE_HEADER = "X-DeltaSeed-Signature"
EVENT_HEADER = "X-DeltaSeed-Event"
DELIVERY_HEADER = "X-DeltaSeed-Delivery"


def generate_webhook_secret() -> str:
    return f"whsec_{secrets.token_hex(24)}"


def sign_payload(secret: str, body: bytes, timestamp: int | None = None) -> str:
    ts = int(time.time()) if timestamp is None else int(timestamp)
    signed = f"{ts}.".encode("ascii") + body
    digest = hmac.new(secret.encode("utf-8"), signed, hashlib.sha256).hexdigest()
    return f"t={ts},v1={digest}"


def verify_signature(
    secret: str,
    body: bytes,
    header: str,
    *,
    tolerance_seconds: int = 300,
    now: int | None = None,
) -> bool:
    parts: dict[str, str] = {}
    for item in (header or "").split(","):
        key, sep, val = item.strip().partition("=")
        if sep and key:
            parts[key.strip()] = val.strip()
    ts_raw = parts.get("t", "")
    sig = parts.get("v1", "")
    if not ts_raw.isdigit() or not sig:
        return False
    ts = int(ts_raw)
    current = int(time.time()) if now is None else int(now)
    if abs(current - ts) > tolerance_seconds:
        return False
    expected = sign_payload(secret, body, timestamp=ts).split("v1=", 1)[1]
    return hmac.compare_digest(sig, expected)


def validate_webhook_url(url: str, *, allow_local: bool = False) -> str:
    return validate_provider_base_url(url, allow_local=allow_local)


async def deliver_to_endpoint(
    svc: DeltaSeedService,
    tenant_id: str,
    endpoint: dict[str, Any],
    *,
    event: str,
    payload: dict[str, Any],
    http_client: httpx.AsyncClient | None = None,
) -> dict[str, Any]:
    """Sign and POST one webhook event, retrying up to ``max_attempts`` and logging the outcome."""
    data = endpoint["data"]
    url = validate_webhook_url(
        data["url"], allow_local=svc.cfg.webhooks.allow_local_targets
    )
    secret = svc.secret_box.decrypt(data.get("secret_enc", ""))
    delivery_id = uuid.uuid4().hex
    envelope = {
        "id": delivery_id,
        "event": event,
        "tenant_id": tenant_id,
        "created_at": datetime.now(UTC).isoformat(),
        "data": payload,
    }
    body = json.dumps(envelope, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        EVENT_HEADER: event,
        DELIVERY_HEADER: delivery_id,
        SIGNATURE_HEADER: sign_payload(secret, body),
    }

    max_attempts = max(1, int(svc.cfg.webhooks.max_attempts))
    timeout = float(svc.cfg.webhooks.timeout_seconds)
    status_code = 0
    ok = False
    error = ""
    attempts = 0

    owns_client = http_client is None
    client = http_client or httpx.AsyncClient(timeout=timeout, follow_redirects=False)
    try:
        for attempt in range(1, max_attempts + 1):
            attempts = attempt
            try:
                resp = await client.post(url, content=body, headers=headers)
                status_code = resp.status_code
                if 200 <= resp.status_code < 300:
                    ok = True
                    error = ""
                    break
                error = f"HTTP {resp.status_code}"
            except Exception as exc:
                error = str(exc)[:240] or exc.__class__.__name__
    finally:
        if owns_client:
            await client.aclose()

    record = {
        "delivery_id": delivery_id,
        "endpoint_id": endpoint["doc_id"],
        "url": url,
        "event": event,
        "ok": ok,
        "status_code": status_code,
        "attempts": attempts,
        "error": error,
        "delivered_at": datetime.now(UTC).isoformat(),
    }
    await svc.collection(DELIVERIES_COLLECTION).put(
        delivery_id, record, tenant_id=tenant_id
    )
    return record


async def dispatch_event(
    svc: DeltaSeedService,
    tenant_id: str,
    *,
    event: str,
    payload: dict[str, Any],
    http_client: httpx.AsyncClient | None = None,
) -> list[dict[str, Any]]:
    """Fan out ``event`` to every active workspace webhook subscribed to it (or ``*``)."""
    endpoints = await svc.collection(ENDPOINTS_COLLECTION).list(tenant_id=tenant_id, limit=100)
    deliveries: list[dict[str, Any]] = []
    for endpoint in endpoints:
        data = endpoint["data"]
        if not data.get("enabled", True):
            continue
        subscribed = set(data.get("events") or [])
        if "*" not in subscribed and event not in subscribed:
            continue
        deliveries.append(
            await deliver_to_endpoint(
                svc,
                tenant_id,
                endpoint,
                event=event,
                payload=payload,
                http_client=http_client,
            )
        )
    return deliveries
