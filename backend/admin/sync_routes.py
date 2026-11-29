from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from .auth import CurrentUser, get_current_user
from .providers import RecordsProvider, get_provider

router = APIRouter()


class SyncRecord(BaseModel):
    species: str = Field(min_length=1, max_length=100)
    confidence: float = Field(ge=0, le=100)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    timestamp: datetime
    device_id: Optional[str] = None


class SyncBatch(BaseModel):
    records: List[SyncRecord] = Field(max_length=500)


class SyncResponse(BaseModel):
    accepted: int


@router.post("", response_model=SyncResponse)
def sync_records(
    body: SyncBatch,
    provider: RecordsProvider = Depends(get_provider),
    _user: CurrentUser = Depends(get_current_user),
) -> SyncResponse:
    records = [record.model_dump(exclude_none=True) for record in body.records]
    accepted = provider.insert_records(records) if records else 0
    return SyncResponse(accepted=accepted)
