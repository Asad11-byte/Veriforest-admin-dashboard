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
from datetime import datetime, timezone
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

    def seed(self, records: List[dict]) -> None:
        for r in records:
            r.setdefault("id", str(uuid.uuid4()))
            r.setdefault("flagged", False)
            r.setdefault("flag_reason", None)
            r.setdefault("is_deleted", False)
            r.setdefault("created_at", r.get("timestamp"))
            self._records[r["id"]] = r

    def insert_records(self, records: List[dict]) -> int:
        self.seed([dict(record) for record in records])
        return len(records)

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
            "revision": 0,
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


class SupabaseRecordsProvider:
    """Real provider backed by Supabase (supabase-py client using the
    service_role key). Bounding-box filters use plain lat/lon range
    comparisons for simplicity; swap for PostGIS ST_DWithin via an RPC
    function if you need true radius queries."""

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
        self.client.table(self.table).insert(payload).execute()
        return len(records)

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
                "revision": 0,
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
