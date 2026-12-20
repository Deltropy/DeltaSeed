"""Feature registry.

Adding an optional module takes three steps:

1. Create ``deltaseed/features/<name>/`` with a ``create_router(svc, access)`` factory.
2. Add a configuration flag (an env var plus a field on the config model).
3. Register a ``Feature`` below.

Anything not registered is simply never mounted, so a module can live in the tree
without exposing endpoints until a deployment opts in.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from fastapi import APIRouter, FastAPI

if TYPE_CHECKING:
    from deltaseed.config import DeltaSeedConfig
    from deltaseed.interfaces.deps import RequestAccess
    from deltaseed.service import DeltaSeedService
    from deltaseed.storage.migrations import SchemaMigration

RouterFactory = Callable[["DeltaSeedService", "RequestAccess"], APIRouter]
MiddlewareFactory = Callable[
    ["DeltaSeedService", "RequestAccess"], tuple[type, dict[str, Any]]
]


@dataclass(frozen=True)
class Feature:
    key: str
    title: str
    description: str
    router_factory: RouterFactory
    enabled: Callable[[DeltaSeedConfig], bool]
    default_enabled: bool = False
    tags: tuple[str, ...] = field(default_factory=tuple)
    middleware_factory: MiddlewareFactory | None = None
    permissions: dict[str, tuple[str, ...]] = field(default_factory=dict)
    api_scopes: dict[str, str] = field(default_factory=dict)
    blob_kinds: tuple[str, ...] = field(default_factory=tuple)
    migrations: tuple[SchemaMigration, ...] = field(default_factory=tuple)

    def is_enabled(self, cfg: DeltaSeedConfig) -> bool:
        return bool(self.enabled(cfg))


def _identity_enabled(cfg: DeltaSeedConfig) -> bool:
    return cfg.identity.enabled


def _ai_enabled(cfg: DeltaSeedConfig) -> bool:
    return cfg.models.llm.enabled and cfg.models.llm.provider != "none"


def _sso_enabled(cfg: DeltaSeedConfig) -> bool:
    return cfg.sso.enabled


def _billing_enabled(cfg: DeltaSeedConfig) -> bool:
    """Both keys are required.

    Without the webhook secret no subscription could ever be verified, so Checkout
    would only ever take a payment the deployment cannot honour. The module stays
    unmounted instead of exposing routes that can only fail.
    """
    return (
        cfg.billing.enabled
        and bool(cfg.billing.resolved_secret_key())
        and bool(cfg.billing.resolved_webhook_secret())
    )


def _webhooks_enabled(cfg: DeltaSeedConfig) -> bool:
    return cfg.webhooks.enabled


def _load_factory(module: str, attr: str = "create_router") -> RouterFactory:
    def factory(svc: DeltaSeedService, access: RequestAccess) -> APIRouter:
        from importlib import import_module

        module_obj = import_module(module)
        return getattr(module_obj, attr)(svc, access)

    return factory


def _load_middleware(module: str, attr: str) -> MiddlewareFactory:
    def factory(svc: DeltaSeedService, access: RequestAccess) -> tuple[type, dict[str, Any]]:
        from importlib import import_module

        module_obj = import_module(module)
        return getattr(module_obj, attr)(svc, access)

    return factory


FEATURES: tuple[Feature, ...] = (
    Feature(
        key="identity",
        title="Sign-in extras",
        description=(
            "Email verification, password reset, OAuth providers and passkeys, plus the "
            "terms gate for accounts an OAuth provider created. On by default; turn the "
            "whole surface off with DELTASEED_IDENTITY_ENABLED=0."
        ),
        router_factory=_load_factory("deltaseed.features.identity"),
        enabled=_identity_enabled,
        default_enabled=True,
        tags=("auth",),
        middleware_factory=_load_middleware("deltaseed.features.identity", "terms_middleware"),
    ),
    Feature(
        key="sso",
        title="Enterprise SSO",
        description=(
            "One OIDC identity provider per workspace: administrator-managed issuer, "
            "test-before-enable, invitation-bound first sign-in, account linking and a "
            "workspace-scoped session. Enable with DELTASEED_SSO_ENABLED=1."
        ),
        router_factory=_load_factory("deltaseed.features.sso.router"),
        enabled=_sso_enabled,
        tags=("optional", "auth"),
    ),
    Feature(
        key="ai",
        title="AI chat",
        description=(
            "Conversation storage plus an OpenAI-compatible completion endpoint, with "
            "usage metering. Enable with DELTASEED_AI_ENABLED=1."
        ),
        router_factory=_load_factory("deltaseed.features.ai.router"),
        enabled=_ai_enabled,
        tags=("optional", "llm"),
    ),
    Feature(
        key="billing",
        title="Stripe billing",
        description=(
            "Stripe Checkout and the Billing Portal per workspace, with a signed webhook "
            "as the only writer of a paid plan. Enable with DELTASEED_BILLING_ENABLED=1 "
            "plus DELTASEED_STRIPE_SECRET_KEY and DELTASEED_STRIPE_WEBHOOK_SECRET."
        ),
        router_factory=_load_factory("deltaseed.features.billing.router"),
        enabled=_billing_enabled,
        tags=("optional", "billing"),
    ),
    Feature(
        key="agent_example",
        title="Agent example",
        description="Count characters and lines in text and record the call in workspace usage.",
        router_factory=_load_factory("deltaseed.features.agent_example.router"),
        enabled=lambda cfg: cfg.agent_example_enabled,
        tags=("optional", "example"),
    ),
    Feature(
        key="webhooks",
        title="Outbound webhooks",
        description=(
            "Workspace-managed outbound webhook endpoints with HMAC-SHA256 signing, "
            "SSRF protection, retries and delivery logs. Enable with DELTASEED_WEBHOOKS_ENABLED=1."
        ),
        router_factory=_load_factory("deltaseed.features.webhooks.router"),
        enabled=_webhooks_enabled,
        tags=("optional", "integrations"),
        permissions={"admin": ("webhooks:manage",)},
        api_scopes={"webhooks:manage": "Manage workspace outbound webhook endpoints."},
    ),
)


def enabled_features(cfg: DeltaSeedConfig) -> tuple[Feature, ...]:
    return tuple(feature for feature in FEATURES if feature.is_enabled(cfg))


def mount_features(
    app: FastAPI,
    svc: DeltaSeedService,
    access: RequestAccess,
    *,
    extra_features: Iterable[Feature] = (),
) -> tuple[str, ...]:
    """Mount every enabled feature router and return the mounted keys."""
    mounted: list[str] = []
    for feature in (*FEATURES, *extra_features):
        if not feature.is_enabled(svc.cfg):
            continue
        svc.register_feature_extensions(
            permissions=feature.permissions,
            api_scopes=feature.api_scopes,
            blob_kinds=feature.blob_kinds,
            migrations=feature.migrations,
        )
        app.include_router(feature.router_factory(svc, access))
        if feature.middleware_factory is not None:
            middleware, options = feature.middleware_factory(svc, access)
            app.add_middleware(middleware, **options)
        mounted.append(feature.key)
    return tuple(mounted)


def describe_features(cfg: DeltaSeedConfig) -> list[dict[str, Any]]:
    return [
        {
            "key": feature.key,
            "title": feature.title,
            "description": feature.description,
            "enabled": feature.is_enabled(cfg),
            "default": feature.default_enabled,
            "tags": list(feature.tags),
        }
        for feature in FEATURES
    ]
