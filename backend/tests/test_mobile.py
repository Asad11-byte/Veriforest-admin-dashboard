import base64
import json
import uuid
from datetime import datetime, timezone

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
import pytest

from admin.app_test_wiring import build_test_app
from admin.auth import CurrentUser, get_current_user
from admin.config import settings
from admin.providers import get_provider
from admin.sync_routes import SyncRecord


def test_mobile_settings_reject_invalid_values_without_replacing_last_good(client):
    valid = {
        "app_config": {
            "minimum_supported_version": "1.2.0",
            "android_update_url": "https://example.test/download",
            "camera": {"jpeg_quality": 85, "max_width": 1920, "max_height": 1080},
            "inspection": {
                "min_confidence": 70,
                "gps_required": True,
                "max_gps_accuracy_m": 75,
                "compass_enabled": True,
            },
        },
        "cache_policy": {
            "storage_quota_bytes": 1073741824,
            "verified_record_retention_days": 180,
            "purge_schedule": "weekly",
            "encryption_policy": "sqlcipher-aes-gcm-v1",
        },
    }
    saved = client.put("/api/v1/admin/mobile-settings", json=valid)
    assert saved.status_code == 200
    assert saved.json()["revision"] == 1

    invalid = {
        **valid,
        "app_config": {**valid["app_config"], "camera": {"jpeg_quality": 101}},
    }
    rejected = client.put("/api/v1/admin/mobile-settings", json=invalid)
    assert rejected.status_code == 422
    changed_encryption = {
        **valid,
        "cache_policy": {**valid["cache_policy"], "encryption_policy": "aes-cbc"},
    }
    assert client.put(
        "/api/v1/admin/mobile-settings", json=changed_encryption
    ).status_code == 422
    current = client.get("/api/v1/admin/mobile-settings")
    assert current.json()["revision"] == 1
    assert current.json()["app_config"]["camera"]["jpeg_quality"] == 85
    assert len(client.get("/api/v1/admin/mobile-settings/history").json()) == 1


def test_mobile_config_returns_canonical_default(client):
    response = client.get("/api/v1/mobile/config")
    assert response.status_code == 200
    assert response.json() == {
        "schema_version": 1,
        "revision": 1,
        "app": {
            "minimum_version": "0.0.0",
            "android_update_url": None,
        },
        "camera": {
            "jpeg_quality": 90,
            "max_width": 1920,
            "max_height": 1080,
        },
        "field": {
            "min_confidence": 70.0,
            "max_gps_accuracy_m": 50.0,
            "require_gps": True,
            "require_compass": True,
        },
        "cache": {
            "storage_quota_bytes": 2147483648,
            "retention_days": 0,
            "purge_schedule": "manual",
            "encryption": "sqlcipher-aes-gcm-v1",
        },
    }


def test_mobile_config_maps_published_legacy_settings(client):
    published = client.put(
        "/api/v1/admin/mobile-settings",
        json={
            "app_config": {
                "minimum_supported_version": "1.2.3",
                "android_update_url": "https://example.test/download",
                "camera": {
                    "jpeg_quality": 88,
                    "max_width": 1920,
                    "max_height": 1080,
                },
                "inspection": {
                    "min_confidence": 82,
                    "gps_required": True,
                    "max_gps_accuracy_m": 50,
                    "compass_enabled": False,
                },
            },
            "cache_policy": {
                "storage_quota_bytes": 536870912,
                "verified_record_retention_days": 30,
                "purge_schedule": "daily",
                "encryption_policy": "sqlcipher-aes-gcm-v1",
            },
        },
    )
    assert published.status_code == 200

    response = client.get("/api/v1/mobile/config")
    assert response.status_code == 200
    assert response.json() == {
        "schema_version": 1,
        "revision": 1,
        "app": {
            "minimum_version": "1.2.3",
            "android_update_url": "https://example.test/download",
        },
        "camera": {
            "jpeg_quality": 88,
            "max_width": 1920,
            "max_height": 1080,
        },
        "field": {
            "min_confidence": 82,
            "max_gps_accuracy_m": 50,
            "require_gps": True,
            "require_compass": False,
        },
        "cache": {
            "storage_quota_bytes": 536870912,
            "retention_days": 30,
            "purge_schedule": "daily",
            "encryption": "sqlcipher-aes-gcm-v1",
        },
    }


def test_mobile_settings_reject_gps_false(client):
    response = client.put(
        "/api/v1/admin/mobile-settings",
        json={
            "app_config": {
                "inspection": {"gps_required": False},
            },
            "cache_policy": {},
        },
    )
    assert response.status_code == 422


def test_mobile_config_rejects_incompatible_gps_with_field_detail(
    fake_provider,
):
    fake_provider._mobile_settings_history.append(
        {
            "revision": 1,
            "app_config": {
                "minimum_supported_version": "0.0.0",
                "camera": {
                    "jpeg_quality": 90,
                    "max_width": 1920,
                    "max_height": 1080,
                },
                "inspection": {
                    "min_confidence": 70,
                    "gps_required": False,
                    "max_gps_accuracy_m": 50,
                    "compass_enabled": True,
                },
            },
            "cache_policy": {
                "storage_quota_bytes": 2147483648,
                "verified_record_retention_days": 0,
                "purge_schedule": "manual",
                "encryption_policy": "sqlcipher-aes-gcm-v1",
            },
            "updated_at": None,
            "updated_by": None,
        }
    )
    app = build_test_app()
    app.dependency_overrides[get_provider] = lambda: fake_provider
    app.dependency_overrides[get_current_user] = lambda: CurrentUser(
        user_id="test-user", email="user@example.com"
    )
    response = TestClient(app).get("/api/v1/mobile/config")

    assert response.status_code == 409
    assert "app_config.inspection.gps_required" in response.json()["detail"]
    assert "must be true" in response.json()["detail"]


@pytest.mark.parametrize(
    "version,url",
    [
        ("1.2", "https://example.test/download"),
        ("1.2.3-beta", "https://example.test/download"),
        ("1.2.3", "http://example.test/download"),
        ("1.2.3", None),
    ],
)
def test_app_version_policy_requires_exact_version_and_https_update_url(
    client, version, url
):
    response = client.put(
        "/api/v1/admin/mobile-settings",
        json={
            "app_config": {
                "minimum_supported_version": version,
                "android_update_url": url,
            },
            "cache_policy": {},
        },
    )
    assert response.status_code == 422


def test_mobile_config_requires_authentication(fake_provider):
    app = build_test_app()
    app.dependency_overrides[get_provider] = lambda: fake_provider
    response = TestClient(app).get("/api/v1/mobile/config")
    assert response.status_code == 401
    assert response.headers["content-type"].startswith("application/json")


def test_non_admin_cannot_read_or_change_mobile_settings(client_non_admin):
    assert client_non_admin.get("/api/v1/admin/mobile-settings").status_code == 403
    assert client_non_admin.put(
        "/api/v1/admin/mobile-settings",
        json={"app_config": {}, "cache_policy": {}},
    ).status_code == 403


def test_device_metrics_are_account_bound_and_validated(client, fake_provider):
    key = ec.generate_private_key(ec.SECP256R1())
    public_key = key.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode()
    enrolled = client.post(
        "/api/v1/mobile/devices/enroll",
        json={
            "device_id": "field-device-001",
            "public_key_pem": public_key,
            "app_version": "1.0.0",
        },
    )
    assert enrolled.status_code == 200

    reported = client.post(
        "/api/v1/mobile/devices/metrics",
        json={
            "device_id": "field-device-001",
            "app_version": "1.0.1",
            "battery_percent": 64.5,
            "storage_used_bytes": 100,
            "storage_total_bytes": 1000,
        },
    )
    assert reported.status_code == 204
    device = fake_provider.get_device("field-device-001")
    assert device["battery_percent"] == 64.5
    assert device["storage_used_bytes"] == 100
    assert device["last_seen_at"] is not None
    assert device["metrics_reported_at"] is not None

    invalid = client.post(
        "/api/v1/mobile/devices/metrics",
        json={
            "device_id": "field-device-001",
            "app_version": "1.0.1",
            "storage_used_bytes": 1001,
            "storage_total_bytes": 1000,
        },
    )
    assert invalid.status_code == 422
    assert client.post(
        "/api/v1/mobile/devices/metrics",
        json={
            "device_id": "unknown-device-001",
            "app_version": "1.0.1",
        },
    ).status_code == 403

    other_app = build_test_app()
    other_app.dependency_overrides[get_provider] = lambda: fake_provider
    other_app.dependency_overrides[get_current_user] = lambda: CurrentUser(
        user_id="different-user-uid", email="other@example.com"
    )
    other_client = TestClient(other_app)
    assert other_client.post(
        "/api/v1/mobile/devices/metrics",
        json={
            "device_id": "field-device-001",
            "app_version": "1.0.1",
            "battery_percent": 20,
        },
    ).status_code == 403


def test_revoked_registered_device_cannot_sync_and_pending_records_are_not_deleted(
    client, fake_provider
):
    key = ec.generate_private_key(ec.SECP256R1())
    public_key = key.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode()
    device_id = "field-device-002"
    assert client.post(
        "/api/v1/mobile/devices/enroll",
        json={
            "device_id": device_id,
            "public_key_pem": public_key,
            "app_version": "1.0.0",
        },
    ).status_code == 200

    signed_data = {
        "species": "kikar",
        "confidence": 95.5,
        "latitude": 31.5204,
        "longitude": 74.3587,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "device_id": device_id,
    }
    parsed = SyncRecord.model_validate(signed_data)
    canonical = json.dumps(
        parsed.model_dump(mode="json", exclude={"signature"}, exclude_unset=True),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode()
    signed_data["signature"] = base64.b64encode(
        key.sign(canonical, ec.ECDSA(hashes.SHA256()))
    ).decode()

    tampered = {**signed_data, "confidence": 96}
    assert client.post("/api/v1/sync", json={"records": [tampered]}).status_code == 403
    accepted = client.post("/api/v1/sync", json={"records": [signed_data]})
    assert accepted.status_code == 200
    assert accepted.json() == {"accepted": 1}
    existing_count = len(fake_provider._records)

    revoked = client.post(f"/api/v1/admin/devices/{device_id}/revoke")
    assert revoked.status_code == 204
    rejected = client.post("/api/v1/sync", json={"records": [signed_data]})
    assert rejected.status_code == 403
    assert len(fake_provider._records) == existing_count
    assert fake_provider.get_device(device_id)["revoked_at"] is not None
    assert client.post(
        "/api/v1/mobile/devices/enroll",
        json={
            "device_id": device_id,
            "public_key_pem": public_key,
            "app_version": "1.0.0",
        },
    ).status_code == 409


def test_strict_enrollment_mode_rejects_legacy_device_less_sync(
    client, monkeypatch
):
    monkeypatch.setattr(settings, "REQUIRE_PROVISIONED_DEVICES", True)
    response = client.post(
        "/api/v1/sync",
        json={
            "records": [
                {
                    "species": "kikar",
                    "confidence": 90,
                    "latitude": 31.5,
                    "longitude": 74.3,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                }
            ]
        },
    )
    assert response.status_code == 403


def test_registered_device_signature_covers_media_digest(client):
    key = ec.generate_private_key(ec.SECP256R1())
    public_key = key.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode()
    device_id = "media-device-004"
    enrolled = client.post(
        "/api/v1/mobile/devices/enroll",
        json={
            "device_id": device_id,
            "public_key_pem": public_key,
            "app_version": "1.0.0",
        },
    )
    assert enrolled.status_code == 200

    record = {
        "species": "kikar",
        "confidence": 95.5,
        "latitude": 31.5204,
        "longitude": 74.3587,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "device_id": device_id,
        "client_record_id": str(uuid.uuid4()),
        "image_sha256": "a" * 64,
    }
    parsed = SyncRecord.model_validate(record)
    canonical = json.dumps(
        parsed.model_dump(mode="json", exclude={"signature"}, exclude_unset=True),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode()
    record["signature"] = base64.b64encode(
        key.sign(canonical, ec.ECDSA(hashes.SHA256()))
    ).decode()

    tampered = {**record, "image_sha256": "b" * 64}
    assert client.post("/api/v1/sync", json={"records": [tampered]}).status_code == 403
    assert client.post("/api/v1/sync", json={"records": [record]}).status_code == 422
