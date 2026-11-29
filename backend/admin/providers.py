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
