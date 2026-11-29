"""
POST /login — exchanges email/password for a Supabase-issued JWT via
Supabase Auth's REST API, rather than reimplementing password auth.
Requires the admin's email to already exist in Supabase Auth *and* in
the `admins` table (see migrations.sql).
"""
import httpx
from fastapi import APIRouter, HTTPException, status

from .config import settings
from .providers import get_provider
from .schemas import LoginRequest, LoginResponse

router = APIRouter()


@router.post("/login", response_model=LoginResponse)
def login(body: LoginRequest) -> LoginResponse:
    if not settings.SUPABASE_URL:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="SUPABASE_URL is not configured on the server.",
        )

    url = f"{settings.SUPABASE_URL}/auth/v1/token?grant_type=password"
    headers = {"apikey": settings.SUPABASE_SERVICE_ROLE_KEY}
    resp = httpx.post(
        url, headers=headers, json={"email": body.email, "password": body.password}, timeout=10
    )
    if resp.status_code != 200:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials.")

    data = resp.json()
    access_token = data.get("access_token")
    user = data.get("user", {})
    user_id = user.get("id")

    provider = get_provider()
    if not user_id or not provider.is_admin(user_id, user.get("email")):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account is not an admin.",
        )

    return LoginResponse(access_token=access_token, expires_in=data.get("expires_in"))
