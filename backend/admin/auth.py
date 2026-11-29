"""
Auth dependencies for the admin router.

Verifies Supabase-issued JWTs using Supabase's public JWKS endpoint.
Supports asymmetric Supabase signing keys such as ES256/RS256, then
checks the authenticated user against the `admins` table via the
active provider.

Both authentication and authorization are dependency functions so
tests can override either one independently.
"""

from functools import lru_cache
from typing import Optional

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from .config import settings
from .providers import RecordsProvider, get_provider


bearer_scheme = HTTPBearer(auto_error=False)

# Supabase projects may use a legacy symmetric JWT secret or asymmetric
# signing keys. RS256 is also supported if a project changes algorithms.
SUPPORTED_ALGORITHMS = ["ES256", "RS256"]
SYMMETRIC_ALGORITHM = "HS256"
SUPABASE_AUDIENCE = "authenticated"


class CurrentUser(BaseModel):
    user_id: str
    email: Optional[str] = None


def _get_supabase_issuer() -> str:
    """
    Build the Supabase JWT issuer from SUPABASE_URL.

    Example:
        SUPABASE_URL=https://abcdefgh.supabase.co

    becomes:
        https://abcdefgh.supabase.co/auth/v1
    """
    supabase_url = getattr(settings, "SUPABASE_URL", None)

    if not supabase_url:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="SUPABASE_URL is not configured on the server.",
        )

    base_url = str(supabase_url).rstrip("/")

    # Avoid duplicating /auth/v1 if the configured URL already contains it.
    if base_url.endswith("/auth/v1"):
        return base_url

    return f"{base_url}/auth/v1"


@lru_cache(maxsize=1)
def _get_jwks_client() -> jwt.PyJWKClient:
    """
    Create and cache the Supabase JWKS client.

    PyJWKClient fetches the public keys from Supabase and selects the
    correct key using the JWT's `kid` header.
    """
    issuer = _get_supabase_issuer()
    jwks_url = f"{issuer}/.well-known/jwks.json"

    return jwt.PyJWKClient(jwks_url)


def decode_token(token: str) -> CurrentUser:
    """
    Verify a Supabase access token and return the authenticated user.
    """
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing bearer token.",
        )

    try:
        algorithm = jwt.get_unverified_header(token).get("alg")
        if algorithm == SYMMETRIC_ALGORITHM:
            if not settings.SUPABASE_JWT_SECRET:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="SUPABASE_JWT_SECRET is not configured on the server.",
                )
            payload = jwt.decode(
                token,
                settings.SUPABASE_JWT_SECRET,
                algorithms=[SYMMETRIC_ALGORITHM],
                audience=SUPABASE_AUDIENCE,
            )
        elif algorithm in SUPPORTED_ALGORITHMS:
            signing_key = _get_jwks_client().get_signing_key_from_jwt(token)
            payload = jwt.decode(
                token,
                signing_key.key,
                algorithms=SUPPORTED_ALGORITHMS,
                audience=SUPABASE_AUDIENCE,
                issuer=_get_supabase_issuer(),
            )
        else:
            raise jwt.InvalidAlgorithmError("Unsupported JWT signing algorithm.")

    except jwt.PyJWKClientError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unable to verify token signing key.",
        ) from exc

    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token.",
        ) from exc

    user_id = payload.get("sub")
    email = payload.get("email")

    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token missing subject claim.",
        )

    return CurrentUser(
        user_id=user_id,
        email=email,
    )


def get_current_user(
    creds: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
) -> CurrentUser:
    if creds is None or not creds.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing bearer token.",
        )

    return decode_token(creds.credentials)


def require_admin(
    user: CurrentUser = Depends(get_current_user),
    provider: RecordsProvider = Depends(get_provider),
) -> CurrentUser:
    if not provider.is_admin(user.user_id, user.email):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account is not an admin.",
        )

    return user