import base64
import binascii
import json
from datetime import datetime
from typing import List, Optional

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from .auth import CurrentUser, get_current_user
from .config import settings
from .providers import RecordsProvider, get_provider

router = APIRouter()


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


class SyncBatch(BaseModel):
    records: List[SyncRecord] = Field(max_length=500)


class SyncResponse(BaseModel):
    accepted: int


def _verify_registered_signature(record: SyncRecord, device: dict) -> None:
    if not record.signature:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="A registered device must sign every synced record.",
        )
    try:
        signature = base64.b64decode(record.signature, validate=True)
        public_key = serialization.load_pem_public_key(device["public_key_pem"].encode("ascii"))
        signed_data = json.dumps(
            record.model_dump(mode="json", exclude={"signature"}),
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode("utf-8")
        public_key.verify(signature, signed_data, ec.ECDSA(hashes.SHA256()))
    except (ValueError, binascii.Error, TypeError, InvalidSignature):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Device record signature is invalid.",
        ) from None


@router.post("", response_model=SyncResponse)
def sync_records(
    body: SyncBatch,
    provider: RecordsProvider = Depends(get_provider),
    user: CurrentUser = Depends(get_current_user),
) -> SyncResponse:
    records = []
    for record in body.records:
        device = provider.get_device(record.device_id) if record.device_id else None
        if not record.device_id and settings.REQUIRE_PROVISIONED_DEVICES:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Device enrollment is required before syncing.",
            )
        if record.device_id and device:
            if device["user_id"] != user.user_id or device.get("revoked_at"):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Device is not authorized to sync.",
                )
            _verify_registered_signature(record, device)
        elif record.signature:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="The signing device is not enrolled.",
            )
        elif settings.REQUIRE_PROVISIONED_DEVICES:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Device enrollment is required before syncing.",
            )

        payload = record.model_dump(exclude_none=True)
        signature = payload.pop("signature", None)
        if signature:
            payload["metadata_signature"] = signature
        payload["user_id"] = user.user_id
        records.append(payload)
    accepted = provider.insert_records(records) if records else 0
    return SyncResponse(accepted=accepted)
