"""Typed contracts for remote mobile configuration, cache policy, and devices."""

import re
from datetime import datetime
from typing import Literal, Optional
from urllib.parse import urlparse

from pydantic import BaseModel, Field, field_validator, model_validator


VERSION_PATTERN = re.compile(r"^\d+\.\d+\.\d+$")
EXISTING_ENCRYPTION_POLICY = "sqlcipher-aes-gcm-v1"


class CameraConfig(BaseModel):
    jpeg_quality: int = Field(default=90, ge=40, le=100)
    max_width: int = Field(default=1920, ge=160, le=4096)
    max_height: int = Field(default=1080, ge=120, le=3072)


class InspectionConfig(BaseModel):
    min_confidence: float = Field(default=70.0, ge=0, le=100)
    gps_required: Literal[True] = True
    max_gps_accuracy_m: float = Field(default=50.0, ge=1, le=1000)
    compass_enabled: bool = True


class AppConfig(BaseModel):
    schema_version: Literal[1] = 1
    camera: CameraConfig = Field(default_factory=CameraConfig)
    inspection: InspectionConfig = Field(default_factory=InspectionConfig)
    minimum_supported_version: str = "0.0.0"
    android_update_url: Optional[str] = None

    @model_validator(mode="after")
    def validate_version_policy(self):
        if not VERSION_PATTERN.fullmatch(self.minimum_supported_version):
            raise ValueError("minimum_supported_version must use exact x.y.z format.")
        if self.minimum_supported_version != "0.0.0":
            if not self.android_update_url:
                raise ValueError("A nonzero minimum_supported_version requires android_update_url.")
            parsed = urlparse(self.android_update_url)
            if parsed.scheme != "https" or not parsed.netloc:
                raise ValueError("android_update_url must be a valid HTTPS URL.")
        return self


class CachePolicy(BaseModel):
    schema_version: Literal[1] = 1
    storage_quota_bytes: int = Field(default=2_147_483_648, ge=67_108_864, le=21_474_836_480)
    verified_record_retention_days: int = Field(default=0, ge=0, le=3650)
    purge_schedule: Literal["manual", "daily", "weekly"] = "manual"
    encryption_policy: Literal["sqlcipher-aes-gcm-v1"] = EXISTING_ENCRYPTION_POLICY


class CanonicalApp(BaseModel):
    minimum_version: str
    android_update_url: Optional[str] = None

    @model_validator(mode="after")
    def validate_app_policy(self):
        if not VERSION_PATTERN.fullmatch(self.minimum_version):
            raise ValueError("minimum_version must use exact x.y.z format.")
        if self.minimum_version != "0.0.0":
            if not self.android_update_url:
                raise ValueError("A nonzero minimum_version requires android_update_url.")
            parsed = urlparse(self.android_update_url)
            if parsed.scheme != "https" or not parsed.netloc:
                raise ValueError("android_update_url must be a valid HTTPS URL.")
        return self


class CanonicalCamera(BaseModel):
    jpeg_quality: int = Field(ge=40, le=100)
    max_width: int = Field(ge=160, le=4096)
    max_height: int = Field(ge=120, le=3072)


class CanonicalField(BaseModel):
    min_confidence: float = Field(ge=0, le=100)
    max_gps_accuracy_m: float = Field(ge=1, le=1000)
    require_gps: Literal[True]
    require_compass: bool


class CanonicalCache(BaseModel):
    storage_quota_bytes: int = Field(ge=67_108_864, le=21_474_836_480)
    retention_days: int = Field(ge=0, le=3650)
    purge_schedule: Literal["manual", "daily", "weekly"]
    encryption: Literal["sqlcipher-aes-gcm-v1"] = EXISTING_ENCRYPTION_POLICY


class MobileConfigOut(BaseModel):
    schema_version: Literal[1] = 1
    revision: int = Field(ge=1)
    app: CanonicalApp
    camera: CanonicalCamera
    field: CanonicalField
    cache: CanonicalCache


class MobileSettingsUpdate(BaseModel):
    app_config: AppConfig
    cache_policy: CachePolicy


class MobileSettingsOut(MobileSettingsUpdate):
    revision: int
    updated_at: Optional[datetime] = None
    updated_by: Optional[str] = None


class DeviceEnrollment(BaseModel):
    device_id: str = Field(min_length=8, max_length=128, pattern=r"^[A-Za-z0-9._:-]+$")
    public_key_pem: str = Field(min_length=100, max_length=4096)
    app_version: str = Field(min_length=1, max_length=64)

    @field_validator("app_version")
    @classmethod
    def validate_app_version(cls, value: str) -> str:
        if not VERSION_PATTERN.fullmatch(value):
            raise ValueError("app_version must use semantic version format.")
        return value


class DeviceMetrics(BaseModel):
    device_id: str = Field(min_length=8, max_length=128, pattern=r"^[A-Za-z0-9._:-]+$")
    battery_percent: Optional[float] = Field(default=None, ge=0, le=100)
    storage_used_bytes: Optional[int] = Field(default=None, ge=0, le=1_099_511_627_776)
    storage_total_bytes: Optional[int] = Field(default=None, ge=1, le=1_099_511_627_776)
    app_version: str = Field(min_length=1, max_length=64)

    @field_validator("app_version")
    @classmethod
    def validate_app_version(cls, value: str) -> str:
        if not VERSION_PATTERN.fullmatch(value):
            raise ValueError("app_version must use semantic version format.")
        return value

    @model_validator(mode="after")
    def validate_storage(self):
        if (
            self.storage_used_bytes is not None
            and self.storage_total_bytes is not None
            and self.storage_used_bytes > self.storage_total_bytes
        ):
            raise ValueError("storage_used_bytes cannot exceed storage_total_bytes.")
        return self


class DeviceOut(BaseModel):
    device_id: str
    user_id: str
    app_version: str
    enrolled_at: datetime
    last_seen_at: Optional[datetime] = None
    metrics_reported_at: Optional[datetime] = None
    battery_percent: Optional[float] = None
    storage_used_bytes: Optional[int] = None
    storage_total_bytes: Optional[int] = None
    public_key_fingerprint: str
    revoked_at: Optional[datetime] = None
    revoked_by: Optional[str] = None


class DeviceEnrollmentOut(BaseModel):
    device_id: str
    public_key_fingerprint: str
    enrolled_at: datetime
