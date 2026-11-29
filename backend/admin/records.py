from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from .auth import CurrentUser, require_admin
from .providers import RecordsProvider, get_provider
from .schemas import PaginatedRecords, RecordOut, RecordUpdate

router = APIRouter()


@router.get("/records", response_model=PaginatedRecords)
def list_records(
    species: Optional[str] = None,
    date_from: Optional[datetime] = None,
    date_to: Optional[datetime] = None,
    min_confidence: Optional[float] = Query(None, ge=0, le=100),
    flagged: Optional[bool] = None,
    min_lat: Optional[float] = None,
    max_lat: Optional[float] = None,
    min_lon: Optional[float] = None,
    max_lon: Optional[float] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
    provider: RecordsProvider = Depends(get_provider),
    _admin: CurrentUser = Depends(require_admin),
) -> PaginatedRecords:
    items, total = provider.list_records(
        species=species,
        date_from=date_from,
        date_to=date_to,
        min_confidence=min_confidence,
        flagged=flagged,
        min_lat=min_lat,
        max_lat=max_lat,
        min_lon=min_lon,
        max_lon=max_lon,
        page=page,
        page_size=page_size,
    )
    return PaginatedRecords(
        items=[RecordOut(**r) for r in items], total=total, page=page, page_size=page_size
    )


@router.get("/records/{record_id}", response_model=RecordOut)
def get_record(
    record_id: str,
    provider: RecordsProvider = Depends(get_provider),
    _admin: CurrentUser = Depends(require_admin),
) -> RecordOut:
    r = provider.get_record(record_id)
    if not r:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Record not found.")
    return RecordOut(**r)


@router.patch("/records/{record_id}", response_model=RecordOut)
def correct_record(
    record_id: str,
    body: RecordUpdate,
    provider: RecordsProvider = Depends(get_provider),
    _admin: CurrentUser = Depends(require_admin),
) -> RecordOut:
    r = provider.update_species(record_id, body.species, body.correction_note)
    if not r:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Record not found.")
    return RecordOut(**r)


@router.delete("/records/{record_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_record(
    record_id: str,
    provider: RecordsProvider = Depends(get_provider),
    _admin: CurrentUser = Depends(require_admin),
) -> None:
    ok = provider.soft_delete(record_id)
    if not ok:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Record not found.")
