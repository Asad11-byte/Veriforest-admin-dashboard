"""Test-only helper. Not used in production — app.py mounts admin_router
directly. Building a fresh FastAPI() per test avoids dependency_overrides
from one test leaking into the next."""
from fastapi import FastAPI

from .router import admin_router
from .mobile_routes import mobile_router
from .sync_routes import router as sync_router


def build_test_app() -> FastAPI:
    app = FastAPI()
    app.include_router(admin_router, prefix="/api/v1/admin")
    app.include_router(sync_router, prefix="/api/v1/sync")
    app.include_router(mobile_router, prefix="/api/v1/mobile")
    return app
