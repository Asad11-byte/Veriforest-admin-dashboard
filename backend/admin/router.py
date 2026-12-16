"""
Mount this in your existing main.py:

    from admin.router import admin_router
    app.include_router(admin_router, prefix="/api/v1/admin", tags=["admin"])

The mobile sync route is mounted separately at /api/v1/sync.
"""
from fastapi import APIRouter

from . import auth_routes, export, mobile_routes, records, spatial_routes, stats, sync_routes

admin_router = APIRouter()
admin_router.include_router(auth_routes.router)
admin_router.include_router(mobile_routes.admin_mobile_router)
admin_router.include_router(spatial_routes.router)
admin_router.include_router(sync_routes.admin_sync_router)
admin_router.include_router(records.router)
admin_router.include_router(stats.router)
admin_router.include_router(export.router)
