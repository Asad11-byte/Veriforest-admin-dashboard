from collections import Counter
from fastapi import APIRouter, Depends

from .auth import CurrentUser, require_admin
from .providers import RecordsProvider, get_provider
from .schemas import SpeciesCount, StatsResponse, TimeBucket

router = APIRouter()

# Rounding lat/lon to ~100m precision to approximate a "site" without a
# dedicated sites table. Replace with a real site_id join once one exists.
_SITE_PRECISION = 3


@router.get("/stats", response_model=StatsResponse)
def get_stats(
    provider: RecordsProvider = Depends(get_provider),
    _admin: CurrentUser = Depends(require_admin),
) -> StatsResponse:
    # Pull everything (not paginated) for aggregation. Fine at the FYP data
    # scale; swap for SQL aggregate queries if the table grows large.
    items, total = provider.list_records(page=1, page_size=100_000)

    species_counter: Counter = Counter()
    day_counter: Counter = Counter()
    sites = set()
    flagged_count = 0

    for r in items:
        species_counter[r["species"]] += 1
        day = r["timestamp"].date().isoformat() if hasattr(r["timestamp"], "date") else str(r["timestamp"])[:10]
        day_counter[day] += 1
        sites.add((round(r["latitude"], _SITE_PRECISION), round(r["longitude"], _SITE_PRECISION)))
        if r.get("flagged"):
            flagged_count += 1

    return StatsResponse(
        total_records=total,
        flagged_records=flagged_count,
        species_breakdown=[
            SpeciesCount(species=s, count=c) for s, c in sorted(species_counter.items())
        ],
        trend=[TimeBucket(period=d, count=c) for d, c in sorted(day_counter.items())],
        unique_sites=len(sites),
    )
