import type { GeoJsonObject } from "geojson";

export interface RecordOut {
  id: string;
  species: string;
  confidence: number;
  latitude: number;
  longitude: number;
  timestamp: string;
  device_id?: string | null;
  client_record_id?: string | null;
  image_url?: string | null;
  image_sha256?: string | null;
  confidence_log_sha256?: string | null;
  gradcam_sha256?: string | null;
  historical_location_matches: number;
  flagged: boolean;
  flag_reason?: string | null;
  is_deleted: boolean;
}

export interface SyncHealthEvent {
  created_at: string;
  device_id: string | null;
  outcome: "accepted" | "rejected";
  accepted: number;
  duplicates: number;
  flagged: number;
}

export interface SyncHealth {
  period_days: number;
  requests: number;
  accepted: number;
  duplicates: number;
  rejected: number;
  flagged: number;
  uploads_started: number;
  uploads_completed: number;
  media_bytes: number;
  recent: SyncHealthEvent[];
}

export interface InspectionBoundary {
  id: string;
  name: string;
  geojson: GeoJsonObject;
  active: boolean;
  created_at: string;
}

export interface SpatialCluster {
  longitude: number;
  latitude: number;
  count: number;
}

export interface PaginatedRecords {
  items: RecordOut[];
  total: number;
  page: number;
  page_size: number;
}

export interface SpeciesCount {
  species: string;
  count: number;
}

export interface TimeBucket {
  period: string;
  count: number;
}

export interface StatsResponse {
  total_records: number;
  flagged_records: number;
  species_breakdown: SpeciesCount[];
  trend: TimeBucket[];
  unique_sites: number;
}

export interface RecordFilters {
  species?: string;
  flagged?: boolean;
  min_confidence?: number;
  date_from?: string;
  date_to?: string;
  page?: number;
  page_size?: number;
}

export interface AppConfig {
  schema_version: 1;
  camera: {
    jpeg_quality: number;
    max_width: number;
    max_height: number;
  };
  inspection: {
    min_confidence: number;
    gps_required: true;
    max_gps_accuracy_m: number;
    compass_enabled: boolean;
  };
  minimum_supported_version: string;
  android_update_url: string | null;
}

export interface CachePolicy {
  schema_version: 1;
  storage_quota_bytes: number;
  verified_record_retention_days: number;
  purge_schedule: "manual" | "daily" | "weekly";
  encryption_policy: "sqlcipher-aes-gcm-v1";
}

export interface MobileSettings {
  revision: number;
  app_config: AppConfig;
  cache_policy: CachePolicy;
  updated_at: string | null;
  updated_by: string | null;
}

export interface MobileSettingsUpdate {
  app_config: AppConfig;
  cache_policy: CachePolicy;
}

export interface MobileDevice {
  device_id: string;
  user_id: string;
  app_version: string;
  enrolled_at: string;
  last_seen_at: string | null;
  metrics_reported_at: string | null;
  battery_percent: number | null;
  storage_used_bytes: number | null;
  storage_total_bytes: number | null;
  public_key_fingerprint: string;
  revoked_at: string | null;
  revoked_by: string | null;
}
