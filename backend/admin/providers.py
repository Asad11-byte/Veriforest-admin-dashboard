"""
Data provider layer for the admin module.

RecordsProvider defines the interface the routers depend on.
- SupabaseRecordsProvider talks to the real Supabase Postgres table.
- FakeRecordsProvider is an in-memory stand-in used in unit tests so the
  test suite never needs real Supabase credentials or network access.

Routers depend on the Protocol, not on a concrete class, so swapping
providers (e.g. in tests) is a single dependency override.
"""
from __future__ import annotations

import uuid
import hashlib
import json
import math
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Protocol, Tuple

from .config import settings
from .mobile_schemas import AppConfig, CachePolicy


class RecordsProvider(Protocol):
    def insert_records(self, records: List[dict]) -> int:
        ...

    def list_records(
        self,
        *,
        species: Optional[str] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
        min_confidence: Optional[float] = None,
        flagged: Optional[bool] = None,
        min_lat: Optional[float] = None,
        max_lat: Optional[float] = None,
        min_lon: Optional[float] = None,
        max_lon: Optional[float] = None,
        page: int = 1,
        page_size: int = 25,
    ) -> Tuple[List[dict], int]:
        ...

    def get_record(self, record_id: str) -> Optional[dict]:
        ...

    def update_species(self, record_id: str, species: str, note: Optional[str]) -> Optional[dict]:
        ...

    def soft_delete(self, record_id: str) -> bool:
        ...

    def is_admin(self, user_id: str, email: Optional[str] = None) -> bool:
        ...

    def get_mobile_settings(self) -> dict:
        ...

    def save_mobile_settings(self, app_config: dict, cache_policy: dict, actor_id: str) -> dict:
        ...

    def list_mobile_settings_history(self, limit: int) -> List[dict]:
        ...

    def enroll_device(self, user_id: str, device: dict) -> Optional[dict]:
        ...

    def get_device(self, device_id: str) -> Optional[dict]:
        ...

    def report_device_metrics(self, user_id: str, metrics: dict) -> Optional[dict]:
        ...

    def list_devices(self) -> List[dict]:
        ...

    def revoke_device(self, device_id: str, actor_id: str) -> bool:
        ...

    def create_media_upload(self, user_id: str, upload: dict) -> Optional[dict]:
        ...

    def get_media_upload(self, user_id: str, upload_id: str) -> Optional[dict]:
        ...

    def put_media_chunk(
        self, user_id: str, upload_id: str, index: int, data: bytes, digest: str
    ) -> bool:
        ...

    def complete_media_upload(self, user_id: str, upload_id: str) -> Optional[dict]:
        ...

    def get_completed_media(
        self, user_id: str, client_record_id: str, media_type: str, digest: Optional[str] = None
    ) -> Optional[dict]:
        ...

    def download_record_media(self, record_id: str, media_type: str) -> Optional[bytes]:
        ...

    def record_sync_event(self, event: dict) -> None:
        ...

    def get_sync_health(self, limit: int) -> dict:
        ...

    def check_location(self, longitude: float, latitude: float, radius_m: float) -> dict:
        ...

    def list_boundaries(self) -> List[dict]:
        ...

    def create_boundary(self, name: str, geojson: dict, actor_id: str) -> dict:
        ...

    def update_boundary(self, boundary_id: str, active: bool, actor_id: str) -> Optional[dict]:
        ...

    def get_spatial_clusters(self, radius_m: float) -> List[dict]:
        ...


class DuplicateSubmissionConflict(Exception):
    """A stable client submission ID was reused for different signed data."""


def _matches_filters(
    r: dict,
    species,
    date_from,
    date_to,
    min_confidence,
    flagged,
    min_lat,
    max_lat,
    min_lon,
    max_lon,
) -> bool:
    if r.get("is_deleted"):
        return False
    if species and r["species"] != species:
        return False
    if date_from and r["timestamp"] < date_from:
        return False
    if date_to and r["timestamp"] > date_to:
        return False
    if min_confidence is not None and r["confidence"] < min_confidence:
        return False
    if flagged is not None and bool(r.get("flagged", False)) != flagged:
        return False
    if min_lat is not None and r["latitude"] < min_lat:
        return False
    if max_lat is not None and r["latitude"] > max_lat:
        return False
    if min_lon is not None and r["longitude"] < min_lon:
        return False
    if max_lon is not None and r["longitude"] > max_lon:
        return False
    return True


class FakeRecordsProvider:
    """In-memory provider. Seed via .seed() in tests."""

    def __init__(self) -> None:
        self._records: Dict[str, dict] = {}
        self._admin_user_ids = {"test-admin-uid"}
        self._admin_emails = {"admin@example.com"}
        self._mobile_settings_history: List[dict] = []
        self._devices: Dict[str, dict] = {}
        self._media_uploads: Dict[str, dict] = {}
        self._media_objects: Dict[Tuple[str, str, str], dict] = {}
        self._sync_events: List[dict] = []
        self._boundaries: List[dict] = []

    def seed(self, records: List[dict]) -> None:
        for r in records:
            r.setdefault("id", str(uuid.uuid4()))
            r.setdefault("flagged", False)
            r.setdefault("flag_reason", None)
            r.setdefault("is_deleted", False)
            r.setdefault("created_at", r.get("timestamp"))
            self._records[r["id"]] = r

    def insert_records(self, records: List[dict]) -> int:
        by_key = {
            record.get("submission_key"): record
            for record in self._records.values()
            if record.get("submission_key")
        }
        pending = {}
        for source in records:
            record = dict(source)
            key = record.get("submission_key")
            existing = by_key.get(key) or pending.get(key) if key else None
            if existing:
                if existing.get("payload_hash") != record.get("payload_hash"):
                    raise DuplicateSubmissionConflict
            elif key:
                pending[key] = record
        inserted = 0
        for source in records:
            record = dict(source)
            key = record.get("submission_key")
            if key and key in by_key:
                continue
            self.seed([record])
            if key:
                by_key[key] = record
            inserted += 1
        return inserted

    def list_records(
        self,
        *,
        species=None,
        date_from=None,
        date_to=None,
        min_confidence=None,
        flagged=None,
        min_lat=None,
        max_lat=None,
        min_lon=None,
        max_lon=None,
        page=1,
        page_size=25,
    ):
        matched = [
            r
            for r in self._records.values()
            if _matches_filters(
                r, species, date_from, date_to, min_confidence, flagged,
                min_lat, max_lat, min_lon, max_lon,
            )
        ]
        matched.sort(key=lambda r: r["timestamp"], reverse=True)
        total = len(matched)
        start = (page - 1) * page_size
        end = start + page_size
        return matched[start:end], total

    def get_record(self, record_id: str) -> Optional[dict]:
        r = self._records.get(record_id)
        if r and not r.get("is_deleted"):
            return r
        return None

    def update_species(self, record_id: str, species: str, note: Optional[str]) -> Optional[dict]:
        r = self._records.get(record_id)
        if not r or r.get("is_deleted"):
            return None
        r["species"] = species
        r["correction_note"] = note
        r["corrected_at"] = datetime.now(timezone.utc)
        return r

    def soft_delete(self, record_id: str) -> bool:
        r = self._records.get(record_id)
        if not r:
            return False
        r["is_deleted"] = True
        return True

    def is_admin(self, user_id: str, email: Optional[str] = None) -> bool:
        return user_id in self._admin_user_ids or (email in self._admin_emails if email else False)

    def get_mobile_settings(self) -> dict:
        if self._mobile_settings_history:
            return dict(self._mobile_settings_history[-1])
        return {
            "revision": 1,
            "app_config": AppConfig().model_dump(mode="json"),
            "cache_policy": CachePolicy().model_dump(mode="json"),
            "updated_at": None,
            "updated_by": None,
        }

    def save_mobile_settings(self, app_config: dict, cache_policy: dict, actor_id: str) -> dict:
        row = {
            "revision": len(self._mobile_settings_history) + 1,
            "app_config": dict(app_config),
            "cache_policy": dict(cache_policy),
            "updated_at": datetime.now(timezone.utc),
            "updated_by": actor_id,
        }
        self._mobile_settings_history.append(row)
        return dict(row)

    def list_mobile_settings_history(self, limit: int) -> List[dict]:
        return list(reversed(self._mobile_settings_history[-limit:]))

    def enroll_device(self, user_id: str, device: dict) -> Optional[dict]:
        existing = self._devices.get(device["device_id"])
        if existing:
            if (
                existing["user_id"] != user_id
                or existing["public_key_pem"] != device["public_key_pem"]
                or existing.get("revoked_at")
            ):
                return None
            existing["app_version"] = device["app_version"]
            return dict(existing)
        now = datetime.now(timezone.utc)
        row = {
            **device,
            "user_id": user_id,
            "enrolled_at": now,
            "last_seen_at": now,
            "metrics_reported_at": None,
            "battery_percent": None,
            "storage_used_bytes": None,
            "storage_total_bytes": None,
            "revoked_at": None,
            "revoked_by": None,
        }
        self._devices[device["device_id"]] = row
        return dict(row)

    def get_device(self, device_id: str) -> Optional[dict]:
        row = self._devices.get(device_id)
        return dict(row) if row else None

    def report_device_metrics(self, user_id: str, metrics: dict) -> Optional[dict]:
        row = self._devices.get(metrics["device_id"])
        if not row or row["user_id"] != user_id or row.get("revoked_at"):
            return None
        row.update(
            {
                key: value
                for key, value in metrics.items()
                if key != "device_id" and value is not None
            }
        )
        row["last_seen_at"] = datetime.now(timezone.utc)
        row["metrics_reported_at"] = row["last_seen_at"]
        return dict(row)

    def list_devices(self) -> List[dict]:
        return sorted(
            (dict(device) for device in self._devices.values()),
            key=lambda device: device["enrolled_at"],
            reverse=True,
        )

    def revoke_device(self, device_id: str, actor_id: str) -> bool:
        row = self._devices.get(device_id)
        if not row or row.get("revoked_at"):
            return False
        row["revoked_at"] = datetime.now(timezone.utc)
        row["revoked_by"] = actor_id
        return True

    def create_media_upload(self, user_id: str, upload: dict) -> Optional[dict]:
        upload_id = upload["upload_id"]
        row = self._media_uploads.get(upload_id)
        if row:
            if row["user_id"] != user_id or any(
                row[key] != value for key, value in upload.items() if key != "upload_id"
            ):
                return None
            return {key: value for key, value in row.items() if key != "chunks"}
        self._media_uploads[upload_id] = {
            **upload,
            "user_id": user_id,
            "status": "uploading",
            "chunks": {},
            "created_at": datetime.now(timezone.utc),
            "completed_at": None,
            "object_path": None,
        }
        return self.get_media_upload(user_id, upload_id)

    def get_media_upload(self, user_id: str, upload_id: str) -> Optional[dict]:
        row = self._media_uploads.get(upload_id)
        if not row or row["user_id"] != user_id:
            return None
        return {key: value for key, value in row.items() if key != "chunks"}

    def put_media_chunk(
        self, user_id: str, upload_id: str, index: int, data: bytes, digest: str
    ) -> bool:
        row = self._media_uploads.get(upload_id)
        if not row or row["user_id"] != user_id or row["status"] != "uploading":
            return False
        existing = row["chunks"].get(index)
        if existing:
            return existing["sha256"] == digest and existing["size"] == len(data)
        row["chunks"][index] = {"data": data, "sha256": digest, "size": len(data)}
        return True

    def complete_media_upload(self, user_id: str, upload_id: str) -> Optional[dict]:
        row = self._media_uploads.get(upload_id)
        if not row or row["user_id"] != user_id:
            return None
        if row["status"] == "completed":
            return self.get_media_upload(user_id, upload_id)
        chunks = row["chunks"]
        if len(chunks) != row["total_chunks"] or any(
            index not in chunks for index in range(row["total_chunks"])
        ):
            return {"error": "chunks_incomplete"}
        content = b"".join(chunks[index]["data"] for index in range(row["total_chunks"]))
        digest = hashlib.sha256(content).hexdigest()
        if len(content) != row["total_bytes"] or digest != row["sha256"]:
            row["status"] = "failed"
            return {"error": "sha256_mismatch"}
        object_path = f'{user_id}/{row["client_record_id"]}/{row["media_type"]}-{digest}.bin'
        media_key = (user_id, row["client_record_id"], row["media_type"])
        existing_media = self._media_objects.get(media_key)
        if existing_media and existing_media["sha256"] != digest:
            return {"error": "media_conflict"}
        media = {
            **{key: row[key] for key in ("user_id", "client_record_id", "media_type", "sha256")},
            "object_path": object_path,
            "content": content,
            "total_bytes": len(content),
        }
        self._media_objects[media_key] = media
        row["status"] = "completed"
        row["object_path"] = object_path
        row["completed_at"] = datetime.now(timezone.utc)
        return self.get_media_upload(user_id, upload_id)

    def get_completed_media(
        self, user_id: str, client_record_id: str, media_type: str, digest: Optional[str] = None
    ) -> Optional[dict]:
        media = self._media_objects.get((user_id, client_record_id, media_type))
        if not media or (digest and media["sha256"] != digest):
            return None
        return {key: value for key, value in media.items() if key != "content"}

    def download_record_media(self, record_id: str, media_type: str) -> Optional[bytes]:
        record = self.get_record(record_id)
        if not record or not record.get("client_record_id"):
            return None
        media = self._media_objects.get(
            (record["user_id"], record["client_record_id"], media_type)
        )
        return media.get("content") if media else None

    def record_sync_event(self, event: dict) -> None:
        self._sync_events.append({**event, "created_at": datetime.now(timezone.utc)})

    def get_sync_health(self, limit: int) -> dict:
        cutoff = datetime.now(timezone.utc) - timedelta(days=7)
        events = [event for event in self._sync_events if event["created_at"] >= cutoff]
        uploads = [
            upload
            for upload in self._media_uploads.values()
            if upload["created_at"] >= cutoff
            or (upload["completed_at"] and upload["completed_at"] >= cutoff)
        ]
        return {
            "period_days": 7,
            "requests": len(events),
            "accepted": sum(event["accepted"] for event in events),
            "duplicates": sum(event["duplicates"] for event in events),
            "rejected": sum(event["outcome"] == "rejected" for event in events),
            "flagged": sum(event["flagged"] for event in events),
            "uploads_started": sum(upload["created_at"] >= cutoff for upload in uploads),
            "uploads_completed": sum(
                upload["status"] == "completed"
                and upload["completed_at"] is not None
                and upload["completed_at"] >= cutoff
                for upload in uploads
            ),
            "media_bytes": sum(
                upload["total_bytes"]
                for upload in uploads
                if upload["status"] == "completed"
                and upload["completed_at"] is not None
                and upload["completed_at"] >= cutoff
            ),
            "recent": [
                {**event, "created_at": event["created_at"].isoformat()}
                for event in sorted(events, key=lambda item: item["created_at"], reverse=True)[:limit]
            ],
        }

    @staticmethod
    def _inside_polygon(longitude: float, latitude: float, polygon: list) -> bool:
        inside = False
        for ring in polygon:
            previous = ring[-1]
            for current in ring:
                x1, y1 = previous[:2]
                x2, y2 = current[:2]
                if (y1 > latitude) != (y2 > latitude):
                    crossing = (x2 - x1) * (latitude - y1) / (y2 - y1) + x1
                    if longitude < crossing:
                        inside = not inside
                previous = current
        return inside

    def check_location(self, longitude: float, latitude: float, radius_m: float) -> dict:
        active = [boundary for boundary in self._boundaries if boundary["active"]]
        inside = False
        for boundary in active:
            geojson = boundary["geojson"]
            polygons = geojson["coordinates"] if geojson["type"] == "MultiPolygon" else [geojson["coordinates"]]
            if any(self._inside_polygon(longitude, latitude, polygon) for polygon in polygons):
                inside = True
                break
        matching = 0
        for record in self._records.values():
            if record.get("is_deleted"):
                continue
            lat_delta = math.radians(record["latitude"] - latitude)
            lon_delta = math.radians(record["longitude"] - longitude)
            distance = 6_371_000 * math.sqrt(lat_delta**2 + (math.cos(math.radians(latitude)) * lon_delta) ** 2)
            if distance <= radius_m:
                matching += 1
        return {
            "has_boundaries": bool(active),
            "inside_boundary": inside,
            "historical_matches": matching,
        }

    def list_boundaries(self) -> List[dict]:
        return [dict(boundary) for boundary in self._boundaries]

    def create_boundary(self, name: str, geojson: dict, actor_id: str) -> dict:
        if geojson.get("type") not in ("Polygon", "MultiPolygon"):
            raise ValueError("Boundary must be a Polygon or MultiPolygon.")
        polygons = (
            geojson.get("coordinates", [])
            if geojson["type"] == "MultiPolygon"
            else [geojson.get("coordinates", [])]
        )
        if not polygons:
            raise ValueError("Boundary geometry must contain polygon coordinates.")
        for polygon in polygons:
            if not polygon:
                raise ValueError("Boundary polygon must contain at least one ring.")
            for ring in polygon:
                if len(ring) < 4 or ring[0] != ring[-1]:
                    raise ValueError("Boundary rings must have at least four points and be closed.")
                for point in ring:
                    if (
                        len(point) < 2
                        or not math.isfinite(float(point[0]))
                        or not math.isfinite(float(point[1]))
                        or not -180 <= float(point[0]) <= 180
                        or not -90 <= float(point[1]) <= 90
                    ):
                        raise ValueError("Boundary coordinates must be valid longitude/latitude pairs.")
        boundary = {
            "id": str(uuid.uuid4()),
            "name": name,
            "geojson": geojson,
            "active": True,
            "created_by": actor_id,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        self._boundaries.append(boundary)
        return boundary

    def update_boundary(self, boundary_id: str, active: bool, actor_id: str) -> Optional[dict]:
        boundary = next(
            (item for item in self._boundaries if item["id"] == boundary_id),
            None,
        )
        if not boundary:
            return None
        boundary["active"] = active
        boundary["updated_by"] = actor_id
        return dict(boundary)

    def get_spatial_clusters(self, radius_m: float) -> List[dict]:
        points = [
            record for record in self._records.values() if not record.get("is_deleted")
        ]
        clusters: List[dict] = []
        assigned = set()
        for index, record in enumerate(points):
            if index in assigned:
                continue
            members = [record]
            assigned.add(index)
            for other_index, other in enumerate(points[index + 1 :], start=index + 1):
                distance = math.hypot(
                    (other["latitude"] - record["latitude"]) * 111_000,
                    (other["longitude"] - record["longitude"])
                    * 111_000
                    * math.cos(math.radians(record["latitude"])),
                )
                if distance <= radius_m:
                    members.append(other)
                    assigned.add(other_index)
            if len(members) > 1:
                clusters.append(
                    {
                        "latitude": sum(item["latitude"] for item in members) / len(members),
                        "longitude": sum(item["longitude"] for item in members) / len(members),
                        "count": len(members),
                    }
                )
        return clusters


class SupabaseRecordsProvider:
    """Supabase/Postgres provider. Spatial operations use PostGIS RPCs."""

    def __init__(self) -> None:
        from supabase import create_client  # local import: optional dep

        if not settings.SUPABASE_URL or not settings.SUPABASE_SERVICE_ROLE_KEY:
            raise RuntimeError(
                "SUPABASE_URL / SUPABASE_SERVICE_ROLE_KEY must be set to use "
                "the real provider. Set ADMIN_USE_FAKE_PROVIDER=true for local dev."
            )
        self.client = create_client(settings.SUPABASE_URL, settings.SUPABASE_SERVICE_ROLE_KEY)
        self.table = settings.RECORDS_TABLE
        self.admins_table = settings.ADMINS_TABLE

    def insert_records(self, records: List[dict]) -> int:
        payload = [
            {
                **record,
                "timestamp": (
                    record["timestamp"].isoformat()
                    if isinstance(record["timestamp"], datetime)
                    else record["timestamp"]
                ),
            }
            for record in records
        ]
        if not payload:
            return 0
        from postgrest.exceptions import APIError

        try:
            result = self.client.rpc(
                "admin_insert_sync_records", {"p_records": payload}
            ).execute()
        except APIError as error:
            if (
                error.code == "23505"
                and error.message
                and "different signed data" in error.message
            ):
                raise DuplicateSubmissionConflict from None
            raise
        return int(result.data or 0)

    def list_records(
        self,
        *,
        species=None,
        date_from=None,
        date_to=None,
        min_confidence=None,
        flagged=None,
        min_lat=None,
        max_lat=None,
        min_lon=None,
        max_lon=None,
        page=1,
        page_size=25,
    ):
        q = self.client.table(self.table).select("*", count="exact").eq("is_deleted", False)
        if species:
            q = q.eq("species", species)
        if date_from:
            q = q.gte("timestamp", date_from.isoformat())
        if date_to:
            q = q.lte("timestamp", date_to.isoformat())
        if min_confidence is not None:
            q = q.gte("confidence", min_confidence)
        if flagged is not None:
            q = q.eq("flagged", flagged)
        if min_lat is not None:
            q = q.gte("latitude", min_lat)
        if max_lat is not None:
            q = q.lte("latitude", max_lat)
        if min_lon is not None:
            q = q.gte("longitude", min_lon)
        if max_lon is not None:
            q = q.lte("longitude", max_lon)

        start = (page - 1) * page_size
        end = start + page_size - 1
        q = q.order("timestamp", desc=True).range(start, end)
        res = q.execute()
        return res.data, res.count or 0

    def get_record(self, record_id: str) -> Optional[dict]:
        res = (
            self.client.table(self.table)
            .select("*")
            .eq("id", record_id)
            .eq("is_deleted", False)
            .limit(1)
            .execute()
        )
        return res.data[0] if res.data else None

    def update_species(self, record_id: str, species: str, note: Optional[str]) -> Optional[dict]:
        res = (
            self.client.table(self.table)
            .update({
                "species": species,
                "correction_note": note,
                "corrected_at": datetime.now(timezone.utc).isoformat(),
            })
            .eq("id", record_id)
            .execute()
        )
        return res.data[0] if res.data else None

    def soft_delete(self, record_id: str) -> bool:
        res = (
            self.client.table(self.table)
            .update({"is_deleted": True})
            .eq("id", record_id)
            .execute()
        )
        return bool(res.data)

    def is_admin(self, user_id: str, email: Optional[str] = None) -> bool:
        res = (
            self.client.table(self.admins_table)
            .select("user_id")
            .eq("user_id", user_id)
            .limit(1)
            .execute()
        )
        return bool(res.data)

    def get_mobile_settings(self) -> dict:
        res = (
            self.client.table(settings.MOBILE_SETTINGS_TABLE)
            .select("id,app_config,cache_policy,created_at,actor_id")
            .order("id", desc=True)
            .limit(1)
            .execute()
        )
        if not res.data:
            return {
                "revision": 1,
                "app_config": AppConfig().model_dump(mode="json"),
                "cache_policy": CachePolicy().model_dump(mode="json"),
                "updated_at": None,
                "updated_by": None,
            }
        row = res.data[0]
        return {
            "revision": row["id"],
            "app_config": row["app_config"],
            "cache_policy": row["cache_policy"],
            "updated_at": row["created_at"],
            "updated_by": row["actor_id"],
        }

    def save_mobile_settings(self, app_config: dict, cache_policy: dict, actor_id: str) -> dict:
        res = (
            self.client.table(settings.MOBILE_SETTINGS_TABLE)
            .insert(
                {
                    "app_config": app_config,
                    "cache_policy": cache_policy,
                    "actor_id": actor_id,
                }
            )
            .execute()
        )
        row = res.data[0]
        return {
            "revision": row["id"],
            "app_config": row["app_config"],
            "cache_policy": row["cache_policy"],
            "updated_at": row["created_at"],
            "updated_by": row["actor_id"],
        }

    def list_mobile_settings_history(self, limit: int) -> List[dict]:
        res = (
            self.client.table(settings.MOBILE_SETTINGS_TABLE)
            .select("id,app_config,cache_policy,created_at,actor_id")
            .order("id", desc=True)
            .limit(limit)
            .execute()
        )
        return [
            {
                "revision": row["id"],
                "app_config": row["app_config"],
                "cache_policy": row["cache_policy"],
                "updated_at": row["created_at"],
                "updated_by": row["actor_id"],
            }
            for row in res.data
        ]

    def enroll_device(self, user_id: str, device: dict) -> Optional[dict]:
        existing = self.get_device(device["device_id"])
        if existing:
            if (
                existing["user_id"] != user_id
                or existing["public_key_pem"] != device["public_key_pem"]
                or existing.get("revoked_at")
            ):
                return None
            res = (
                self.client.table(settings.MOBILE_DEVICES_TABLE)
                .update({"app_version": device["app_version"]})
                .eq("device_id", device["device_id"])
                .execute()
            )
            return res.data[0] if res.data else None
        res = (
            self.client.table(settings.MOBILE_DEVICES_TABLE)
            .insert({**device, "user_id": user_id})
            .execute()
        )
        return res.data[0] if res.data else None

    def get_device(self, device_id: str) -> Optional[dict]:
        res = (
            self.client.table(settings.MOBILE_DEVICES_TABLE)
            .select("*")
            .eq("device_id", device_id)
            .limit(1)
            .execute()
        )
        return res.data[0] if res.data else None

    def report_device_metrics(self, user_id: str, metrics: dict) -> Optional[dict]:
        values = {key: value for key, value in metrics.items() if key != "device_id"}
        values["last_seen_at"] = datetime.now(timezone.utc).isoformat()
        values["metrics_reported_at"] = values["last_seen_at"]
        res = (
            self.client.table(settings.MOBILE_DEVICES_TABLE)
            .update(values)
            .eq("device_id", metrics["device_id"])
            .eq("user_id", user_id)
            .is_("revoked_at", "null")
            .execute()
        )
        return res.data[0] if res.data else None

    def list_devices(self) -> List[dict]:
        res = (
            self.client.table(settings.MOBILE_DEVICES_TABLE)
            .select("*")
            .order("enrolled_at", desc=True)
            .execute()
        )
        return res.data

    def revoke_device(self, device_id: str, actor_id: str) -> bool:
        res = (
            self.client.table(settings.MOBILE_DEVICES_TABLE)
            .update(
                {
                    "revoked_at": datetime.now(timezone.utc).isoformat(),
                    "revoked_by": actor_id,
                }
            )
            .eq("device_id", device_id)
            .is_("revoked_at", "null")
            .execute()
        )
        return bool(res.data)

    def create_media_upload(self, user_id: str, upload: dict) -> Optional[dict]:
        existing = (
            self.client.table("sync_upload_sessions")
            .select("*")
            .eq("upload_id", upload["upload_id"])
            .limit(1)
            .execute()
        )
        if existing.data:
            row = existing.data[0]
            if row["user_id"] != user_id or any(
                row[key] != value for key, value in upload.items() if key != "upload_id"
            ):
                return None
            return row
        result = (
            self.client.table("sync_upload_sessions")
            .insert({**upload, "user_id": user_id, "status": "uploading"})
            .execute()
        )
        return result.data[0] if result.data else None

    def get_media_upload(self, user_id: str, upload_id: str) -> Optional[dict]:
        result = (
            self.client.table("sync_upload_sessions")
            .select("*")
            .eq("upload_id", upload_id)
            .eq("user_id", user_id)
            .limit(1)
            .execute()
        )
        return result.data[0] if result.data else None

    @staticmethod
    def _chunk_path(upload_id: str, index: int, digest: str) -> str:
        return f"parts/{upload_id}/{index:06d}-{digest}.part"

    def put_media_chunk(
        self, user_id: str, upload_id: str, index: int, data: bytes, digest: str
    ) -> bool:
        upload = self.get_media_upload(user_id, upload_id)
        if not upload or upload["status"] != "uploading":
            return False
        old = (
            self.client.table("sync_upload_chunks")
            .select("sha256,total_bytes")
            .eq("upload_id", upload_id)
            .eq("chunk_index", index)
            .limit(1)
            .execute()
        )
        if old.data:
            row = old.data[0]
            return row["sha256"] == digest and row["total_bytes"] == len(data)

        path = self._chunk_path(upload_id, index, digest)
        self.client.storage.from_(settings.SYNC_MEDIA_BUCKET).upload(
            path,
            data,
            file_options={
                "content-type": "application/octet-stream",
                "upsert": "true",
            },
        )
        self.client.table("sync_upload_chunks").insert(
            {
                "upload_id": upload_id,
                "chunk_index": index,
                "sha256": digest,
                "total_bytes": len(data),
                "object_path": path,
            }
        ).execute()
        return True

    def complete_media_upload(self, user_id: str, upload_id: str) -> Optional[dict]:
        upload = self.get_media_upload(user_id, upload_id)
        if not upload:
            return None
        if upload["status"] == "completed":
            return upload
        chunks_result = (
            self.client.table("sync_upload_chunks")
            .select("chunk_index,object_path")
            .eq("upload_id", upload_id)
            .order("chunk_index")
            .execute()
        )
        chunks = chunks_result.data or []
        if len(chunks) != upload["total_chunks"] or any(
            row["chunk_index"] != index for index, row in enumerate(chunks)
        ):
            return {"error": "chunks_incomplete"}

        bucket = self.client.storage.from_(settings.SYNC_MEDIA_BUCKET)
        content = b"".join(bucket.download(row["object_path"]) for row in chunks)
        digest = hashlib.sha256(content).hexdigest()
        if len(content) != upload["total_bytes"] or digest != upload["sha256"]:
            self.client.table("sync_upload_sessions").update({"status": "failed"}).eq(
                "upload_id", upload_id
            ).execute()
            return {"error": "sha256_mismatch"}

        existing_media = self.get_completed_media(
            user_id,
            upload["client_record_id"],
            upload["media_type"],
        )
        if existing_media and existing_media["sha256"] != digest:
            return {"error": "media_conflict"}
        if existing_media:
            completed = (
                self.client.table("sync_upload_sessions")
                .update(
                    {
                        "status": "completed",
                        "object_path": existing_media["object_path"],
                        "completed_at": datetime.now(timezone.utc).isoformat(),
                    }
                )
                .eq("upload_id", upload_id)
                .execute()
            )
            bucket.remove([row["object_path"] for row in chunks])
            self.client.table("sync_upload_chunks").delete().eq("upload_id", upload_id).execute()
            return completed.data[0] if completed.data else None

        path = (
            f'{user_id}/{upload["client_record_id"]}/'
            f'{upload["media_type"]}-{digest}.bin'
        )
        bucket.upload(
            path,
            content,
            file_options={
                "content-type": "application/octet-stream",
                "upsert": "true",
            },
        )
        self.client.table("sync_uploaded_media").upsert(
            {
                "user_id": user_id,
                "client_record_id": upload["client_record_id"],
                "media_type": upload["media_type"],
                "sha256": digest,
                "total_bytes": len(content),
                "object_path": path,
            },
            on_conflict="user_id,client_record_id,media_type",
        ).execute()
        completed = (
            self.client.table("sync_upload_sessions")
            .update(
                {
                    "status": "completed",
                    "object_path": path,
                    "completed_at": datetime.now(timezone.utc).isoformat(),
                }
            )
            .eq("upload_id", upload_id)
            .execute()
        )
        bucket.remove([row["object_path"] for row in chunks])
        self.client.table("sync_upload_chunks").delete().eq("upload_id", upload_id).execute()
        return completed.data[0] if completed.data else None

    def get_completed_media(
        self, user_id: str, client_record_id: str, media_type: str, digest: Optional[str] = None
    ) -> Optional[dict]:
        query = (
            self.client.table("sync_uploaded_media")
            .select("*")
            .eq("user_id", user_id)
            .eq("client_record_id", client_record_id)
            .eq("media_type", media_type)
        )
        if digest:
            query = query.eq("sha256", digest)
        result = query.limit(1).execute()
        return result.data[0] if result.data else None

    def download_record_media(self, record_id: str, media_type: str) -> Optional[bytes]:
        record = self.get_record(record_id)
        if not record or not record.get("client_record_id"):
            return None
        path_field = {
            "image": "image_storage_path",
            "confidence_log": "confidence_log_storage_path",
            "gradcam": "gradcam_storage_path",
        }[media_type]
        path = record.get(path_field)
        if not path:
            return None
        return self.client.storage.from_(settings.SYNC_MEDIA_BUCKET).download(path)

    def record_sync_event(self, event: dict) -> None:
        self.client.table("sync_events").insert(event).execute()

    def get_sync_health(self, limit: int) -> dict:
        try:
            result = self.client.rpc(
                "admin_sync_health", {"p_recent_limit": limit}
            ).execute()
            return result.data
        except Exception as error:
            code = getattr(error, "code", None)
            if code != "PGRST202":
                raise
            return self._get_sync_health_from_tables(limit)

    def _get_sync_health_from_tables(self, limit: int) -> dict:
        cutoff = datetime.now(timezone.utc) - timedelta(days=7)
        cutoff_iso = cutoff.isoformat()

        try:
            events_result = (
                self.client.table("sync_events")
                .select("*")
                .gte("created_at", cutoff_iso)
                .execute()
            )
            events = events_result.data or []
        except Exception as error:
            if getattr(error, "code", None) == "PGRST205":
                events = []
            else:
                raise

        try:
            uploads_result = (
                self.client.table("sync_upload_sessions")
                .select("*")
                .or_(f"created_at.gte.{cutoff_iso},completed_at.gte.{cutoff_iso}")
                .execute()
            )
            uploads = uploads_result.data or []
        except Exception as error:
            if getattr(error, "code", None) == "PGRST205":
                uploads = []
            else:
                raise

        def parse_timestamp(value: object) -> Optional[datetime]:
            if not isinstance(value, str):
                return None
            try:
                parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
                if parsed.tzinfo is None:
                    parsed = parsed.replace(tzinfo=timezone.utc)
                return parsed
            except (TypeError, ValueError):
                return None

        def within_period(value: object) -> bool:
            timestamp = parse_timestamp(value)
            return timestamp is not None and timestamp >= cutoff

        recent_events = [
            event
            for event in events
            if within_period(event.get("created_at"))
        ]
        recent_events.sort(
            key=lambda event: parse_timestamp(event.get("created_at")) or datetime.min.replace(
                tzinfo=timezone.utc
            ),
            reverse=True,
        )

        completed_uploads = [
            upload
            for upload in uploads
            if upload.get("status") == "completed"
            and within_period(upload.get("completed_at"))
        ]

        return {
            "period_days": 7,
            "requests": len(recent_events),
            "accepted": sum(int(event.get("accepted") or 0) for event in recent_events),
            "duplicates": sum(int(event.get("duplicates") or 0) for event in recent_events),
            "rejected": sum(event.get("outcome") == "rejected" for event in recent_events),
            "flagged": sum(int(event.get("flagged") or 0) for event in recent_events),
            "uploads_started": sum(within_period(upload.get("created_at")) for upload in uploads),
            "uploads_completed": len(completed_uploads),
            "media_bytes": sum(int(upload.get("total_bytes") or 0) for upload in completed_uploads),
            "recent": recent_events[:limit],
        }

    def check_location(self, longitude: float, latitude: float, radius_m: float) -> dict:
        result = self.client.rpc(
            "admin_check_location",
            {"p_longitude": longitude, "p_latitude": latitude, "p_radius_m": radius_m},
        ).execute()
        return result.data

    def list_boundaries(self) -> List[dict]:
        result = self.client.rpc("admin_list_boundaries").execute()
        return result.data or []

    def create_boundary(self, name: str, geojson: dict, actor_id: str) -> dict:
        from postgrest.exceptions import APIError

        try:
            result = self.client.rpc(
                "admin_create_boundary",
                {
                    "p_name": name,
                    "p_geojson": json.dumps(geojson),
                    "p_actor_id": actor_id,
                },
            ).execute()
            return result.data
        except APIError as error:
            if error.code == "P0001":
                raise ValueError(error.message or "Invalid boundary geometry.") from None
            raise

    def update_boundary(self, boundary_id: str, active: bool, actor_id: str) -> Optional[dict]:
        result = self.client.rpc(
            "admin_set_boundary_active",
            {
                "p_boundary_id": boundary_id,
                "p_active": active,
                "p_actor_id": actor_id,
            },
        ).execute()
        return result.data

    def get_spatial_clusters(self, radius_m: float) -> List[dict]:
        result = self.client.rpc(
            "admin_spatial_clusters", {"p_radius_m": radius_m}
        ).execute()
        return result.data or []


_fake_singleton: Optional[FakeRecordsProvider] = None


def get_provider() -> RecordsProvider:
    """FastAPI dependency. Returns the fake provider when
    ADMIN_USE_FAKE_PROVIDER=true, otherwise the real Supabase provider."""
    global _fake_singleton
    if settings.USE_FAKE_PROVIDER:
        if _fake_singleton is None:
            _fake_singleton = FakeRecordsProvider()
        return _fake_singleton
    return SupabaseRecordsProvider()
