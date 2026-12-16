from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from .auth import CurrentUser, require_admin
from .providers import RecordsProvider, get_provider

router = APIRouter()


class BoundaryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    geojson: Dict[str, Any]

class BoundaryUpdate(BaseModel):
    active: bool


@router.get("/boundaries")
def list_boundaries(
    provider: RecordsProvider = Depends(get_provider),
    _admin: CurrentUser = Depends(require_admin),
) -> List[dict]:
    return provider.list_boundaries()


@router.post("/boundaries", status_code=201)
def create_boundary(
    body: BoundaryCreate,
    admin: CurrentUser = Depends(require_admin),
    provider: RecordsProvider = Depends(get_provider),
) -> dict:
    if body.geojson.get("type") not in ("Polygon", "MultiPolygon"):
        raise HTTPException(status_code=422, detail="Boundary GeoJSON must be a Polygon or MultiPolygon.")
    try:
        return provider.create_boundary(body.name.strip(), body.geojson, admin.user_id)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from None


@router.patch("/boundaries/{boundary_id}")
def update_boundary(
    boundary_id: str,
    body: BoundaryUpdate,
    admin: CurrentUser = Depends(require_admin),
    provider: RecordsProvider = Depends(get_provider),
) -> dict:
    boundary = provider.update_boundary(boundary_id, body.active, admin.user_id)
    if not boundary:
        raise HTTPException(status_code=404, detail="Boundary not found.")
    return boundary


@router.get("/spatial/clusters")
def get_spatial_clusters(
    radius_m: float = Query(50, ge=5, le=5000),
    provider: RecordsProvider = Depends(get_provider),
    _admin: CurrentUser = Depends(require_admin),
) -> List[dict]:
    return provider.get_spatial_clusters(radius_m)
