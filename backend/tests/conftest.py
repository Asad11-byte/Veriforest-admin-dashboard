import os
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("ADMIN_USE_FAKE_PROVIDER", "true")

from admin.app_test_wiring import build_test_app  # noqa: E402
from admin.auth import CurrentUser, get_current_user, require_admin  # noqa: E402
from admin.providers import FakeRecordsProvider, get_provider  # noqa: E402


@pytest.fixture
def fake_provider() -> FakeRecordsProvider:
    provider = FakeRecordsProvider()
    now = datetime.now(timezone.utc)
    provider.seed(
        [
            {
                "species": "kikar",
                "confidence": 91.5,
                "latitude": 32.5742,
                "longitude": 73.4923,
                "timestamp": now - timedelta(days=1),
                "device_id": "dev-1",
                "flagged": False,
            },
            {
                "species": "mango",
                "confidence": 88.0,
                "latitude": 32.5750,
                "longitude": 73.4930,
                "timestamp": now - timedelta(days=2),
                "device_id": "dev-1",
                "flagged": False,
            },
            {
                "species": "other",
                "confidence": 55.0,
                "latitude": 32.5760,
                "longitude": 73.4940,
                "timestamp": now - timedelta(days=3),
                "device_id": "dev-2",
                "flagged": True,
                "flag_reason": "low_confidence",
            },
        ]
    )
    return provider


@pytest.fixture
def client(fake_provider: FakeRecordsProvider) -> TestClient:
    app = build_test_app()

    app.dependency_overrides[get_provider] = lambda: fake_provider
    app.dependency_overrides[get_current_user] = lambda: CurrentUser(
        user_id="test-admin-uid", email="admin@example.com"
    )
    app.dependency_overrides[require_admin] = lambda: CurrentUser(
        user_id="test-admin-uid", email="admin@example.com"
    )

    return TestClient(app)


@pytest.fixture
def client_non_admin(fake_provider: FakeRecordsProvider) -> TestClient:
    """Authenticated as a real user, but not present in the admins table —
    exercises the 403 path."""
    from fastapi import HTTPException, status

    app = build_test_app()
    app.dependency_overrides[get_provider] = lambda: fake_provider
    app.dependency_overrides[get_current_user] = lambda: CurrentUser(
        user_id="some-other-uid", email="notadmin@example.com"
    )

    def _forbidden():
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="not admin")

    app.dependency_overrides[require_admin] = _forbidden
    return TestClient(app)
