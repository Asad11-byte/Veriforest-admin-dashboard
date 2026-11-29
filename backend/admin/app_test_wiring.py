"""Test-only helper. Not used in production — app.py mounts admin_router
directly. Building a fresh FastAPI() per test avoids dependency_overrides
from one test leaking into the next."""
from fastapi import FastAPI

from .router import admin_router


def build_test_app() -> FastAPI:
    app = FastAPI()
    app.include_router(admin_router, prefix="/api/v1/admin")
    return app
