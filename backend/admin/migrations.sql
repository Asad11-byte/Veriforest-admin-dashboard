-- Admin module migration.
-- Assumes the sapling records table (default name: sapling_records)
-- already exists, matching the mobile app's sync contract:
--   species, confidence, latitude, longitude, timestamp
-- Rename the table below if yours differs, or set ADMIN_RECORDS_TABLE.

create schema if not exists extensions;
create extension if not exists postgis with schema extensions;
set search_path = public, extensions;

-- 1. Columns the admin panel needs, added additively (won't break sync)
alter table sapling_records
  add column if not exists flagged boolean not null default false,
  add column if not exists flag_reason text,
  add column if not exists is_deleted boolean not null default false,
  add column if not exists correction_note text,
  add column if not exists corrected_at timestamptz,
  add column if not exists image_url text,
  add column if not exists device_id text,
  add column if not exists user_id uuid references auth.users(id),
  add column if not exists metadata_signature text,
  add column if not exists client_record_id uuid,
  add column if not exists submission_key text,
  add column if not exists payload_hash text,
  add column if not exists image_sha256 text,
  add column if not exists confidence_log_sha256 text,
  add column if not exists gradcam_sha256 text,
  add column if not exists image_storage_path text,
  add column if not exists confidence_log_storage_path text,
  add column if not exists gradcam_storage_path text,
  add column if not exists historical_location_matches integer not null default 0,
  add column if not exists location geography(Point, 4326);

-- 2. Whitelist of admin users. A user must exist in Supabase Auth AND
--    have a row here to pass requests through /api/v1/admin/*.
create table if not exists admins (
  user_id uuid primary key references auth.users(id) on delete cascade,
  email text not null,
  created_at timestamptz not null default now()
);

-- 3. Helpful indexes for the filters the admin API supports
create index if not exists idx_sapling_records_species on sapling_records(species);
create index if not exists idx_sapling_records_timestamp on sapling_records(timestamp);
create index if not exists idx_sapling_records_flagged on sapling_records(flagged) where flagged = true;
create index if not exists idx_sapling_records_latlon on sapling_records(latitude, longitude);
create unique index if not exists idx_sapling_records_submission_key
  on sapling_records(submission_key);
create unique index if not exists idx_sapling_records_user_client_id
  on sapling_records(user_id, client_record_id)
  where user_id is not null and client_record_id is not null;
create index if not exists idx_sapling_records_location_gist
  on sapling_records using gist(location);

create or replace function set_sapling_record_location()
returns trigger language plpgsql set search_path = public, extensions as $$
begin
  if new.latitude is not null and new.longitude is not null then
    new.location := ST_SetSRID(ST_MakePoint(new.longitude::double precision, new.latitude::double precision), 4326)::geography;
  end if;
  return new;
end;
$$;

drop trigger if exists sapling_record_location_update on sapling_records;
create trigger sapling_record_location_update
  before insert or update of latitude, longitude on sapling_records
  for each row execute function set_sapling_record_location();

update sapling_records
set location = ST_SetSRID(ST_MakePoint(longitude::double precision, latitude::double precision), 4326)::geography
where latitude is not null and longitude is not null and location is null;

-- 4. Versioned mobile settings. Each immutable row is both configuration
-- history and an audit record. Clients must validate before replacing cache.
create table if not exists mobile_settings_versions (
  id bigserial primary key,
  app_config jsonb not null,
  cache_policy jsonb not null,
  actor_id uuid not null references auth.users(id),
  created_at timestamptz not null default now()
);

-- 5. Device keys and revocation state are server-authoritative.
create table if not exists mobile_devices (
  device_id text primary key check (length(device_id) between 8 and 128),
  user_id uuid not null references auth.users(id) on delete cascade,
  public_key_pem text not null,
  public_key_fingerprint text not null,
  app_version text not null,
  enrolled_at timestamptz not null default now(),
  last_seen_at timestamptz,
  metrics_reported_at timestamptz,
  battery_percent double precision check (battery_percent between 0 and 100),
  storage_used_bytes bigint check (storage_used_bytes >= 0),
  storage_total_bytes bigint check (storage_total_bytes > 0),
  revoked_at timestamptz,
  revoked_by uuid references auth.users(id)
);

create table if not exists admin_audit_log (
  id bigserial primary key,
  actor_id uuid references auth.users(id),
  action text not null,
  entity_type text not null,
  entity_id text,
  created_at timestamptz not null default now()
);

create or replace function audit_mobile_settings_insert()
returns trigger language plpgsql security definer set search_path = public as $$
begin
  insert into admin_audit_log (actor_id, action, entity_type, entity_id)
  values (new.actor_id, 'mobile_settings_updated', 'mobile_settings', new.id::text);
  return new;
end;
$$;

drop trigger if exists mobile_settings_audit_insert on mobile_settings_versions;
create trigger mobile_settings_audit_insert
  after insert on mobile_settings_versions
  for each row execute function audit_mobile_settings_insert();

create or replace function audit_mobile_device_changes()
returns trigger language plpgsql security definer set search_path = public as $$
begin
  if tg_op = 'INSERT' then
    insert into admin_audit_log (actor_id, action, entity_type, entity_id)
    values (new.user_id, 'device_enrolled', 'mobile_device', new.device_id);
  elsif old.revoked_at is null and new.revoked_at is not null then
    insert into admin_audit_log (actor_id, action, entity_type, entity_id)
    values (new.revoked_by, 'device_revoked', 'mobile_device', new.device_id);
  end if;
  return new;
end;
$$;

drop trigger if exists mobile_device_audit_changes on mobile_devices;
create trigger mobile_device_audit_changes
  after insert or update on mobile_devices
  for each row execute function audit_mobile_device_changes();

alter table mobile_settings_versions enable row level security;
alter table mobile_devices enable row level security;
alter table admin_audit_log enable row level security;

-- 7. Offline sync gateway metadata and private media storage.
create table if not exists sync_upload_sessions (
  upload_id uuid primary key,
  user_id uuid not null references auth.users(id) on delete cascade,
  client_record_id uuid not null,
  device_id text,
  media_type text not null check (media_type in ('image', 'confidence_log', 'gradcam')),
  sha256 text not null check (sha256 ~ '^[0-9a-f]{64}$'),
  total_bytes bigint not null check (total_bytes between 1 and 50000000),
  chunk_size integer not null check (chunk_size = 5000000),
  total_chunks integer not null check (total_chunks between 1 and 10),
  status text not null default 'uploading'
    check (status in ('uploading', 'completed', 'failed')),
  object_path text,
  created_at timestamptz not null default now(),
  completed_at timestamptz
);

create table if not exists sync_upload_chunks (
  upload_id uuid not null references sync_upload_sessions(upload_id) on delete cascade,
  chunk_index integer not null check (chunk_index >= 0),
  sha256 text not null check (sha256 ~ '^[0-9a-f]{64}$'),
  total_bytes integer not null check (total_bytes between 1 and 5000000),
  object_path text not null,
  created_at timestamptz not null default now(),
  primary key (upload_id, chunk_index)
);

create table if not exists sync_uploaded_media (
  user_id uuid not null references auth.users(id) on delete cascade,
  client_record_id uuid not null,
  media_type text not null check (media_type in ('image', 'confidence_log', 'gradcam')),
  sha256 text not null check (sha256 ~ '^[0-9a-f]{64}$'),
  total_bytes bigint not null check (total_bytes between 1 and 50000000),
  object_path text not null,
  created_at timestamptz not null default now(),
  primary key (user_id, client_record_id, media_type)
);

create table if not exists sync_events (
  id bigserial primary key,
  user_id uuid references auth.users(id) on delete set null,
  device_id text,
  outcome text not null check (outcome in ('accepted', 'rejected')),
  accepted integer not null default 0 check (accepted >= 0),
  duplicates integer not null default 0 check (duplicates >= 0),
  flagged integer not null default 0 check (flagged >= 0),
  created_at timestamptz not null default now()
);

create index if not exists idx_sync_events_created_at on sync_events(created_at desc);
create index if not exists idx_sync_upload_sessions_user on sync_upload_sessions(user_id, created_at desc);

alter table sync_upload_sessions enable row level security;
alter table sync_upload_chunks enable row level security;
alter table sync_uploaded_media enable row level security;
alter table sync_events enable row level security;

insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('sync-media', 'sync-media', false, 50000000, array['application/octet-stream'])
on conflict (id) do update set public = false, file_size_limit = 50000000;

-- 8. Admin-managed polygons and PostGIS sync/spatial operations.
create table if not exists inspection_boundaries (
  id uuid primary key default gen_random_uuid(),
  name text not null check (length(name) between 1 and 120),
  geom geometry(MultiPolygon, 4326) not null,
  active boolean not null default true,
  created_by uuid references auth.users(id),
  created_at timestamptz not null default now()
);
create index if not exists idx_inspection_boundaries_geom_gist
  on inspection_boundaries using gist(geom);
alter table inspection_boundaries enable row level security;

create or replace function audit_inspection_boundary_insert()
returns trigger language plpgsql security definer set search_path = public as $$
begin
  insert into admin_audit_log (actor_id, action, entity_type, entity_id)
  values (new.created_by, 'inspection_boundary_created', 'inspection_boundary', new.id::text);
  return new;
end;
$$;

drop trigger if exists inspection_boundary_audit_insert on inspection_boundaries;
create trigger inspection_boundary_audit_insert
  after insert on inspection_boundaries
  for each row execute function audit_inspection_boundary_insert();

create or replace function admin_check_location(
  p_longitude double precision,
  p_latitude double precision,
  p_radius_m double precision
)
returns jsonb language plpgsql security definer set search_path = public, extensions as $$
declare
  v_point geography;
  v_has_boundaries boolean;
  v_inside_boundary boolean;
  v_historical_matches integer;
begin
  v_point := ST_SetSRID(ST_MakePoint(p_longitude, p_latitude), 4326)::geography;
  select count(*) > 0,
         coalesce(bool_or(ST_Covers(b.geom, v_point::geometry)), false)
    into v_has_boundaries, v_inside_boundary
    from inspection_boundaries b where b.active;
  select count(*) into v_historical_matches
    from sapling_records r
    where r.location is not null
      and not r.is_deleted
      and ST_DWithin(r.location, v_point, p_radius_m);
  return jsonb_build_object(
    'has_boundaries', v_has_boundaries,
    'inside_boundary', v_inside_boundary,
    'historical_matches', v_historical_matches
  );
end;
$$;

create or replace function admin_list_boundaries()
returns jsonb language sql security definer set search_path = public, extensions as $$
  select coalesce(
    jsonb_agg(jsonb_build_object(
      'id', b.id,
      'name', b.name,
      'geojson', ST_AsGeoJSON(b.geom)::jsonb,
      'active', b.active,
      'created_at', b.created_at
    ) order by b.created_at desc),
    '[]'::jsonb
  )
  from inspection_boundaries b;
$$;

create or replace function admin_set_boundary_active(
  p_boundary_id uuid,
  p_active boolean,
  p_actor_id uuid
)
returns jsonb language plpgsql security definer set search_path = public, extensions as $$
declare
  v_previous boolean;
begin
  select active into v_previous
    from inspection_boundaries where id = p_boundary_id for update;
  if not found then
    return null;
  end if;
  if v_previous is distinct from p_active then
    update inspection_boundaries set active = p_active where id = p_boundary_id;
    insert into admin_audit_log (actor_id, action, entity_type, entity_id)
    values (
      p_actor_id,
      case when p_active then 'inspection_boundary_activated' else 'inspection_boundary_deactivated' end,
      'inspection_boundary',
      p_boundary_id::text
    );
  end if;
  return (
    select jsonb_build_object(
      'id', id, 'name', name, 'geojson', ST_AsGeoJSON(geom)::jsonb,
      'active', active, 'created_at', created_at
    )
    from inspection_boundaries where id = p_boundary_id
  );
end;
$$;

create or replace function admin_create_boundary(
  p_name text,
  p_geojson text,
  p_actor_id uuid
)
returns jsonb language plpgsql security definer set search_path = public, extensions as $$
declare
  v_geom geometry;
  v_id uuid;
begin
  if length(trim(p_name)) not between 1 and 120 then
    raise exception 'Boundary name must be between 1 and 120 characters.';
  end if;
  v_geom := ST_GeomFromGeoJSON(p_geojson);
  if ST_GeometryType(v_geom) not in ('ST_Polygon', 'ST_MultiPolygon')
     or ST_IsEmpty(v_geom) or not ST_IsValid(v_geom)
     or ST_NPoints(v_geom) > 10000
     or ST_XMin(ST_Envelope(v_geom)) < -180
     or ST_XMax(ST_Envelope(v_geom)) > 180
     or ST_YMin(ST_Envelope(v_geom)) < -90
     or ST_YMax(ST_Envelope(v_geom)) > 90 then
    raise exception 'Boundary must be a valid Polygon or MultiPolygon with at most 10000 points.';
  end if;
  insert into inspection_boundaries (name, geom, created_by)
  values (
    trim(p_name),
    ST_Multi(ST_SetSRID(v_geom, 4326))::geometry(MultiPolygon, 4326),
    p_actor_id
  )
  returning id into v_id;
  return (
    select jsonb_build_object(
      'id', id, 'name', name, 'geojson', ST_AsGeoJSON(geom)::jsonb,
      'active', active, 'created_at', created_at
    )
    from inspection_boundaries where id = v_id
  );
end;
$$;

create or replace function admin_spatial_clusters(p_radius_m double precision default 50)
returns jsonb language sql security definer set search_path = public, extensions as $$
  with clustered as (
    select ST_ClusterDBSCAN(
      ST_Transform(r.location::geometry, 3857),
      eps := p_radius_m,
      minpoints := 2
    ) over () as cluster_id,
    r.location::geometry as geom
    from sapling_records r
    where r.location is not null and not r.is_deleted
  ),
  summary as (
    select cluster_id, count(*)::integer as count,
      ST_Transform(ST_Centroid(ST_Collect(geom)), 4326) as center
    from clustered where cluster_id is not null
    group by cluster_id
  )
  select coalesce(jsonb_agg(jsonb_build_object(
    'longitude', ST_X(center),
    'latitude', ST_Y(center),
    'count', count
  )), '[]'::jsonb) from summary;
$$;

create or replace function admin_sync_health(p_recent_limit integer default 100)
returns jsonb language sql security definer set search_path = public as $$
  with period_events as (
    select * from sync_events where created_at >= now() - interval '7 days'
  ),
  summary as (
    select count(*)::integer as requests,
      coalesce(sum(accepted), 0)::integer as accepted,
      coalesce(sum(duplicates), 0)::integer as duplicates,
      count(*) filter (where outcome = 'rejected')::integer as rejected,
      coalesce(sum(flagged), 0)::integer as flagged
    from period_events
  ),
  recent as (
    select coalesce(jsonb_agg(jsonb_build_object(
      'created_at', e.created_at,
      'device_id', e.device_id,
      'outcome', e.outcome,
      'accepted', e.accepted,
      'duplicates', e.duplicates,
      'flagged', e.flagged
    ) order by e.created_at desc), '[]'::jsonb) as events
    from (select * from period_events order by created_at desc limit p_recent_limit) e
  ),
  media_summary as (
    select count(*) filter (where created_at >= now() - interval '7 days')::integer as uploads_started,
      count(*) filter (where status = 'completed' and completed_at >= now() - interval '7 days')::integer as uploads_completed,
      coalesce(
        sum(total_bytes) filter (where status = 'completed' and completed_at >= now() - interval '7 days'),
        0
      )::bigint as media_bytes
    from sync_upload_sessions
    where created_at >= now() - interval '7 days'
      or completed_at >= now() - interval '7 days'
  )
  select jsonb_build_object(
    'period_days', 7,
    'requests', summary.requests,
    'accepted', summary.accepted,
    'duplicates', summary.duplicates,
    'rejected', summary.rejected,
    'flagged', summary.flagged,
    'uploads_started', media_summary.uploads_started,
    'uploads_completed', media_summary.uploads_completed,
    'media_bytes', media_summary.media_bytes,
    'recent', recent.events
  )
  from summary cross join recent cross join media_summary;
$$;

create or replace function admin_insert_sync_records(p_records jsonb)
returns integer language plpgsql security definer set search_path = public, extensions as $$
declare
  v_record jsonb;
  v_key text;
  v_existing_hash text;
  v_inserted integer := 0;
  v_rows integer;
begin
  for v_record in select value from jsonb_array_elements(p_records)
  loop
    v_key := v_record->>'submission_key';
    perform pg_advisory_xact_lock(hashtext(v_key));
    select payload_hash into v_existing_hash from sapling_records where submission_key = v_key;
    if found then
      if v_existing_hash is distinct from v_record->>'payload_hash' then
        raise exception 'client_record_id was already used for different signed data.'
          using errcode = '23505';
      end if;
      continue;
    end if;
    insert into sapling_records (
      species, confidence, latitude, longitude, timestamp, device_id, user_id,
      metadata_signature, client_record_id, submission_key, payload_hash,
      image_sha256, confidence_log_sha256, gradcam_sha256,
      image_storage_path, confidence_log_storage_path, gradcam_storage_path,
      flagged, flag_reason, historical_location_matches
    ) values (
      v_record->>'species',
      (v_record->>'confidence')::double precision,
      (v_record->>'latitude')::double precision,
      (v_record->>'longitude')::double precision,
      (v_record->>'timestamp')::timestamptz,
      v_record->>'device_id',
      (v_record->>'user_id')::uuid,
      v_record->>'metadata_signature',
      nullif(v_record->>'client_record_id', '')::uuid,
      v_key,
      v_record->>'payload_hash',
      v_record->>'image_sha256',
      v_record->>'confidence_log_sha256',
      v_record->>'gradcam_sha256',
      v_record->>'image_storage_path',
      v_record->>'confidence_log_storage_path',
      v_record->>'gradcam_storage_path',
      coalesce((v_record->>'flagged')::boolean, false),
      v_record->>'flag_reason',
      coalesce((v_record->>'historical_location_matches')::integer, 0)
    ) on conflict (submission_key) do nothing;
    get diagnostics v_rows = row_count;
    v_inserted := v_inserted + v_rows;
  end loop;
  return v_inserted;
end;
$$;

revoke all on function admin_check_location(double precision, double precision, double precision) from public, anon, authenticated;
revoke all on function admin_list_boundaries() from public, anon, authenticated;
revoke all on function admin_set_boundary_active(uuid, boolean, uuid) from public, anon, authenticated;
revoke all on function admin_create_boundary(text, text, uuid) from public, anon, authenticated;
revoke all on function admin_spatial_clusters(double precision) from public, anon, authenticated;
revoke all on function admin_sync_health(integer) from public, anon, authenticated;
revoke all on function admin_insert_sync_records(jsonb) from public, anon, authenticated;
grant execute on function admin_check_location(double precision, double precision, double precision) to service_role;
grant execute on function admin_list_boundaries() to service_role;
grant execute on function admin_set_boundary_active(uuid, boolean, uuid) to service_role;
grant execute on function admin_create_boundary(text, text, uuid) to service_role;
grant execute on function admin_spatial_clusters(double precision) to service_role;
grant execute on function admin_sync_health(integer) to service_role;
grant execute on function admin_insert_sync_records(jsonb) to service_role;

-- 6. Row Level Security: service_role (used by the backend) bypasses RLS
--    automatically, so no policy is required for the API to function.
--    If you also want authenticated admin users to query Supabase
--    directly from the client (not needed with this backend design),
--    add SELECT policies scoped to the `admins` table here.

-- To add your first admin, after they sign up via Supabase Auth:
--   insert into admins (user_id, email) values ('<their-auth-uid>', '<their-email>');
