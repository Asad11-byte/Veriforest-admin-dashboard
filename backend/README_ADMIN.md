# Admin API

Extends the existing FastAPI app with an admin router. Additive only —
does not touch `/api/v1/sync` or the mobile app's contract.

## 1. Wire it into your existing `main.py`

```python
from admin.router import admin_router
app.include_router(admin_router, prefix="/api/v1/admin", tags=["admin"])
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

All 15 tests run against `FakeRecordsProvider` (in-memory), so no
Supabase credentials or network access are needed. They cover: listing
+ filters + pagination, record detail, species correction, soft
delete, non-admin 403s, stats aggregation, CSV/GeoJSON export, and JWT
decoding (valid/invalid/missing-subject).

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| POST | `/login` | Email/password → JWT (via Supabase Auth) |
| GET | `/records` | Paginated, filterable (species, date range, confidence, flagged, bbox) |
| GET | `/records/{id}` | Single record |
| PATCH | `/records/{id}` | Correct a misclassified species |
| DELETE | `/records/{id}` | Soft delete (audit trail preserved) |
| GET | `/stats` | Totals, species breakdown, daily trend, flagged count |
| GET | `/export?format=csv\|geojson` | Streamed export of filtered records |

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
