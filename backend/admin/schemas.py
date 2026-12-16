"""
Pydantic schemas for the admin API.

Field names mirror the existing SyncRecord conventions from main.py:
species, confidence, latitude, longitude, timestamp.
"""
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class SpeciesEnum:
    """Kept as plain constants (not a strict Enum) so a 5th class can be
    added later without a migration of this schema file."""
    KIKAR = "kikar"
    MANGO = "mango"
    SUFAIDA = "sufaida"
    OTHER = "other"


class RecordOut(BaseModel):
    id: str
    species: str
    confidence: float = Field(..., ge=0, le=100)
    latitude: float
    longitude: float
    timestamp: datetime
    device_id: Optional[str] = None
    client_record_id: Optional[str] = None
    image_url: Optional[str] = None
    image_sha256: Optional[str] = None
    confidence_log_sha256: Optional[str] = None
    gradcam_sha256: Optional[str] = None
    image_storage_path: Optional[str] = None
    confidence_log_storage_path: Optional[str] = None
    gradcam_storage_path: Optional[str] = None
    historical_location_matches: int = Field(default=0, ge=0)
    flagged: bool = False
    flag_reason: Optional[str] = None
    is_deleted: bool = False
    created_at: Optional[datetime] = None


class RecordUpdate(BaseModel):
    """Human-in-the-loop correction. Only species may be corrected by an
    admin; everything else is device-reported and left untouched."""
    species: str
    correction_note: Optional[str] = None


class PaginatedRecords(BaseModel):
    items: List[RecordOut]
    total: int
    page: int
    page_size: int


class SpeciesCount(BaseModel):
    species: str
    count: int


class TimeBucket(BaseModel):
    period: str  # e.g. "2026-09-01" (daily) or "2026-W38" (weekly)
    count: int


class StatsResponse(BaseModel):
    total_records: int
    flagged_records: int
    species_breakdown: List[SpeciesCount]
    trend: List[TimeBucket]
    unique_sites: int


class LoginRequest(BaseModel):
    email: str
    password: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: Optional[int] = None
