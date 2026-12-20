"""Deployment & developer readiness checker (`deltaseed-doctor`).

Verifies configuration, storage connectivity, feature flags, and frontend bundle
availability. Pass ``--json`` for machine-readable output suited to AI agents and CI.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import json
import sys
from typing import Any

from deltaseed import __version__
from deltaseed.config import DeltaSeedConfig, load_config
from deltaseed.features.registry import describe_features
from deltaseed.interfaces.api import resolve_frontend_dist
from deltaseed.storage.factory import create_storage


async def run_doctor(cfg: DeltaSeedConfig | None = None) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []
    ok = True

    # 1. Python runtime
    py_ok = sys.version_info >= (3, 11)
    checks.append(
        {
            "name": "python",
            "status": "ok" if py_ok else "error",
            "detail": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
        }
    )
    ok = ok and py_ok

    # 2. Configuration
    try:
        resolved_cfg = cfg or load_config()
        checks.append(
            {
                "name": "config",
                "status": "ok",
                "detail": (
                    f"brand={resolved_cfg.brand.name}, "
                    f"storage={resolved_cfg.storage.backend}, "
                    f"cache={resolved_cfg.storage.cache_backend}"
                ),
            }
        )
    except Exception as exc:
        checks.append({"name": "config", "status": "error", "detail": str(exc)})
        return {"ok": False, "version": __version__, "checks": checks}

    # 3. Storage connectivity
    storage = create_storage(resolved_cfg.storage)
    try:
        await storage.init()
        checks.append(
            {
                "name": "storage",
                "status": "ok",
                "detail": f"{resolved_cfg.storage.backend} reachable",
            }
        )
    except Exception as exc:
        ok = False
        checks.append({"name": "storage", "status": "error", "detail": str(exc)})
    finally:
        with contextlib.suppress(Exception):
            await storage.close()

    # 4. Feature flags & common misconfigurations
    features = describe_features(resolved_cfg)
    enabled_keys = [f["key"] for f in features if f["enabled"]]
    warnings: list[str] = []
    if resolved_cfg.billing.enabled and "billing" not in enabled_keys:
        warnings.append("billing enabled but Stripe secret/webhook keys are missing")
    if resolved_cfg.sso.enabled and not resolved_cfg.sso.public_base_url:
        warnings.append("sso enabled without DELTASEED_PUBLIC_BASE_URL")
    checks.append(
        {
            "name": "features",
            "status": "warn" if warnings else "ok",
            "detail": ", ".join(enabled_keys) or "core-only",
            "warnings": warnings,
        }
    )

    # 5. Built SPA bundle (optional in dev, expected in production)
    dist = resolve_frontend_dist()
    checks.append(
        {
            "name": "frontend_dist",
            "status": "ok" if dist is not None else "warn",
            "detail": str(dist) if dist is not None else "frontend/dist not built (run pnpm build)",
        }
    )

    return {
        "ok": ok,
        "version": __version__,
        "brand": resolved_cfg.brand.name,
        "enabled_features": enabled_keys,
        "checks": checks,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify DeltaSeed environment and readiness.")
    parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON output.")
    args = parser.parse_args(argv)

    report = asyncio.run(run_doctor())
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(f"DeltaSeed Doctor v{report['version']} ({report.get('brand', 'DeltaSeed')})")
        for item in report["checks"]:
            icon = {"ok": "OK", "warn": "WARN", "error": "ERR"}[item["status"]]
            print(f"  [{icon:4}] {item['name']}: {item['detail']}")
            for warn in item.get("warnings") or []:
                print(f"         warning: {warn}")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
