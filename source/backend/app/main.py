from __future__ import annotations

import logging
from pathlib import Path

from fastapi import FastAPI, HTTPException
from starlette.datastructures import MutableHeaders
from starlette.responses import Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.config import Settings
from app.db import current_settings, get_connection, init_db
from app.routers.backup import router as backup_router
from app.routers.cards import facets_router, router as cards_router
from app.routers.health import router as health_router
from app.routers.links import router as links_router
from app.routers.media import router as media_router
from app.services.media_service import cleanup_stale_unattached_media, unlink_media_files

logger = logging.getLogger(__name__)

ALLOWED_METHODS = "GET, POST, PATCH, DELETE, OPTIONS"
ALLOWED_HEADERS = "Content-Type, Accept"


def _origin_allowed(origin: str) -> bool:
    import re

    settings = Settings()
    if origin in settings.cors_origin_list:
        return True
    if settings.cors_origin_regex and re.fullmatch(settings.cors_origin_regex, origin):
        return True
    # No exact origins configured: accept any localhost / loopback dev origin? No - keep strict.
    return False


class DynamicCORSMiddleware:
    """CORS that reads Settings (CORS_ORIGINS / CORS_ORIGIN_REGEX) on every request."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
        origin = headers.get("origin")
        if origin is None:
            await self.app(scope, receive, send)
            return
        allowed = _origin_allowed(origin)
        if scope["method"] == "OPTIONS" and "access-control-request-method" in headers:
            response = Response(status_code=200 if allowed else 400)
            if allowed:
                response.headers["access-control-allow-origin"] = origin
                response.headers["access-control-allow-methods"] = ALLOWED_METHODS
                response.headers["access-control-allow-headers"] = ALLOWED_HEADERS
                response.headers["vary"] = "Origin"
            await response(scope, receive, send)
            return

        async def send_wrapper(message: Message) -> None:
            if allowed and message["type"] == "http.response.start":
                mutable = MutableHeaders(scope=message)
                mutable["access-control-allow-origin"] = origin
                mutable.add_vary_header("Origin")
            await send(message)

        await self.app(scope, receive, send_wrapper)


FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"


def _startup(app: FastAPI) -> None:
    settings = current_settings()
    settings.ensure_data_dirs()
    app.state.settings = settings
    init_db(settings)
    try:
        with get_connection(settings) as conn:
            stale = cleanup_stale_unattached_media(conn, settings)
            conn.commit()
        unlink_media_files(settings, stale)
    except Exception:  # never block startup on cleanup problems
        logger.exception("stale media cleanup failed")


def create_app() -> FastAPI:
    settings = Settings()
    app = FastAPI(title="Library Cards API")

    app.add_middleware(DynamicCORSMiddleware)

    app.include_router(health_router)
    app.include_router(cards_router)
    app.include_router(facets_router)
    app.include_router(links_router)
    app.include_router(media_router)
    app.include_router(backup_router)

    @app.on_event("startup")
    def on_startup() -> None:
        _startup(app)

    if FRONTEND_DIST.is_dir():
        assets = FRONTEND_DIST / "assets"
        if assets.is_dir():
            app.mount("/assets", StaticFiles(directory=assets), name="assets")

        @app.get("/{full_path:path}", include_in_schema=False)
        def spa(full_path: str):
            if full_path.startswith(("api/", "media/")):
                raise HTTPException(status_code=404, detail="not_found")
            candidate = FRONTEND_DIST / full_path
            if full_path and candidate.is_file():
                return FileResponse(candidate)
            return FileResponse(FRONTEND_DIST / "index.html")

    return app


app = create_app()
