from datetime import datetime, timezone

from fastapi.testclient import TestClient

from admin.app_test_wiring import build_test_app
from admin.auth import get_current_user
from admin.providers import get_provider


def test_sync_accepts_authenticated_batch_and_records_are_listable(client, fake_provider):
    response = client.post(
        "/api/v1/sync",
        json={
            "records": [
                {
                    "species": "kikar",
                    "confidence": 95.5,
                    "latitude": 31.5204,
                    "longitude": 74.3587,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "device_id": "flutter-device-1",
                }
            ]
        },
    )

    assert response.status_code == 200
    assert response.json() == {"accepted": 1}
    records, total = fake_provider.list_records(page_size=10)
    assert total == 4
    assert any(record["device_id"] == "flutter-device-1" for record in records)


def test_sync_rejects_invalid_coordinates(client):
    response = client.post(
        "/api/v1/sync",
        json={
            "records": [
                {
                    "species": "kikar",
                    "confidence": 95.5,
                    "latitude": 91,
                    "longitude": 74.3587,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                }
            ]
        },
    )

    assert response.status_code == 422


def test_sync_requires_a_bearer_token(fake_provider):
    app = build_test_app()
    app.dependency_overrides[get_provider] = lambda: fake_provider

    response = TestClient(app).post("/api/v1/sync", json={"records": []})

    assert response.status_code == 401
