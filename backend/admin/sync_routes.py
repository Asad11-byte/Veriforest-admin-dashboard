import base64
import binascii
import gzip
import hashlib
import io
import json
import math
import zlib
from datetime import datetime, timedelta, timezone
from typing import List, Literal, Optional
from uuid import UUID

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field, ValidationError, field_validator

from .auth import CurrentUser, get_current_user, require_admin
from .config import settings
from .providers import (
    DuplicateSubmissionConflict,
    RecordsProvider,
    get_provider,
)

router = APIRouter()
admin_sync_router = APIRouter()

CHUNK_SIZE = 5_000_000
MAX_MEDIA_BYTES = 50_000_000
MAX_SYNC_BODY_BYTES = 5_000_000
MAX_SYNC_EXPANDED_BYTES = 10_000_000
HASH_PATTERN = r"^[a-fA-F0-9]{64}$"


class SyncRecord(BaseModel):
    species: str = Field(min_length=1, max_length=100)
    confidence: float = Field(ge=0, le=100)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    timestamp: datetime
    device_id: Optional[str] = Field(
        default=None,
        min_length=8,
        max_length=128,
        pattern=r"^[A-Za-z0-9._:-]+$",
    )
    signature: Optional[str] = Field(default=None, max_length=1024)
    client_record_id: Optional[UUID] = None
    image_sha256: Optional[str] = Field(default=None, pattern=HASH_PATTERN)
    confidence_log_sha256: Optional[str] = Field(default=None, pattern=HASH_PATTERN)
    gradcam_sha256: Optional[str] = Field(default=None, pattern=HASH_PATTERN)

    @field_validator("timestamp")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("timestamp must include a timezone.")
        return value


class SyncBatch(BaseModel):
    records: List[SyncRecord] = Field(max_length=500)


class SyncResponse(BaseModel):
    accepted: int


class MediaUploadStart(BaseModel):
    upload_id: UUID
    client_record_id: UUID
    device_id: Optional[str] = Field(
        default=None,
        min_length=8,
        max_length=128,
        pattern=r"^[A-Za-z0-9._:-]+$",
    )
    media_type: Literal["image", "confidence_log", "gradcam"]
    sha256: str = Field(pattern=HASH_PATTERN)
    total_bytes: int = Field(ge=1, le=MAX_MEDIA_BYTES)


class MediaUploadOut(BaseModel):
    upload_id: UUID
    client_record_id: UUID
    media_type: str
    total_chunks: int
    chunk_size: int
    status: str
    receipt: Optional[str] = None


async def _read_request_body(request: Request, limit: int, detail: str) -> bytes:
    content_length = request.headers.get("content-length")
    if content_length and content_length.isdigit() and int(content_length) > limit:
        raise HTTPException(status_code=413, detail=detail)
    chunks = bytearray()
    async for chunk in request.stream():
        if len(chunks) + len(chunk) > limit:
            raise HTTPException(status_code=413, detail=detail)
        chunks.extend(chunk)
    return bytes(chunks)


def _record_signed_data(record: SyncRecord) -> bytes:
    data = record.model_dump(mode="json", exclude={"signature"}, exclude_unset=True)
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode(
        "utf-8"
    )


def _verify_registered_signature(record: SyncRecord, device: dict) -> None:
    if not record.signature:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="A registered device must sign every synced record.",
        )
    try:
        signature = base64.b64decode(record.signature, validate=True)
        public_key = serialization.load_pem_public_key(device["public_key_pem"].encode("ascii"))
        public_key.verify(signature, _record_signed_data(record), ec.ECDSA(hashes.SHA256()))
    except (ValueError, binascii.Error, TypeError, InvalidSignature):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Device record signature is invalid.",
        ) from None


def _authorize_device(device_id: Optional[str], user_id: str, provider: RecordsProvider) -> None:
    device = provider.get_device(device_id) if device_id else None
    if not device_id and settings.REQUIRE_PROVISIONED_DEVICES:
        raise HTTPException(status_code=403, detail="Device enrollment is required before syncing.")
    if device_id and device and (
        device["user_id"] != user_id or device.get("revoked_at")
    ):
        raise HTTPException(status_code=403, detail="Device is not authorized to sync.")
    if device_id and not device and settings.REQUIRE_PROVISIONED_DEVICES:
        raise HTTPException(status_code=403, detail="Device enrollment is required before syncing.")


def _record_event(
    provider: RecordsProvider,
    user_id: str,
    device_id: Optional[str],
    outcome: str,
    accepted: int = 0,
    duplicates: int = 0,
    flagged: int = 0,
) -> None:
    provider.record_sync_event(
        {
            "user_id": user_id,
            "device_id": device_id,
            "outcome": outcome,
            "accepted": accepted,
            "duplicates": duplicates,
            "flagged": flagged,
        }
    )


async def _read_sync_batch(request: Request) -> SyncBatch:
    raw = await _read_request_body(
        request,
        MAX_SYNC_BODY_BYTES,
        "Sync request body exceeds the compressed size limit.",
    )
    encoding = request.headers.get("content-encoding", "identity").lower()
    if encoding == "gzip":
        try:
            with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
                raw = stream.read(MAX_SYNC_EXPANDED_BYTES + 1)
        except (gzip.BadGzipFile, EOFError, OSError, zlib.error):
            raise HTTPException(status_code=400, detail="Sync request is not a valid gzip stream.") from None
        if len(raw) > MAX_SYNC_EXPANDED_BYTES:
            raise HTTPException(status_code=413, detail="Expanded sync request exceeds the size limit.")
    elif encoding != "identity":
        raise HTTPException(status_code=415, detail="Only identity and gzip request encodings are supported.")
    try:
        return SyncBatch.model_validate_json(raw)
    except (ValidationError, ValueError):
        raise HTTPException(status_code=422, detail="Sync request JSON does not match the batch schema.") from None


@router.post("", response_model=SyncResponse)
async def sync_records(
    request: Request,
    provider: RecordsProvider = Depends(get_provider),
    user: CurrentUser = Depends(get_current_user),
) -> SyncResponse:
    try:
        body = await _read_sync_batch(request)
    except HTTPException:
        _record_event(provider, user.user_id, None, "rejected")
        raise
    records = []
    primary_device_id = body.records[0].device_id if body.records else None
    try:
        for record in body.records:
            _authorize_device(record.device_id, user.user_id, provider)
            device = provider.get_device(record.device_id) if record.device_id else None
            if device:
                _verify_registered_signature(record, device)
            elif record.signature:
                raise HTTPException(status_code=403, detail="The signing device is not enrolled.")

            now = datetime.now(timezone.utc)
            if record.timestamp > now + timedelta(seconds=settings.SYNC_MAX_FUTURE_SKEW_SECONDS):
                raise HTTPException(
                    status_code=422,
                    detail="Record timestamp is too far in the future.",
                )

            signed_data = _record_signed_data(record)
            client_record_id = str(record.client_record_id) if record.client_record_id else None
            payload = record.model_dump(exclude_none=True)
            signature = payload.pop("signature", None)
            payload.pop("client_record_id", None)
            if signature:
                payload["metadata_signature"] = signature
            payload["client_record_id"] = client_record_id
            payload["user_id"] = user.user_id
            payload["payload_hash"] = hashlib.sha256(signed_data).hexdigest()
            idempotency_basis = (
                f"{user.user_id}:{client_record_id}"
                if client_record_id
                else f"{user.user_id}:{signed_data.decode('utf-8')}"
            )
            payload["submission_key"] = hashlib.sha256(idempotency_basis.encode()).hexdigest()

            for media_type, field, path_field in (
                ("image", "image_sha256", "image_storage_path"),
                ("confidence_log", "confidence_log_sha256", "confidence_log_storage_path"),
                ("gradcam", "gradcam_sha256", "gradcam_storage_path"),
            ):
                digest = getattr(record, field)
                if digest:
                    if not client_record_id:
                        raise HTTPException(
                            status_code=422,
                            detail="client_record_id is required when the record references media.",
                        )
                    media = provider.get_completed_media(
                        user.user_id, client_record_id, media_type, digest.lower()
                    )
                    if not media:
                        raise HTTPException(
                            status_code=422,
                            detail=f"Completed {media_type} upload is missing or its hash does not match.",
                        )
                    payload[path_field] = media["object_path"]
                    payload[field] = digest.lower()

            spatial = provider.check_location(
                record.longitude, record.latitude, settings.SPATIAL_MATCH_RADIUS_M
            )
            reasons = []
            if record.confidence < settings.SYNC_MIN_CONFIDENCE:
                reasons.append("low_confidence")
            if spatial["has_boundaries"] and not spatial["inside_boundary"]:
                reasons.append("out_of_boundary")
            payload["flagged"] = bool(reasons)
            payload["flag_reason"] = ",".join(reasons) if reasons else None
            payload["historical_location_matches"] = spatial["historical_matches"]
            records.append(payload)

        accepted = provider.insert_records(records) if records else 0
        flagged_count = sum(bool(record.get("flagged")) for record in records)
        _record_event(
            provider,
            user.user_id,
            primary_device_id,
            "accepted",
            accepted=accepted,
            duplicates=len(records) - accepted,
            flagged=flagged_count,
        )
        return SyncResponse(accepted=accepted)
    except DuplicateSubmissionConflict:
        _record_event(provider, user.user_id, primary_device_id, "rejected")
        raise HTTPException(
            status_code=409,
            detail="client_record_id was already used for different signed data.",
        ) from None
    except HTTPException:
        _record_event(provider, user.user_id, primary_device_id, "rejected")
        raise


@router.post("/uploads", response_model=MediaUploadOut, status_code=201)
def start_media_upload(
    body: MediaUploadStart,
    provider: RecordsProvider = Depends(get_provider),
    user: CurrentUser = Depends(get_current_user),
) -> MediaUploadOut:
    _authorize_device(body.device_id, user.user_id, provider)
    total_chunks = math.ceil(body.total_bytes / CHUNK_SIZE)
    upload = {
        "upload_id": str(body.upload_id),
        "client_record_id": str(body.client_record_id),
        "device_id": body.device_id,
        "media_type": body.media_type,
        "sha256": body.sha256.lower(),
        "total_bytes": body.total_bytes,
        "chunk_size": CHUNK_SIZE,
        "total_chunks": total_chunks,
    }
    result = provider.create_media_upload(user.user_id, upload)
    if not result:
        raise HTTPException(status_code=409, detail="Upload ID conflicts with an existing upload.")
    return MediaUploadOut(
        upload_id=result["upload_id"],
        client_record_id=result["client_record_id"],
        media_type=result["media_type"],
        total_chunks=result["total_chunks"],
        chunk_size=result["chunk_size"],
        status=result["status"],
        receipt=result.get("object_path"),
    )


@router.put("/uploads/{upload_id}/chunks/{index}", status_code=204)
async def upload_media_chunk(
    upload_id: UUID,
    index: int,
    request: Request,
    provider: RecordsProvider = Depends(get_provider),
    user: CurrentUser = Depends(get_current_user),
) -> Response:
    upload = provider.get_media_upload(user.user_id, str(upload_id))
    if not upload:
        raise HTTPException(status_code=404, detail="Upload session not found.")
    if index < 0 or index >= upload["total_chunks"]:
        raise HTTPException(status_code=416, detail="Chunk index is outside the upload range.")
    expected_size = min(
        upload["chunk_size"], upload["total_bytes"] - index * upload["chunk_size"]
    )
    data = await _read_request_body(
        request, expected_size, "Chunk body exceeds the declared chunk size."
    )
    if len(data) != expected_size:
        raise HTTPException(status_code=422, detail="Chunk size does not match the upload manifest.")
    digest = hashlib.sha256(data).hexdigest()
    if not provider.put_media_chunk(user.user_id, str(upload_id), index, data, digest):
        raise HTTPException(
            status_code=409,
            detail="Chunk conflicts with a previously uploaded chunk or the session is closed.",
        )
    return Response(status_code=204)


@router.post("/uploads/{upload_id}/complete", response_model=MediaUploadOut)
def complete_media_upload(
    upload_id: UUID,
    provider: RecordsProvider = Depends(get_provider),
    user: CurrentUser = Depends(get_current_user),
) -> MediaUploadOut:
    result = provider.complete_media_upload(user.user_id, str(upload_id))
    if not result:
        raise HTTPException(status_code=404, detail="Upload session not found.")
    if result.get("error") == "chunks_incomplete":
        raise HTTPException(status_code=409, detail="One or more media chunks are missing.")
    if result.get("error") == "sha256_mismatch":
        raise HTTPException(status_code=422, detail="Completed media failed SHA-256 verification.")
    if result.get("error") == "media_conflict":
        raise HTTPException(
            status_code=409,
            detail="This record already has a different completed file for that media type.",
        )
    return MediaUploadOut(
        upload_id=result["upload_id"],
        client_record_id=result["client_record_id"],
        media_type=result["media_type"],
        total_chunks=result["total_chunks"],
        chunk_size=result["chunk_size"],
        status=result["status"],
        receipt=result.get("object_path"),
    )


@admin_sync_router.get("/sync-health")
def sync_health(
    limit: int = 100,
    provider: RecordsProvider = Depends(get_provider),
    _admin: CurrentUser = Depends(require_admin),
) -> dict:
    if limit < 1 or limit > 500:
        raise HTTPException(status_code=422, detail="limit must be between 1 and 500.")
    return provider.get_sync_health(limit)


@admin_sync_router.get("/records/{record_id}/media/{media_type}")
def download_record_media(
    record_id: str,
    media_type: Literal["image", "confidence_log", "gradcam"],
    provider: RecordsProvider = Depends(get_provider),
    _admin: CurrentUser = Depends(require_admin),
) -> Response:
    content = provider.download_record_media(record_id, media_type)
    if content is None:
        raise HTTPException(status_code=404, detail="Media file not found.")
    return Response(
        content=content,
        media_type="application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{media_type}.encrypted"'},
    )
