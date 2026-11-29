# Sapling Verification — Admin Dashboard

pass: 1-6;
Two folders:

- `backend/admin/` — FastAPI admin router (auth, records, stats,
  export) to mount into your existing `main.py`. See
  `backend/README_ADMIN.md`.
- `admin-web/` — React + Vite + TypeScript + Tailwind frontend. See
  `admin-web/README.md`.

## Quickest path to see it running

```bash
# Terminal 1 — backend, no real Supabase needed yet
cd backend
pip install -r requirements-admin.txt
ADMIN_USE_FAKE_PROVIDER=true uvicorn app:app --reload --port 8000

# Terminal 2 — frontend
cd admin-web
npm install
npm run dev
```

The fake provider has no seed data by default when run this way (only
the test suite seeds it) — you'll see empty states until you point it
at real Supabase, or add a seed call. To exercise the real path,
follow the "Environment variables" and "Database migration" sections
in `backend/README_ADMIN.md`.

## What's NOT included

- Photo upload on sync (the schema and UI have a slot for
  `image_url`, but nothing populates it yet)
- True PostGIS radius queries (bounding box only, see backend README)
- CI/deployment config
