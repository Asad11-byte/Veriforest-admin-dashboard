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


settings = AdminSettings()
