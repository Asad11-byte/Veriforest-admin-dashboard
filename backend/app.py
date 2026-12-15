"""
Standalone entrypoint for local development and testing of the admin
module in isolation. In production, mount admin_router into your
existing main.py instead of running this file — see admin/router.py.
"""
from dotenv import load_dotenv

load_dotenv()  # must run before admin.config reads os.getenv(...)

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from admin.router import admin_router
from admin.mobile_routes import mobile_router
from admin.sync_routes import router as sync_router

app = FastAPI(title="Sapling Verification — Admin API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # tighten to the admin-web origin in production
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(admin_router, prefix="/api/v1/admin", tags=["admin"])
app.include_router(sync_router, prefix="/api/v1/sync", tags=["sync"])
app.include_router(mobile_router, prefix="/api/v1/mobile", tags=["mobile"])


@app.get("/health")
def health():
    return {"status": "ok"}