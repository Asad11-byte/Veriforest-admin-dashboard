import os

os.environ["SUPABASE_JWT_SECRET"] = "test-secret"

import jwt  # noqa: E402
import pytest  # noqa: E402
from fastapi import HTTPException  # noqa: E402

from admin.auth import decode_token  # noqa: E402
from admin.config import settings  # noqa: E402

settings.SUPABASE_JWT_SECRET = "test-secret"


def _make_token(**overrides):
    payload = {"sub": "user-123", "email": "someone@example.com", "aud": "authenticated"}
    payload.update(overrides)
    return jwt.encode(payload, "test-secret", algorithm="HS256")


def test_decode_valid_token():
    token = _make_token()
    user = decode_token(token)
    assert user.user_id == "user-123"
    assert user.email == "someone@example.com"


def test_decode_rejects_bad_signature():
    bad_token = jwt.encode(
        {"sub": "user-123", "aud": "authenticated"}, "wrong-secret", algorithm="HS256"
    )
    with pytest.raises(HTTPException) as exc_info:
        decode_token(bad_token)
    assert exc_info.value.status_code == 401


def test_decode_rejects_missing_subject():
    token = jwt.encode({"aud": "authenticated"}, "test-secret", algorithm="HS256")
    with pytest.raises(HTTPException) as exc_info:
        decode_token(token)
    assert exc_info.value.status_code == 401
