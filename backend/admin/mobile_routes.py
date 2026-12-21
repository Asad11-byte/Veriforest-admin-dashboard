"""Versioned mobile settings and device enrollment/admin APIs."""

import hashlib
import re
from typing import List

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.exceptions import UnsupportedAlgorithm
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import ValidationError

from .auth import CurrentUser, get_current_user, require_admin
from .mobile_schemas import (
    DeviceEnrollment,
    DeviceEnrollmentOut,
    DeviceMetrics,
    DeviceOut,
    MobileSettingsOut,
    MobileSettingsUpdate,
    MobileConfigOut,
)
from .providers import RecordsProvider, get_provider

mobile_router = APIRouter()
admin_mobile_router = APIRouter()


def _fingerprint(public_key_pem: str) -> str:
    try:
        key = serialization.load_pem_public_key(public_key_pem.encode("ascii"))
    except (ValueError, UnicodeEncodeError, UnsupportedAlgorithm):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Device public key must be a valid PEM-encoded key.",
        ) from None
    if not isinstance(key, ec.EllipticCurvePublicKey) or key.curve.name != "secp256r1":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Device public key must be an ECDSA P-256 key.",
        )
    der = key.public_bytes(
        encoding=serialization.Encoding.DER,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return hashlib.sha256(der).hexdigest()


def _device_out(device: dict) -> DeviceOut:
    fingerprint = device.get("public_key_fingerprint")
    if not fingerprint:
        fingerprint = _fingerprint(device["public_key_pem"])
    return DeviceOut(
        device_id=device["device_id"],
        user_id=device["user_id"],
        app_version=device["app_version"],
        enrolled_at=device["enrolled_at"],
        last_seen_at=device.get("last_seen_at"),
        metrics_reported_at=device.get("metrics_reported_at"),
        battery_percent=device.get("battery_percent"),
        storage_used_bytes=device.get("storage_used_bytes"),
        storage_total_bytes=device.get("storage_total_bytes"),
        public_key_fingerprint=fingerprint,
        revoked_at=device.get("revoked_at"),
        revoked_by=device.get("revoked_by"),
    )


@mobile_router.get("/config", response_model=MobileConfigOut)
def get_mobile_config(
    _user: CurrentUser = Depends(get_current_user),
    provider: RecordsProvider = Depends(get_provider),
) -> MobileConfigOut:
    settings = provider.get_mobile_settings()
    app_config = settings.get("app_config") or {}
    inspection = app_config.get("inspection") or {}
    cache_policy = settings.get("cache_policy") or {}

    if inspection.get("gps_required") is not True:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Stored mobile settings are incompatible with the mobile "
                "contract: app_config.inspection.gps_required must be true "
                f"(found {inspection.get('gps_required')!r})."
            ),
        )

    try:
        return MobileConfigOut(
            revision=settings["revision"],
            app={
                "minimum_version": app_config.get("minimum_supported_version", "0.0.0"),
                "android_update_url": app_config.get("android_update_url")
                or app_config.get("update_url"),
            },
            camera=app_config.get("camera") or {},
            field={
                "min_confidence": inspection.get("min_confidence"),
                "max_gps_accuracy_m": inspection.get("max_gps_accuracy_m"),
                "require_gps": inspection.get("gps_required"),
                "require_compass": inspection.get("compass_enabled"),
            },
            cache={
                "storage_quota_bytes": cache_policy.get("storage_quota_bytes"),
                "retention_days": cache_policy.get("verified_record_retention_days"),
                "purge_schedule": cache_policy.get("purge_schedule"),
                "encryption": cache_policy.get(
                    "encryption_policy", "sqlcipher-aes-gcm-v1"
                ),
            },
        )
    except ValidationError as exc:
        fields = ', '.join(
            '.'.join(str(part) for part in error['loc'])
            for error in exc.errors(include_url=False)
        )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Stored mobile settings are incompatible with the mobile "
                f"contract (fields: {fields})."
            ),
        ) from exc


@mobile_router.post("/devices/enroll", response_model=DeviceEnrollmentOut)
def enroll_device(
    body: DeviceEnrollment,
    user: CurrentUser = Depends(get_current_user),
    provider: RecordsProvider = Depends(get_provider),
) -> DeviceEnrollmentOut:
    fingerprint = _fingerprint(body.public_key_pem)
    device = provider.enroll_device(
        user.user_id,
        {
            "device_id": body.device_id,
            "public_key_pem": body.public_key_pem,
            "public_key_fingerprint": fingerprint,
            "app_version": body.app_version,
        },
    )
    if not device:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Device ID is already enrolled to another key/user or has been revoked.",
        )
    return DeviceEnrollmentOut(
        device_id=device["device_id"],
        public_key_fingerprint=fingerprint,
        enrolled_at=device["enrolled_at"],
    )


@mobile_router.post("/devices/metrics", status_code=status.HTTP_204_NO_CONTENT)
def report_device_metrics(
    body: DeviceMetrics,
    user: CurrentUser = Depends(get_current_user),
    provider: RecordsProvider = Depends(get_provider),
) -> None:
    device = provider.report_device_metrics(user.user_id, body.model_dump(exclude_none=True))
    if not device:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Device is not enrolled to this account or has been revoked.",
        )


@admin_mobile_router.get("/mobile-settings", response_model=MobileSettingsOut)
def read_mobile_settings(
    _admin: CurrentUser = Depends(require_admin),
    provider: RecordsProvider = Depends(get_provider),
) -> MobileSettingsOut:
    return MobileSettingsOut(**provider.get_mobile_settings())


@admin_mobile_router.put("/mobile-settings", response_model=MobileSettingsOut)
def update_mobile_settings(
    body: MobileSettingsUpdate,
    admin: CurrentUser = Depends(require_admin),
    provider: RecordsProvider = Depends(get_provider),
) -> MobileSettingsOut:
    row = provider.save_mobile_settings(
        body.app_config.model_dump(mode="json"),
        body.cache_policy.model_dump(mode="json"),
        admin.user_id,
    )
    return MobileSettingsOut(**row)


@admin_mobile_router.get("/mobile-settings/history", response_model=List[MobileSettingsOut])
def mobile_settings_history(
    limit: int = 50,
    _admin: CurrentUser = Depends(require_admin),
    provider: RecordsProvider = Depends(get_provider),
) -> List[MobileSettingsOut]:
    if limit < 1 or limit > 100:
        raise HTTPException(status_code=422, detail="limit must be between 1 and 100.")
    return [MobileSettingsOut(**row) for row in provider.list_mobile_settings_history(limit)]


@admin_mobile_router.get("/devices", response_model=List[DeviceOut])
def list_devices(
    _admin: CurrentUser = Depends(require_admin),
    provider: RecordsProvider = Depends(get_provider),
) -> List[DeviceOut]:
    return [_device_out(device) for device in provider.list_devices()]


@admin_mobile_router.post("/devices/{device_id}/revoke", status_code=status.HTTP_204_NO_CONTENT)
def revoke_device(
    device_id: str,
    admin: CurrentUser = Depends(require_admin),
    provider: RecordsProvider = Depends(get_provider),
) -> None:
    if not re.fullmatch(r"[A-Za-z0-9._:-]{8,128}", device_id):
        raise HTTPException(status_code=422, detail="Invalid device ID.")
    if not provider.revoke_device(device_id, admin.user_id):
        raise HTTPException(status_code=404, detail="Active device not found.")
