"""FastAPI application entry point for DeltaSeed."""

from __future__ import annotations

from collections.abc import Iterable
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from deltaseed import __version__
from deltaseed.config import DeltaSeedConfig, load_config
from deltaseed.features import Feature, mount_features
from deltaseed.interfaces.container_startup import configure_container_startup
from deltaseed.interfaces.deps import RequestAccess
from deltaseed.interfaces.request_tenant import RequestTenantMiddleware
from deltaseed.interfaces.routers import (
    api_keys,
    audit,
    auth,
    blobs,
    jobs,
    settings,
    system,
    team,
    usage,
)
from deltaseed.service import DeltaSeedService


def resolve_frontend_dist() -> Path | None:
    """Locate the built SPA next to the working directory, the repo, or the package."""
    package_root = Path(__file__).resolve().parents[1]
    repo_root = Path(__file__).resolve().parents[3]
    for candidate in (
        Path("frontend/dist"),
        repo_root / "frontend" / "dist",
        package_root / "static",
    ):
        path = candidate.resolve()
        if (path / "index.html").is_file():
            return path
    return None


def create_app(
    service: DeltaSeedService | None = None,
    *,
    config: DeltaSeedConfig | None = None,
    extra_features: Iterable[Feature] = (),
) -> FastAPI:
    svc = service if service is not None else DeltaSeedService(config)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        await svc.start()
        try:
            yield
        finally:
            await svc.stop()

    app = FastAPI(
        title=f"{svc.cfg.brand.name} API",
        version=__version__,
        description="Agent-oriented full-stack low-code framework for SaaS platforms: accounts, workspaces, API keys and usage.",
        lifespan=lifespan,
    )
    app.state.service = svc

    app.add_middleware(RequestTenantMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=svc.cfg.server.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    access = RequestAccess(svc)
    app.include_router(system.create_router(svc, access))
    app.include_router(auth.create_router(svc, access))
    app.include_router(team.create_router(svc, access))
    app.include_router(settings.create_router(svc, access))
    app.include_router(api_keys.create_router(svc, access))
    app.include_router(usage.create_router(svc, access))
    app.include_router(blobs.create_router(svc, access))
    app.include_router(audit.create_router(svc, access))
    app.include_router(jobs.create_router(svc, access))

    # Optional and product-specific modules advertise themselves through the feature
    # registry, so enabling or attaching one needs no edits to the core router table.
    app.state.features = mount_features(app, svc, access, extra_features=extra_features)

    dist_dir = resolve_frontend_dist()
    if svc.cfg.server.serve_frontend_dist and dist_dir is not None:
        _reserved = ("api", "blobs", "docs", "redoc", "openapi.json")

        @app.exception_handler(StarletteHTTPException)
        async def spa_http_exception_handler(request: Request, exc: StarletteHTTPException):
            # Handled as a 404 fallback (not a catch-all route) so API routing keeps
            # exact 404 / 405 / trailing-slash semantics.
            if exc.status_code == 404 and request.method == "GET" and exc.detail == "Not Found":
                rel_path = request.url.path.lstrip("/")
                first_seg = rel_path.split("/", 1)[0]
                if first_seg not in _reserved:
                    if rel_path:
                        candidate = (dist_dir / rel_path).resolve()
                        if candidate.is_file() and candidate.is_relative_to(dist_dir):
                            return FileResponse(candidate)
                        if "." in Path(rel_path).name:
                            return JSONResponse(status_code=404, content={"detail": "Not Found"})
                    accept = request.headers.get("accept", "")
                    if "text/html" in accept or "*/*" in accept or not accept:
                        return FileResponse(
                            dist_dir / "index.html", headers={"Cache-Control": "no-cache"}
                        )
            return JSONResponse(
                status_code=exc.status_code,
                content={"detail": exc.detail},
                headers=exc.headers,
            )

    return app


app = create_app()


def main() -> None:
    cfg = load_config()
    configure_container_startup(cfg)
    uvicorn.run(
        create_app(config=cfg),
        host=cfg.server.host,
        port=cfg.server.port,
        reload=False,
        proxy_headers=False,
    )


if __name__ == "__main__":
    main()
