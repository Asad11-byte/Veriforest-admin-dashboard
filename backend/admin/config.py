"""
Admin module configuration.

All settings are read from environment variables so this module can be
mounted into the existing FastAPI app without hardcoding secrets.
"""
import os


class AdminSettings:
    SUPABASE_URL: str = os.getenv("SUPABASE_URL", "")
    SUPABASE_SERVICE_ROLE_KEY: str = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")
    SUPABASE_JWT_SECRET: str = os.getenv("SUPABASE_JWT_SECRET", "")

    # Table names (override if your schema differs)
    RECORDS_TABLE: str = os.getenv("ADMIN_RECORDS_TABLE", "sapling_records")
    ADMINS_TABLE: str = os.getenv("ADMIN_ADMINS_TABLE", "admins")

    # When true, the admin module uses an in-memory fake Supabase client
    # instead of a real network call. Used for local dev / unit tests.
    USE_FAKE_PROVIDER: bool = os.getenv("ADMIN_USE_FAKE_PROVIDER", "false").lower() == "true"
    REQUIRE_PROVISIONED_DEVICES: bool = (
        os.getenv("ADMIN_REQUIRE_PROVISIONED_DEVICES", "false").lower() == "true"
    )
    MOBILE_DEVICES_TABLE: str = os.getenv("ADMIN_MOBILE_DEVICES_TABLE", "mobile_devices")
    MOBILE_SETTINGS_TABLE: str = os.getenv(
        "ADMIN_MOBILE_SETTINGS_TABLE", "mobile_settings_versions"
    )
    SYNC_MEDIA_BUCKET: str = os.getenv("ADMIN_SYNC_MEDIA_BUCKET", "sync-media")
    SYNC_MIN_CONFIDENCE: float = float(os.getenv("ADMIN_SYNC_MIN_CONFIDENCE", "70"))
    SYNC_MAX_FUTURE_SKEW_SECONDS: int = int(
        os.getenv("ADMIN_SYNC_MAX_FUTURE_SKEW_SECONDS", "300")
    )
    SPATIAL_MATCH_RADIUS_M: float = float(os.getenv("ADMIN_SPATIAL_MATCH_RADIUS_M", "50"))


settings = AdminSettings()
