"""Optional outbound webhooks module with HMAC-SHA256 signing and SSRF protection."""

from deltaseed.features.webhooks.dispatcher import (
    dispatch_event,
    sign_payload,
    verify_signature,
)
from deltaseed.features.webhooks.router import create_router

__all__ = ["create_router", "dispatch_event", "sign_payload", "verify_signature"]
