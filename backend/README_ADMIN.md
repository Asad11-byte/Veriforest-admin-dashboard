# Admin API

Adds admin endpoints and a mobile record-sync endpoint to the FastAPI app.

## 1. Wire it into your existing `main.py`

```python
from admin.router import admin_router
from admin.sync_routes import router as sync_router
app.include_router(admin_router, prefix="/api/v1/admin", tags=["admin"])
app.include_router(sync_router, prefix="/api/v1/sync", tags=["sync"])
```

Copy the `admin/` folder into your existing backend project (next to
`main.py`). `app.py` in this zip is only a standalone runner for local
dev/testing of this module in isolation — you don't need it once
`admin_router` is mounted in your real app.

## 2. Install dependencies

```bash
pip install -r requirements-admin.txt
pip install -r requirements-dev.txt   # for running tests
```

## 3. Environment variables

| Variable | Required | Notes |
|---|---|---|
| `SUPABASE_URL` | yes (prod) | Your Supabase project URL |
| `SUPABASE_SERVICE_ROLE_KEY` | yes (prod) | Bypasses RLS; used server-side only |
| `SUPABASE_JWT_SECRET` | yes (prod) | Project Settings → API → JWT Secret |
| `ADMIN_RECORDS_TABLE` | no | Defaults to `sapling_records` |
| `ADMIN_USE_FAKE_PROVIDER` | no | Set `true` for local dev without Supabase |

## 4. Database migration

Run `admin/migrations.sql` against your Supabase project (SQL editor
or `psql`). It's additive: new nullable/defaulted columns on your
existing records table, plus a new `admins` table.

Add your first admin **after** they've signed up via Supabase Auth:

```sql
insert into admins (user_id, email) values ('<their-auth-uid>', '<their-email>');
```

## 5. Run it standalone (optional, for local dev)

```bash
ADMIN_USE_FAKE_PROVIDER=true uvicorn app:app --reload --port 8000
```

Swagger docs: http://localhost:8000/docs

## 6. Run tests

```bash
ADMIN_USE_FAKE_PROVIDER=true python -m pytest -v
```

Tests run against `FakeRecordsProvider` (in-memory), so no
Supabase credentials or network access are needed. They cover: listing
+ filters + pagination, record detail, species correction, soft
delete, non-admin 403s, stats aggregation, CSV/GeoJSON export, and JWT
decoding (valid/invalid/missing-subject).

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/v1/sync` | Submit a batch of mobile records |
| POST | `/login` | Email/password → JWT (via Supabase Auth) |
| GET | `/records` | Paginated, filterable (species, date range, confidence, flagged, bbox) |
| GET | `/records/{id}` | Single record |
| PATCH | `/records/{id}` | Correct a misclassified species |
| DELETE | `/records/{id}` | Soft delete (audit trail preserved) |
| GET | `/stats` | Totals, species breakdown, daily trend, flagged count |
| GET | `/export?format=csv\|geojson` | Streamed export of filtered records |
| GET/PUT | `/mobile-settings` | Read/publish validated mobile configuration and cache policy |
| GET | `/mobile-settings/history` | Immutable settings revisions |
| GET | `/devices` | List provisioned devices and reported metrics |
| POST | `/devices/{device_id}/revoke` | Revoke device; backend rejects subsequent identified sync |

The public authenticated mobile routes mounted at `/api/v1/mobile` are:
`GET /config`, `POST /devices/enroll`, and `POST /devices/metrics`. See the
root README's **Mobile configuration, cache policy, and device lifecycle**
section for request contracts, the P-256 record signature format, safe
offline behavior expected of the Flutter client, and staged rollout rules.
The Flutter source is not part of this workspace, so device-side config
caching, minimum-version UI, metrics collection, and purge enforcement remain
client integration work.

### Mobile sync

`POST /api/v1/sync` requires a Supabase Auth access token in the
`Authorization: Bearer <access_token>` header. It accepts up to 500 records
per request and writes them to the same `sapling_records` table used by the
admin API:

```json
{
  "records": [
    {
      "species": "kikar",
      "confidence": 95.5,
      "latitude": 31.5204,
      "longitude": 74.3587,
      "timestamp": "2026-11-29T10:43:25Z",
      "device_id": "optional-device-id"
    }
  ]
}
```

`device_id` is optional. The success response is `{"accepted": 1}`.

## Known simplifications (documented, not hidden)

- **Bounding-box filtering** uses plain lat/lon range comparisons, not
  PostGIS `ST_DWithin`. Fine for a bounding box; swap for an RPC
  function if you need true radius queries.
- **`unique_sites`** in `/stats` is approximated by rounding
  coordinates to ~100m and counting distinct pairs — there's no
  dedicated `sites` table yet.
- **Photo storage isn't wired up.** `image_url` is a column and the
  frontend has a slot for it, but nothing currently uploads an image
  on sync. Add that to the mobile app's sync payload + a Supabase
  Storage bucket if you want photos in the detail drawer.
- Run `admin/migrations.sql` before using the mobile settings/device APIs.
  Keep `ADMIN_REQUIRE_PROVISIONED_DEVICES=false` until the mobile client
  enrolls, signs records, and sends a device ID; then enable strict mode to
  prevent legacy device-less sync from bypassing per-device revocation.
