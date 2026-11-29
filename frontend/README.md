# Admin Web

React + Vite + TypeScript + Tailwind admin panel for reviewing synced
sapling verification records.

Note: built with plain Tailwind components rather than the shadcn/ui
CLI (which needs to be scaffolded interactively) — same visual
approach, hand-written components instead.

## Setup

```bash
npm install
cp .env.example .env   # then set VITE_API_BASE_URL if not localhost:8000
npm run dev
```

Opens on http://localhost:5173. Requires the backend admin API
running (see `../backend/README_ADMIN.md`) at the URL in `.env`.

## Build

```bash
npm run build      # outputs to dist/
npm run preview    # serve the production build locally
```

## Pages

- `/login` — email/password against Supabase Auth (via the backend)
- `/dashboard` — stat cards + species breakdown + trend chart
- `/records` — filterable, paginated table; row click opens a detail
  drawer with a "correct species" action and CSV/GeoJSON export
- `/map` — all records plotted, color-coded by species

## Auth

JWT is stored in `localStorage` (see `src/lib/api.ts`). A 401 from any
request clears it and redirects to `/login`. For production, consider
moving to an httpOnly cookie issued by the backend instead — that
needs a small backend change (set-cookie on `/login`) not included
here to keep the login contract simple for local dev.
