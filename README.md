# Sapling Verification Admin Dashboard

A web dashboard and API for reviewing sapling observations submitted by the
Flutter mobile app. The frontend and backend deploy as separate Vercel
Services on one domain and share a Supabase database.

<img src="frontend/public/veriforest-logo.jpeg" alt="Veriforest logo"
     width="220" />

The Veriforest branding asset is served from
`frontend/public/veriforest-logo.jpeg`.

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
      "device_id": "optional-device-id",
      "client_record_id": "550e8400-e29b-41d4-a716-446655440000"
    }
  ]
}
```

The `records` array may contain up to 500 records. `device_id` is optional;
`confidence` must be between 0 and 100, latitude between -90 and 90, and
longitude between -180 and 180. Timestamps must be timezone-aware ISO 8601
values and cannot be more than five minutes in the future. A successful
response looks like:

```json
{"accepted": 1}
```

The endpoint requires a valid Supabase Auth user access token, but the user
does not need to be an admin. Flutter must never contain the Supabase
service-role key or JWT secret. Include a stable UUID `client_record_id` for
each inspection. Retries with the same ID and signed content are
deduplicated; reusing the ID for different content returns `409`. Legacy
records without an ID are deduplicated by their normalized signed content.
The `accepted` count may be zero when every record in a retry was already
stored.

The JSON body may be sent compressed with `Content-Encoding: gzip`; the API
limits compressed batches to 5 MB and expanded JSON to 10 MB. The compressed
body must still contain the same JSON batch schema.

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
| `POST` | `/api/v1/sync/uploads` | Supabase Auth user access token | Start a chunked media upload |
| `PUT` | `/api/v1/sync/uploads/{upload_id}/chunks/{index}` | Supabase Auth user access token | Upload one 5 MB-or-smaller chunk |
| `POST` | `/api/v1/sync/uploads/{upload_id}/complete` | Supabase Auth user access token | Verify SHA-256 and receive completion receipt |
| `POST` | `/api/v1/admin/login` | Email and password; account must be an admin | Obtain dashboard access token |
| `GET` | `/api/v1/admin/records` | Admin bearer token | List/filter observations |
| `GET` | `/api/v1/admin/records/{id}` | Admin bearer token | Get an observation |
| `PATCH` | `/api/v1/admin/records/{id}` | Admin bearer token | Correct its species |
| `DELETE` | `/api/v1/admin/records/{id}` | Admin bearer token | Soft-delete an observation |
| `GET` | `/api/v1/admin/stats` | Admin bearer token | Get dashboard statistics |
| `GET` | `/api/v1/admin/sync-health` | Admin bearer token | View seven-day sync traffic, retries, rejection, and review counts |
| `GET` / `POST` | `/api/v1/admin/boundaries` | Admin bearer token | List or add PostGIS inspection polygons |
| `PATCH` | `/api/v1/admin/boundaries/{id}` | Admin bearer token | Activate or deactivate a boundary |
| `GET` | `/api/v1/admin/spatial/clusters?radius_m=50` | Admin bearer token | Run PostGIS spatial clustering |
| `GET` | `/api/v1/admin/records/{id}/media/{image\|confidence_log\|gradcam}` | Admin bearer token | Download the attached opaque encrypted media |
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
                          (admin, mobile, and sync routers)
  admin/                  Auth, sync, records, mobile config/devices, stats, and export APIs
  requirements-admin.txt   Standalone backend dependencies
  requirements.txt        Vercel/backend dependencies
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

`backend/app.py` loads the local backend `.env`, mounts the admin router at
`/api/v1/admin`, the sync router at `/api/v1/sync`, and the mobile router at
`/api/v1/mobile`, and exposes `GET /health`. The fake provider stores data in
memory and starts empty. The local API docs are available at
`http://localhost:8000/docs`.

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
   the Supabase project. It adds admin/dashboard columns, enables PostGIS,
   creates the private `sync-media` Storage bucket, inspection-boundary and
   sync metadata tables, spatial indexes, and the `admins` allowlist table.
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
| `ADMIN_SYNC_MEDIA_BUCKET` | No | Defaults to `sync-media`; if changed, create/configure the same private bucket in the migration |
| `ADMIN_SYNC_MIN_CONFIDENCE` | No | Defaults to `70`; lower-confidence records enter the review queue |
| `ADMIN_SYNC_MAX_FUTURE_SKEW_SECONDS` | No | Defaults to `300`; rejects timestamps too far in the future |
| `ADMIN_SPATIAL_MATCH_RADIUS_M` | No | Defaults to `50`; PostGIS radius for historical location matching |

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

## Sync gateway, media recovery, and spatial review

The mobile API accepts JSON batches directly or gzip-compressed JSON batches.
Each uploaded inspection can include a stable `client_record_id` and optional
`image_sha256`, `confidence_log_sha256`, and `gradcam_sha256` values. Include
the relevant media digest in the signed record metadata. When a digest is
present, the server requires a completed matching upload before persisting the
inspection.

For each media file, generate a unique `upload_id` and call
`POST /api/v1/sync/uploads` with `client_record_id`, optional `device_id`,
`media_type` (`image`, `confidence_log`, or `gradcam`), the SHA-256 digest,
and byte length (1–50,000,000 bytes). Send each chunk as raw bytes with
`PUT /api/v1/sync/uploads/{upload_id}/chunks/{index}`; chunks are 5,000,000
bytes except the final chunk. Re-sending an identical chunk is safe; a
different body at an already-used chunk index conflicts. Complete with
`POST /api/v1/sync/uploads/{upload_id}/complete`. The response contains a
receipt only after all chunks are assembled and the complete byte stream
matches the declared digest. Keep local records until the subsequent batch
sync is accepted; a media receipt alone does not confirm that observation
metadata was stored.

Media is treated as opaque ciphertext and stored in a private Supabase
Storage bucket; the server does not hold decryption keys or claim to verify
that client bytes are actually encrypted. The server verifies the byte-level
SHA-256 against the digest covered by the device signature. Only admins can
download the stored files, and downloads remain encrypted. The Flutter client
must encrypt before upload, retain its keys locally, and decrypt only in an
authorized client/viewer.

`backend/admin/migrations.sql` creates a PostGIS `geography(Point, 4326)`
column and GIST index for records, a GIST-indexed polygon table, and RPCs for
containment checks (`ST_Covers`), historical matching (`ST_DWithin`), and
clustering (`ST_ClusterDBSCAN`). Add or activate/deactivate polygons from the
React Field map page using Polygon/MultiPolygon GeoJSON. Once at least one
active boundary exists, incoming records outside all active polygons are
flagged; below-threshold confidence records are also flagged. Both reasons
are visible in the review queue. Cluster radii use EPSG:3857 meter units and
are best suited to a regional field area.

The React admin exposes seven-day request/accept/retry/rejection/review and
media-upload/verified-byte metrics, boundary management, spatial clusters,
and downloads for encrypted media. This repository still does not contain the
Flutter app: the client must adopt the upload protocol, gzip option, stable
record IDs, signature fields, encryption, retry persistence, and receipt-based
queue cleanup.
`unique_sites` remains a rounded-coordinate approximation in dashboard
statistics; PostGIS matching and clustering are available separately.

## Mobile configuration, cache policy, and device lifecycle

The React admin now exposes **Mobile & devices**. Admin-only settings writes
are validated by Pydantic and appended to `mobile_settings_versions`; that
append-only row is the settings history and the migration trigger records an
audit event. Schema v1 currently permits:

- Camera JPEG quality 40–100 and maximum dimensions up to 4096×3072.
- Inspection confidence 0–100, GPS accuracy 1–1000 m, mandatory GPS, and an
  optional compass flag.
- An exact `x.y.z` minimum app version. Nonzero minimum versions require an
  HTTPS Android update URL; `0.0.0` may omit it.
- Storage quota 64 MiB–20 GiB, retention 0–3650 days (`0` means no automatic
  purge), and manual/daily/weekly schedule.
- Only `sqlcipher-aes-gcm-v1`. Admins cannot remotely choose a different
  algorithm or key. A future crypto migration needs a separate staged,
  recoverable migration and must not be enabled by changing this setting.

The admin API continues to store legacy `app_config`/`cache_policy` names.
`GET /api/v1/mobile/config` adapts those values to the canonical top-level
Flutter shape (`schema_version`, `revision`, `app`, `camera`, `field`, `cache`)
for an authenticated user. The canonical response is modeled as:

```json
{
  "schema_version": 1,
  "revision": 4,
  "app": {
    "minimum_version": "1.2.3",
    "android_update_url": "https://example.test/download"
  },
  "camera": {
    "jpeg_quality": 88,
    "max_width": 1920,
    "max_height": 1080
  },
  "field": {
    "min_confidence": 82,
    "max_gps_accuracy_m": 50,
    "require_gps": true,
    "require_compass": false
  },
  "cache": {
    "storage_quota_bytes": 536870912,
    "retention_days": 30,
    "purge_schedule": "daily",
    "encryption": "sqlcipher-aes-gcm-v1"
  }
}
```

The projection requires a revision >= 1 and GPS to be enabled. Existing
settings with `gps_required: false`, a nonzero minimum version without a valid
HTTPS update URL, or other incompatible values are not silently normalized;
the config endpoint returns `409 Conflict` until the settings are corrected.
Invalid admin updates are rejected and cannot replace the last server revision.
The Flutter project is maintained separately from this repository; it must
validate the canonical response and atomically cache only a complete valid
revision. Offline, it should continue with the last valid cached revision or
built-in safe defaults when no valid cache exists.

This API does not execute remote code or directly change camera parameters,
purge records, or block old app versions. Once the mobile client has a valid
minimum-version policy, it should compare the installed app version and show
an update-required screen with the provided URL when the installed version is
below the minimum. Cache policy is guidance for that client, not server-side
deletion.

Only a local record already confirmed synced and verified may become purge-eligible
after the configured retention period. Pending/unsynced records are never
purged. A missing photo does not make an otherwise eligible verified/synced
record pending; the client should purge metadata and any remaining photo
together according to its own safe storage transaction. If no eligible data
can be removed to satisfy quota, the client must preserve pending data and
show a clear storage warning. An offline device continues using the last
policy it received; newly published quota/retention changes take effect after
the next successful fetch. Local storage enforcement, usage reporting, and
purge transactions are implemented in the separately maintained Flutter
project, not represented by this API.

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
in lexical key order with compact separators and no extra whitespace. Include
`client_record_id` and each media SHA-256 field when present; omit optional
fields that were not supplied. The `signature` property is excluded. Serialize
timestamp as timezone-aware ISO-8601 (a UTC `Z` timestamp remains `Z`) and
numeric values as the parsed JSON numbers sent to the API.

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

Applying the migration in `backend/admin/migrations.sql` is required before
enabling sync uploads, PostGIS checks, or spatial admin endpoints with
Supabase. It adds user/signature/idempotency and media columns to
`sapling_records`, version history, device registry, audit tables/triggers,
sync metadata, and the private Storage bucket. Deploy the backend and
migration before publishing settings.
Deploy a compatible Flutter client before enabling
`ADMIN_REQUIRE_PROVISIONED_DEVICES=true`; the client, Android signing/release,
and store URL remain external prerequisites. No service-role key, admin
password, or signing private key belongs in Flutter.
