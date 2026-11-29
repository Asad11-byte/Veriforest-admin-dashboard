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
  add column if not exists device_id text;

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

-- 4. Row Level Security: service_role (used by the backend) bypasses RLS
--    automatically, so no policy is required for the API to function.
--    If you also want authenticated admin users to query Supabase
--    directly from the client (not needed with this backend design),
--    add SELECT policies scoped to the `admins` table here.

-- To add your first admin, after they sign up via Supabase Auth:
--   insert into admins (user_id, email) values ('<their-auth-uid>', '<their-email>');
