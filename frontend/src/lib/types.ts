export interface RecordOut {
  id: string;
  species: string;
  confidence: number;
  latitude: number;
  longitude: number;
  timestamp: string;
  device_id?: string | null;
  image_url?: string | null;
  flagged: boolean;
  flag_reason?: string | null;
  is_deleted: boolean;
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
