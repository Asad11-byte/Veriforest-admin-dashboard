import hashlib
import gzip
import json
import uuid
from datetime import datetime, timedelta, timezone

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


def _record(**overrides):
    return {
        "species": "kikar",
        "confidence": 95.5,
        "latitude": 31.5204,
        "longitude": 74.3587,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        **overrides,
    }


def test_sync_retry_is_idempotent_and_visible_in_health(client):
    record = _record(client_record_id=str(uuid.uuid4()))
    first = client.post("/api/v1/sync", json={"records": [record]})
    retry = client.post("/api/v1/sync", json={"records": [record]})

    assert first.status_code == retry.status_code == 200
    assert first.json() == {"accepted": 1}
    assert retry.json() == {"accepted": 0}
    health = client.get("/api/v1/admin/sync-health").json()
    assert health["requests"] == 2
    assert health["accepted"] == 1
    assert health["duplicates"] == 1


def test_gzip_sync_batch_is_bounded_and_accepted(client):
    payload = json.dumps({"records": [_record(client_record_id=str(uuid.uuid4()))]}).encode()
    response = client.post(
        "/api/v1/sync",
        content=gzip.compress(payload),
        headers={"Content-Type": "application/json", "Content-Encoding": "gzip"},
    )
    assert response.status_code == 200
    assert response.json() == {"accepted": 1}


def test_sync_rejects_future_timestamp(client):
    response = client.post(
        "/api/v1/sync",
        json={"records": [_record(timestamp=(datetime.now(timezone.utc) + timedelta(hours=1)).isoformat())]},
    )
    assert response.status_code == 422


def test_chunked_media_receipt_hash_check_and_admin_download(client):
    content = b"encrypted image fixture"
    client_record_id = str(uuid.uuid4())
    upload_id = str(uuid.uuid4())
    digest = hashlib.sha256(content).hexdigest()
    started = client.post(
        "/api/v1/sync/uploads",
        json={
            "upload_id": upload_id,
            "client_record_id": client_record_id,
            "media_type": "image",
            "sha256": digest,
            "total_bytes": len(content),
        },
    )
    assert started.status_code == 201
    assert started.json()["total_chunks"] == 1
    chunk_url = f"/api/v1/sync/uploads/{upload_id}/chunks/0"
    assert client.put(chunk_url, content=content).status_code == 204
    assert client.put(chunk_url, content=content).status_code == 204
    completed = client.post(f"/api/v1/sync/uploads/{upload_id}/complete")
    assert completed.status_code == 200
    assert completed.json()["status"] == "completed"
    assert completed.json()["receipt"]
    health = client.get("/api/v1/admin/sync-health").json()
    assert health["uploads_started"] == 1
    assert health["uploads_completed"] == 1
    assert health["media_bytes"] == len(content)

    record = _record(client_record_id=client_record_id, image_sha256=digest)
    synced = client.post("/api/v1/sync", json={"records": [record]})
    assert synced.status_code == 200
    records = client.get("/api/v1/admin/records").json()["items"]
    record_id = next(item["id"] for item in records if item["client_record_id"] == client_record_id)
    download = client.get(f"/api/v1/admin/records/{record_id}/media/image")
    assert download.status_code == 200
    assert download.content == content


def test_media_completion_requires_all_chunks_and_matching_sha(client):
    content = b"media"
    upload_id = str(uuid.uuid4())
    started = client.post(
        "/api/v1/sync/uploads",
        json={
            "upload_id": upload_id,
            "client_record_id": str(uuid.uuid4()),
            "media_type": "gradcam",
            "sha256": "0" * 64,
            "total_bytes": len(content),
        },
    )
    assert started.status_code == 201
    assert client.post(f"/api/v1/sync/uploads/{upload_id}/complete").status_code == 409
    assert client.put(
        f"/api/v1/sync/uploads/{upload_id}/chunks/0", content=content
    ).status_code == 204
    assert client.post(f"/api/v1/sync/uploads/{upload_id}/complete").status_code == 422


def test_upload_recovers_across_full_and_final_partial_chunk(client):
    content = b"a" * 5_000_000 + b"b"
    upload_id = str(uuid.uuid4())
    started = client.post(
        "/api/v1/sync/uploads",
        json={
            "upload_id": upload_id,
            "client_record_id": str(uuid.uuid4()),
            "media_type": "confidence_log",
            "sha256": hashlib.sha256(content).hexdigest(),
            "total_bytes": len(content),
        },
    )
    assert started.status_code == 201
    assert started.json()["total_chunks"] == 2
    assert client.put(
        f"/api/v1/sync/uploads/{upload_id}/chunks/0",
        content=content[:5_000_000],
    ).status_code == 204
    assert client.put(
        f"/api/v1/sync/uploads/{upload_id}/chunks/1",
        content=content[5_000_000:],
    ).status_code == 204
    completed = client.post(f"/api/v1/sync/uploads/{upload_id}/complete")
    assert completed.status_code == 200
    assert completed.json()["status"] == "completed"
