-- Admin module migration.
-- Assumes the sapling records table (default name: sapling_records)
-- already exists, matching the mobile app's sync contract:
--   species, confidence, latitude, longitude, timestamp
-- Rename the table below if yours differs, or set ADMIN_RECORDS_TABLE.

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
  add column if not exists metadata_signature text;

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

-- 6. Row Level Security: service_role (used by the backend) bypasses RLS
--    automatically, so no policy is required for the API to function.
--    If you also want authenticated admin users to query Supabase
--    directly from the client (not needed with this backend design),
--    add SELECT policies scoped to the `admins` table here.

-- To add your first admin, after they sign up via Supabase Auth:
--   insert into admins (user_id, email) values ('<their-auth-uid>', '<their-email>');
