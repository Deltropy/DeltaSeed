"""DeltaSeed configuration.

Only the parts a multi-tenant SaaS needs: storage, auth, server, demo, and an
optional LLM block used by the pluggable AI module (disabled by default).
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field, field_validator


def validate_postgres_rls_role(role: str) -> str:
    if role and not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_]{0,62}", role):
        raise ValueError("PostgreSQL RLS role must be a SQL identifier of at most 63 bytes.")
    return role


class StorageConfig(BaseModel):
    backend: Literal["postgres", "sqlite"] = "sqlite"
    postgres_dsn: str = "postgresql://deltaseed:deltaseed@localhost:5432/deltaseed"
    postgres_rls_enabled: bool = False
    postgres_rls_role: str = ""
    sqlite_path: str = "./data/deltaseed.db"
    cas_dir: str = "./data/blobs"

    # Pluggable object store for uploaded files (local disk vs S3-compatible).
    object_store_backend: Literal["local", "rustfs_s3"] = "local"
    s3_endpoint_url: str = "http://127.0.0.1:9000"
    s3_bucket: str = "deltaseed-blobs"
    s3_region: str = "us-east-1"
    s3_access_key: str | None = None
    s3_secret_key: str | None = None
    s3_access_key_env: str = "RUSTFS_ACCESS_KEY"
    s3_secret_key_env: str = "RUSTFS_SECRET_KEY"

    # Pluggable cache & stream event bus (in-memory vs Redis).
    cache_backend: Literal["memory", "redis"] = "memory"
    redis_url: str = "redis://127.0.0.1:6379/0"
    redis_prefix: str = "deltaseed:"

    @field_validator("postgres_rls_role")
    @classmethod
    def _validate_rls_role(cls, value: str) -> str:
        return validate_postgres_rls_role(value)

    def resolved_s3_access_key(self) -> str:
        return self.s3_access_key or os.getenv(self.s3_access_key_env, "")

    def resolved_s3_secret_key(self) -> str:
        return self.s3_secret_key or os.getenv(self.s3_secret_key_env, "")


class AuthConfig(BaseModel):
    enabled: bool = True
    allow_open_signup: bool = True
    default_signup_role: Literal["member", "viewer", "pending"] = "member"
    session_ttl_hours: int = 168  # 7 days


class LLMModelConfig(BaseModel):
    """Optional LLM endpoint. The AI module stays off unless `enabled` is true."""

    enabled: bool = False
    provider: Literal["openai_compat", "vllm", "ollama", "deepseek", "none"] = "openai_compat"
    model: str = "gpt-4o-mini"
    default_model: str = ""
    base_url: str = "https://api.openai.com/v1"
    api_key: str | None = None
    api_key_env: str = "DELTASEED_LLM_API_KEY"
    extra_models: list[str] = Field(default_factory=list)
    timeout_seconds: float = 60.0

    def resolved_api_key(self) -> str:
        return (self.api_key or os.getenv(self.api_key_env, "")).strip()


class IdentityConfig(BaseModel):
    """Sign-in extras beyond email and password.

    Email verification, password reset, OAuth providers and passkeys. Every route
    degrades on its own — password reset answers 404 until SMTP allows it, an OAuth
    provider is only offered once it is configured — so the module is on by default
    and an operator can drop the whole surface with ``DELTASEED_IDENTITY_ENABLED=0``.
    """

    enabled: bool = True


class SsoConfig(BaseModel):
    """Enterprise SSO (OIDC). Off per deployment, configured per workspace.

    ``required_plan`` gates which workspace plan may turn it on; leave it empty to
    offer SSO on every plan.
    """

    enabled: bool = False
    required_plan: str = "enterprise"
    public_base_url: str = ""


class BillingConfig(BaseModel):
    """Stripe subscriptions, off per deployment.

    Checkout and the Billing Portal are the only outbound calls; the signed webhook is
    the only writer of a paid plan, so a workspace's plan always mirrors what Stripe
    says the customer is paying for. ``price_ids`` maps a workspace plan to the Stripe
    price that sells it — the client never sends a price id.
    """

    enabled: bool = False
    secret_key: str | None = None
    secret_key_env: str = "DELTASEED_STRIPE_SECRET_KEY"
    webhook_secret: str | None = None
    webhook_secret_env: str = "DELTASEED_STRIPE_WEBHOOK_SECRET"
    api_base_url: str = "https://api.stripe.com"
    # plan -> Stripe price id, e.g. {"team": "price_123", "enterprise": "price_456"}
    price_ids: dict[str, str] = Field(default_factory=dict)
    free_plan: Literal["personal", "team", "enterprise"] = "personal"
    webhook_tolerance_seconds: int = Field(default=300, ge=30, le=3600)
    timeout_seconds: float = 30.0
    success_path: str = "/settings?billing=success"
    cancel_path: str = "/settings?billing=cancelled"
    portal_return_path: str = "/settings"

    @field_validator("price_ids")
    @classmethod
    def _validate_price_ids(cls, value: dict[str, str]) -> dict[str, str]:
        cleaned: dict[str, str] = {}
        for plan, price in value.items():
            if plan not in {"personal", "team", "enterprise"}:
                raise ValueError(f"Unknown plan in price_ids: {plan}")
            price = price.strip()
            if not re.fullmatch(r"price_[A-Za-z0-9_]{1,120}", price):
                raise ValueError(f"Invalid Stripe price id for plan '{plan}'.")
            cleaned[plan] = price
        return cleaned

    def resolved_secret_key(self) -> str:
        return (self.secret_key or os.getenv(self.secret_key_env, "")).strip()

    def resolved_webhook_secret(self) -> str:
        return (self.webhook_secret or os.getenv(self.webhook_secret_env, "")).strip()

    def price_for_plan(self, plan: str) -> str:
        return self.price_ids.get(plan, "")

    def plan_for_price(self, price_id: str) -> str:
        for plan, price in self.price_ids.items():
            if price == price_id:
                return plan
        return ""


class ModelsConfig(BaseModel):
    llm: LLMModelConfig = Field(default_factory=LLMModelConfig)


class ServerConfig(BaseModel):
    host: str = "127.0.0.1"
    port: int = 8000
    allow_local_provider_urls: bool = True
    admin_token_env: str = "DELTASEED_ADMIN_TOKEN"
    cors_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:4173",
            "http://localhost:8000",
            "http://127.0.0.1:8000",
        ]
    )
    serve_frontend_dist: bool = True

    # Session cookie hardening. `None` means "auto": mark cookies Secure whenever the
    # server is bound to a non-loopback interface, so plain-HTTP local development keeps
    # working while proxied/production deployments get `Secure` by default.
    cookie_secure: bool | None = None
    trusted_proxy_ips: tuple[str, ...] = ()

    # Env var holding the one-time bootstrap token that authorises creating the very first
    # administrator on a network-bound instance. Read from the environment only; the token
    # is never persisted. It stops being accepted as soon as the first user exists.
    bootstrap_token_env: str = "DELTASEED_BOOTSTRAP_TOKEN"

    def resolved_bootstrap_token(self) -> str:
        return os.getenv(self.bootstrap_token_env, "").strip()

    def is_loopback_bound(self) -> bool:
        return self.host.strip() in {"127.0.0.1", "localhost", "::1"}

    def resolved_cookie_secure(self) -> bool:
        if self.cookie_secure is not None:
            return self.cookie_secure
        return not self.is_loopback_bound()

    def resolved_admin_token(self) -> str:
        return os.getenv(self.admin_token_env, "").strip()


class DemoConfig(BaseModel):
    enabled: bool = False
    sandbox_dir: str = ""
    workspace_name: str = "DeltaSeed Live Demo"
    viewer_email: str = "demo@deltaseed.local"
    viewer_name: str = "Demo Visitor"
    reset_interval_hours: int = 6
    max_chat_turns_per_session: int = 30
    max_chat_message_chars: int = 2000
    max_upload_bytes: int = 2 * 1024 * 1024
    rate_limit_rpm: int = 60


class WebhooksConfig(BaseModel):
    """Outbound webhooks, off per deployment and managed per workspace."""

    enabled: bool = False
    allow_local_targets: bool = False
    timeout_seconds: float = Field(default=10.0, ge=1.0, le=60.0)
    max_attempts: int = Field(default=2, ge=1, le=5)


class BrandConfig(BaseModel):
    """Product brand metadata used in API docs, emails, and health output."""

    name: str = "DeltaSeed"
    support_email: str = ""
    public_url: str = ""


class UIConfig(BaseModel):
    """Presentation switches that are safe to expose to the client."""

    login_prism_stage: bool = True


class DeltaSeedConfig(BaseModel):
    storage: StorageConfig = Field(default_factory=StorageConfig)
    ui: UIConfig = Field(default_factory=UIConfig)
    models: ModelsConfig = Field(default_factory=ModelsConfig)
    server: ServerConfig = Field(default_factory=ServerConfig)
    auth: AuthConfig = Field(default_factory=AuthConfig)
    sso: SsoConfig = Field(default_factory=SsoConfig)
    identity: IdentityConfig = Field(default_factory=IdentityConfig)
    billing: BillingConfig = Field(default_factory=BillingConfig)
    webhooks: WebhooksConfig = Field(default_factory=WebhooksConfig)
    brand: BrandConfig = Field(default_factory=BrandConfig)
    demo: DemoConfig = Field(default_factory=DemoConfig)
    agent_example_enabled: bool = False


def _env_truthy(value: str | None) -> bool:
    return (value or "").strip().lower() in {"1", "true", "yes", "on"}


def enforce_demo_config(cfg: DeltaSeedConfig) -> DeltaSeedConfig:
    """Hard-pin the auth and network surface when the public demo mode is enabled."""
    if not cfg.demo.enabled:
        return cfg
    cfg.server.allow_local_provider_urls = False
    cfg.auth.allow_open_signup = False
    cfg.auth.default_signup_role = "viewer"
    cfg.sso.enabled = False
    cfg.billing.enabled = False
    cfg.agent_example_enabled = False
    cfg.webhooks.enabled = False
    return cfg


def _apply_env_overrides(cfg: DeltaSeedConfig) -> DeltaSeedConfig:
    """Apply DELTASEED_* environment variable overrides."""
    if v := os.getenv("DELTASEED_STORAGE_BACKEND"):
        cfg.storage.backend = v  # type: ignore[assignment]
    if v := os.getenv("DELTASEED_POSTGRES_DSN"):
        cfg.storage.postgres_dsn = v
    if v := os.getenv("DELTASEED_SQLITE_PATH"):
        cfg.storage.sqlite_path = v
    if v := os.getenv("DELTASEED_CAS_DIR"):
        cfg.storage.cas_dir = v
    if v := os.getenv("DELTASEED_OBJECT_STORE"):
        cfg.storage.object_store_backend = v  # type: ignore[assignment]
    if v := os.getenv("DELTASEED_S3_ENDPOINT"):
        cfg.storage.s3_endpoint_url = v
    if v := os.getenv("DELTASEED_S3_BUCKET"):
        cfg.storage.s3_bucket = v
    storage_overrides = {
        key: value
        for key in ("postgres_rls_enabled", "postgres_rls_role")
        if (value := os.getenv(f"DELTASEED_{key.upper()}")) or (
            key == "postgres_rls_role" and value == ""
        )
    }
    if storage_overrides:
        cfg.storage = StorageConfig.model_validate(cfg.storage.model_dump() | storage_overrides)
    if v := os.getenv("DELTASEED_CACHE_BACKEND"):
        cfg.storage.cache_backend = v  # type: ignore[assignment]
    if v := os.getenv("DELTASEED_REDIS_URL"):
        cfg.storage.redis_url = v

    if v := os.getenv("DELTASEED_HOST"):
        cfg.server.host = v
    if v := os.getenv("DELTASEED_PORT"):
        cfg.server.port = int(v)
    if (v := os.getenv("DELTASEED_TRUSTED_PROXY_IPS")) is not None:
        cfg.server.trusted_proxy_ips = tuple(ip.strip() for ip in v.split(",") if ip.strip())
    if v := os.getenv("DELTASEED_COOKIE_SECURE"):
        cfg.server.cookie_secure = _env_truthy(v)
    if (v := os.getenv("DELTASEED_ALLOW_OPEN_SIGNUP")) is not None and v.strip() != "":
        cfg.auth.allow_open_signup = _env_truthy(v)
    if v := os.getenv("DELTASEED_SESSION_TTL_HOURS"):
        cfg.auth.session_ttl_hours = int(v)

    # Optional enterprise SSO module.
    if (v := os.getenv("DELTASEED_SSO_ENABLED")) is not None and v.strip() != "":
        cfg.sso.enabled = _env_truthy(v)
    if (v := os.getenv("DELTASEED_SSO_REQUIRED_PLAN")) is not None:
        cfg.sso.required_plan = v.strip()
    if v := os.getenv("DELTASEED_PUBLIC_BASE_URL"):
        cfg.sso.public_base_url = v.strip().rstrip("/")

    # Sign-in extras (email verification, password reset, OAuth, passkeys).
    if (v := os.getenv("DELTASEED_IDENTITY_ENABLED")) is not None and v.strip() != "":
        cfg.identity.enabled = _env_truthy(v)

    if (v := os.getenv("DELTASEED_AGENT_EXAMPLE_ENABLED")) is not None and v.strip() != "":
        cfg.agent_example_enabled = _env_truthy(v)

    # Optional AI module.
    if (v := os.getenv("DELTASEED_AI_ENABLED")) is not None and v.strip() != "":
        cfg.models.llm.enabled = _env_truthy(v)
    if v := os.getenv("DELTASEED_LLM_PROVIDER"):
        cfg.models.llm.provider = v  # type: ignore[assignment]
    if v := os.getenv("DELTASEED_LLM_MODEL"):
        cfg.models.llm.model = v
    if v := os.getenv("DELTASEED_LLM_BASE_URL"):
        cfg.models.llm.base_url = v
    if (v := os.getenv("DELTASEED_ALLOW_LOCAL_PROVIDER_URLS")) is not None and v.strip() != "":
        cfg.server.allow_local_provider_urls = _env_truthy(v)

    # Optional Stripe billing module. The keys themselves are read from the environment
    # by BillingConfig.resolved_*; only the switches and the price map live here.
    if (v := os.getenv("DELTASEED_BILLING_ENABLED")) is not None and v.strip() != "":
        cfg.billing.enabled = _env_truthy(v)
    if v := os.getenv("DELTASEED_STRIPE_API_BASE_URL"):
        cfg.billing.api_base_url = v.strip().rstrip("/")
    if v := os.getenv("DELTASEED_BILLING_FREE_PLAN"):
        cfg.billing.free_plan = v  # type: ignore[assignment]
    if (v := os.getenv("DELTASEED_STRIPE_PRICES")) is not None:
        prices = {}
        for item in v.split(","):
            plan, _, price = item.partition("=")
            if plan.strip():
                prices[plan.strip()] = price.strip()
        cfg.billing = BillingConfig.model_validate(
            cfg.billing.model_dump() | {"price_ids": prices}
        )

    # Optional outbound webhooks module.
    if (v := os.getenv("DELTASEED_WEBHOOKS_ENABLED")) is not None and v.strip() != "":
        cfg.webhooks.enabled = _env_truthy(v)
    if (v := os.getenv("DELTASEED_WEBHOOKS_ALLOW_LOCAL")) is not None and v.strip() != "":
        cfg.webhooks.allow_local_targets = _env_truthy(v)

    # White-label brand overrides.
    if v := os.getenv("DELTASEED_BRAND_NAME"):
        cfg.brand.name = v.strip()
    if v := os.getenv("DELTASEED_BRAND_SUPPORT_EMAIL"):
        cfg.brand.support_email = v.strip()
    if v := os.getenv("DELTASEED_BRAND_PUBLIC_URL"):
        cfg.brand.public_url = v.strip().rstrip("/")

    if (v := os.getenv("DELTASEED_DEMO_MODE")) is not None and v.strip() != "":
        cfg.demo.enabled = _env_truthy(v)
    if v := os.getenv("DELTASEED_DEMO_SANDBOX_DIR"):
        cfg.demo.sandbox_dir = v
    return cfg


def load_config(
    config_path: str | Path | None = None, *, apply_demo_lockdown: bool = True
) -> DeltaSeedConfig:
    """Load DeltaSeedConfig from YAML if present, then apply env overrides.

    Defaults to SQLite and no LLM credentials so a fresh clone starts cleanly.
    """
    explicit = config_path or os.getenv("DELTASEED_CONFIG")
    candidates: list[Path] = [Path(explicit)] if explicit else [Path("deltaseed.yaml")]

    raw: dict = {}
    for path in candidates:
        if path.exists():
            with path.open("r", encoding="utf-8") as f:
                raw = yaml.safe_load(f) or {}
            break

    cfg = DeltaSeedConfig.model_validate(raw)
    cfg = _apply_env_overrides(cfg)
    return enforce_demo_config(cfg) if apply_demo_lockdown else cfg
