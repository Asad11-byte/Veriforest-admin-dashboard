import csv
import io
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse

from .auth import CurrentUser, require_admin
from .providers import RecordsProvider, get_provider

router = APIRouter()

_FIELDS = [
    "id", "species", "confidence", "latitude", "longitude",
    "timestamp", "device_id", "flagged", "flag_reason",
]


@router.get("/export")
def export_records(
    species: Optional[str] = None,
    date_from: Optional[datetime] = None,
    date_to: Optional[datetime] = None,
    flagged: Optional[bool] = None,
    format: str = Query("csv", pattern="^(csv|geojson)$"),
    provider: RecordsProvider = Depends(get_provider),
    _admin: CurrentUser = Depends(require_admin),
) -> StreamingResponse:
    items, _ = provider.list_records(
        species=species, date_from=date_from, date_to=date_to, flagged=flagged,
        page=1, page_size=100_000,
    )

    if format == "geojson":
        import json

        features = [
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [r["longitude"], r["latitude"]]},
                "properties": {k: (str(r.get(k)) if isinstance(r.get(k), datetime) else r.get(k))
                               for k in _FIELDS if k not in ("latitude", "longitude")},
            }
            for r in items
        ]
        body = json.dumps({"type": "FeatureCollection", "features": features})
        return StreamingResponse(
            io.StringIO(body),
            media_type="application/geo+json",
            headers={"Content-Disposition": "attachment; filename=records.geojson"},
        )

    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=_FIELDS, extrasaction="ignore")
    writer.writeheader()
    for r in items:
        writer.writerow(r)
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=records.csv"},
    )
