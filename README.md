# Sapling Verification Admin Dashboard

A web dashboard and API for reviewing sapling observations submitted by the
Flutter mobile app. The frontend and backend deploy as separate Vercel
Services on one domain and share a Supabase database.

## How Flutter connects to the admin website

Flutter sends records to the **backend API**, not to the dashboard's React
pages. The production domain serves both: Vercel routes `/api/*` requests to
FastAPI and browser page requests to the frontend. The dashboard reads those
same stored records through its admin API.

```mermaid
flowchart LR
    Flutter["Flutter app"] -->|"Sign in / get access token"| Auth["Supabase Auth"]
    Flutter -->|"POST /api/v1/sync<br/>Bearer access token"| Vercel["Vercel production domain"]
    Browser["Admin user's browser"] -->|"Load dashboard"| Vercel
    Vercel -->|"Page routes"| Web["React + Vite static assets"]
    Browser -->|"/api/v1/admin/*<br/>admin access token"| Vercel
    Vercel -->|"/api/*"| API["FastAPI backend"]
    API -->|"Verify JWT"| Auth
    API -->|"Insert and query observations"| DB[("Supabase<br/>sapling_records")]
    DB -->|"Records and stats"| API
    API -->|"HTTP API response"| Browser
```

### Flutter sync request

Configure Flutter with the stable production origin, for example
`https://your-production-domain.vercel.app`, then call:

```text
POST {API_BASE_URL}/api/v1/sync
Authorization: Bearer <Supabase Auth access token>
Content-Type: application/json
```

Example request:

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

The `records` array may contain up to 500 records. `device_id` is optional;
`confidence` must be between 0 and 100, latitude between -90 and 90, and
longitude between -180 and 180. Timestamps should be ISO 8601. A successful
response looks like:

```json
{"accepted": 1}
```

The endpoint requires a valid Supabase Auth user access token, but the user
does not need to be an admin. Flutter must never contain the Supabase
service-role key or JWT secret. The endpoint currently does not support
idempotency keys, so retrying a request whose response was lost can create
duplicate records.

Flutter should obtain the access token from the signed-in Supabase session
and send it with the request. For example, using the `supabase_flutter` and
`http` packages:

```dart
final session = Supabase.instance.client.auth.currentSession;
final accessToken = session?.accessToken;
if (accessToken == null) {
  throw StateError('Sign in before syncing records.');
}

final response = await http.post(
  Uri.parse('$apiBaseUrl/api/v1/sync'),
  headers: {
    'Authorization': 'Bearer $accessToken',
    'Content-Type': 'application/json',
  },
  body: jsonEncode({'records': records}),
);

if (response.statusCode == 401) {
  // Refresh/re-authenticate with Supabase, then retry according to app policy.
  throw StateError('The Supabase session is no longer valid.');
}
if (response.statusCode < 200 || response.statusCode >= 300) {
  throw Exception('Sync failed (${response.statusCode}): ${response.body}');
}

final accepted = (jsonDecode(response.body) as Map<String, dynamic>)['accepted'] as int;
```

`apiBaseUrl` is the production origin only, such as
`https://your-production-domain.vercel.app`; do not append
`/api/v1/admin`. If the app already uses Dio or another HTTP client, use its
equivalent request method and headers.

### Dashboard access

Admin users sign in through the dashboard. The frontend calls
`POST /api/v1/admin/login` with the admin's Supabase Auth email and password.
The account must also be listed in the `admins` table. The dashboard then uses
the returned bearer token for `/api/v1/admin/records`, `/stats`, and related
admin operations. This is separate from Flutter's mobile sync authentication.

## API overview

| Method | Path | Authentication | Purpose |
|---|---|---|---|
| `POST` | `/api/v1/sync` | Supabase Auth user access token | Submit mobile observations |
| `POST` | `/api/v1/admin/login` | Email and password; account must be an admin | Obtain dashboard access token |
| `GET` | `/api/v1/admin/records` | Admin bearer token | List/filter observations |
| `GET` | `/api/v1/admin/records/{id}` | Admin bearer token | Get an observation |
| `PATCH` | `/api/v1/admin/records/{id}` | Admin bearer token | Correct its species |
| `DELETE` | `/api/v1/admin/records/{id}` | Admin bearer token | Soft-delete an observation |
| `GET` | `/api/v1/admin/stats` | Admin bearer token | Get dashboard statistics |
| `GET` | `/api/v1/admin/export?format=csv` | Admin bearer token | Export records as CSV or GeoJSON |
| `GET` | `/api/v1/admin/mobile-settings` | Admin bearer token | Read the active app/cache settings |
| `PUT` | `/api/v1/admin/mobile-settings` | Admin bearer token | Publish a validated, audited settings revision |
| `GET` | `/api/v1/admin/mobile-settings/history` | Admin bearer token | Read settings revision history |
| `GET` | `/api/v1/admin/devices` | Admin bearer token | List enrolled devices and last reported metrics |
| `POST` | `/api/v1/admin/devices/{device_id}/revoke` | Admin bearer token | Revoke an enrolled device |
| `GET` | `/api/v1/mobile/config` | Supabase user bearer token | Fetch active app/cache settings |
| `POST` | `/api/v1/mobile/devices/enroll` | Supabase user bearer token | Bind a P-256 public key to the user/device |
| `POST` | `/api/v1/mobile/devices/metrics` | Supabase user bearer token | Report app version and opt-in battery/storage metrics |
| `GET` | `/health` | None | Check backend availability |

## Project layout

```text
frontend/                 React, Vite, TypeScript admin website
backend/
  app.py                  FastAPI app and API route mounting
  admin/                  Auth, sync, records, mobile config/devices, stats, and export APIs
  requirements.txt        Vercel backend dependencies
  admin/migrations.sql    Supabase schema additions
vercel.json               Vercel frontend/backend services and routing
```

## Local development

### Backend

In a terminal:

```powershell
cd backend
python -m pip install -r requirements-admin.txt
$env:ADMIN_USE_FAKE_PROVIDER = "true"
python -m uvicorn app:app --reload --port 8000
```

The fake provider stores data in memory and starts empty. The local API docs
are available at `http://localhost:8000/docs`.

### Frontend

In another terminal:

```powershell
cd frontend
Copy-Item .env.example .env
npm install
npm run dev
```

The example frontend environment points to the local backend admin API at
`http://localhost:8000/api/v1/admin`.

### Tests

From `backend/`:

```powershell
python -m pip install -r requirements-dev.txt
$env:ADMIN_USE_FAKE_PROVIDER = "true"
python -m pytest -v
```

## Supabase setup

The backend uses Supabase Auth to verify access tokens and a server-side
service-role key to write/read the records table.

1. Ensure the existing `sapling_records` table has the observation fields
   `species`, `confidence`, `latitude`, `longitude`, and `timestamp`.
2. Run [`backend/admin/migrations.sql`](backend/admin/migrations.sql) against
   the Supabase project. It adds admin/dashboard columns and creates the
   `admins` allowlist table.
3. Create dashboard admin users in Supabase Auth, then add their user IDs and
   emails to `admins`.

Configure these values as **Vercel project environment variables** for the
backend. Do not commit credentials or put server secrets in Flutter:

| Variable | Required | Notes |
|---|---|---|
| `SUPABASE_URL` | Yes | Supabase project URL |
| `SUPABASE_SERVICE_ROLE_KEY` | Yes | Server-only; bypasses RLS |
| `SUPABASE_JWT_SECRET` | Yes for legacy HS256 JWTs | Used by the server to verify Supabase tokens |
| `ADMIN_RECORDS_TABLE` | No | Defaults to `sapling_records` |
| `ADMIN_USE_FAKE_PROVIDER` | No | Leave unset or set to `false` in production |
| `ADMIN_REQUIRE_PROVISIONED_DEVICES` | No | Defaults to `false` for staged rollout; set `true` after the mobile client is upgraded |
| `ADMIN_MOBILE_DEVICES_TABLE` | No | Defaults to `mobile_devices` |
| `ADMIN_MOBILE_SETTINGS_TABLE` | No | Defaults to `mobile_settings_versions` |

## Deploy frontend and backend together on Vercel

1. Import the repository into Vercel and set **Root Directory** to the
   repository root.
2. Keep the root [`vercel.json`](vercel.json). It declares the Vite frontend
   and FastAPI backend as separate Vercel Services. The top-level rewrites
   route `/api/*` to FastAPI and all other paths to the frontend.
3. Add the Supabase environment variables listed above in Vercel Project
   Settings. Apply the database migration before using the live API.
4. Deploy. Use the stable production domain as Flutter's `API_BASE_URL`;
   append `/api/v1/sync` for record uploads.

For example, if the production domain is
`https://your-production-domain.vercel.app`, Flutter calls
`https://your-production-domain.vercel.app/api/v1/sync`. The API and website
use the same domain; Flutter posts to the API route, not to the website page.

## Current limitations

- Sync retries are not idempotent; an ambiguous network failure may result in
  a duplicate insert if the same batch is retried.
- Photo uploads are not implemented. `image_url` is available to the
  dashboard, but sync does not currently upload photos.
- Map bounding-box filtering uses latitude/longitude comparisons rather than
  PostGIS radius queries. `unique_sites` is an approximation based on rounded
  coordinates.

## Mobile configuration, cache policy, and device lifecycle

The React admin now exposes **Mobile & devices**. Admin-only settings writes
are validated by Pydantic and appended to `mobile_settings_versions`; that
append-only row is the settings history and the migration trigger records an
audit event. Schema v1 currently permits:

- Camera JPEG quality 40–100 and maximum dimensions up to 4096×3072.
- Inspection confidence 0–100, GPS accuracy 1–1000 m, and GPS/compass flags.
- A `major.minor.patch` minimum app version. A non-default minimum requires
  an explicit HTTPS Android update/store URL.
- Storage quota 64 MiB–20 GiB, retention 0–3650 days (`0` means no automatic
  purge), and manual/daily/weekly schedule.
- Only `sqlcipher-aes-gcm-v1`. Admins cannot remotely choose a different
  algorithm or key. A future crypto migration needs a separate staged,
  recoverable migration and must not be enabled by changing this setting.

`GET /api/v1/mobile/config` returns the active schema, both policy objects,
revision, and publish metadata to an authenticated user. Invalid updates are
rejected and cannot replace the last server revision. This API does not
execute remote code or directly change camera parameters, purge records, or
block old app versions. The Flutter client is not in this repository; it
must validate a response and atomically cache only a complete valid revision.
When offline, it should continue with the last valid cached revision, or
built-in safe defaults when no valid cache exists. If it cannot fetch the
minimum-version policy, it must not strand the user; use the last valid policy
or defaults. Once a valid minimum is known, the app must compare its version,
show an update-required screen and use the provided URL when below minimum.
These Flutter behaviors are a required follow-up, not implemented here.

Cache policy is guidance for that client, not server-side deletion. Only a
local record already confirmed synced and verified may become purge-eligible
after the configured retention period. Pending/unsynced records are never
purged. A missing photo does not make an otherwise eligible verified/synced
record pending; the client should purge metadata and any remaining photo
together according to its own safe storage transaction. If no eligible data
can be removed to satisfy quota, the client must preserve pending data and
show a clear storage warning. An offline device continues using the last
policy it received; newly published quota/retention changes take effect after
the next successful fetch. Local storage enforcement, usage reporting, and
purge transactions require the absent Flutter project and are not represented
as implemented by this API.

### Device API and rollout behavior

An authenticated client enrolls with
`POST /api/v1/mobile/devices/enroll`:

```json
{
  "device_id": "installation-generated-id",
  "public_key_pem": "-----BEGIN PUBLIC KEY----- ...",
  "app_version": "1.2.0"
}
```

Only P-256 EC public keys are accepted. Device ID is unique; an existing
enrollment cannot silently replace its user or key, and a revoked device
cannot re-enroll under the same ID. The response exposes the key fingerprint,
not the public key. Registered sync records must carry `device_id` and a
base64 ECDSA/SHA-256 `signature`; the API verifies against the stored
enrollment key and ignores no client-supplied key because sync has no public
key field. Sign the UTF-8 JSON serialization of the record fields
`confidence`, `device_id`, `latitude`, `longitude`, `species`, and `timestamp`
in lexical key order with compact separators and no extra whitespace. Preserve
the submitted ISO-8601 timestamp string exactly through the signing
serialization; for example, the server preserves a UTC `Z` timestamp as `Z`.
The signature property itself is excluded.

For rollout compatibility, `ADMIN_REQUIRE_PROVISIONED_DEVICES` defaults to
`false`: legacy device-less or unknown-device records can still sync. Once a
client release enrolls devices and signs records, set it to `true`; then every
sync record must identify an enrolled active device. Revocation of an
identified registered device is enforced at the backend immediately and
rejects subsequent sync. A device revoked while offline learns of this on
reconnect; the server rejects the sync and the device must retain its pending
local records for authorized recovery. Revocation never erases local records.
Before strict mode is enabled, legacy clients that omit their ID cannot be
securely distinguished or revoked individually.

Metrics are sent through
`POST /api/v1/mobile/devices/metrics`, authenticated and bound to the
enrolled user/device. The request accepts app version, optional battery
percentage, storage used bytes, and total storage bytes. The client should
send only on an explicit app interaction or a normal foreground sync (not
background polling); this server endpoint does not initiate tracking. The
admin UI shows metrics with the last device report time and key fingerprint.

Applying the additive migration in `backend/admin/migrations.sql` is required
before enabling the new endpoints with Supabase. It adds user/signature
columns to `sapling_records`, version history, device registry, and audit
tables/triggers. Deploy the backend and migration before publishing settings.
Deploy a compatible Flutter client before enabling
`ADMIN_REQUIRE_PROVISIONED_DEVICES=true`; the client, Android signing/release,
and store URL remain external prerequisites. No service-role key, admin
password, or signing private key belongs in Flutter.
