import type { GeoJsonObject } from "geojson";
import type {
  MobileDevice,
  MobileSettings,
  MobileSettingsUpdate,
  PaginatedRecords,
  RecordFilters,
  RecordOut,
  InspectionBoundary,
  SpatialCluster,
  SyncHealth,
  StatsResponse,
} from "./types";

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "/api/v1/admin";
const TOKEN_KEY = "admin_access_token";

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string) {
  localStorage.setItem(TOKEN_KEY, token);
}

export function clearToken() {
  localStorage.removeItem(TOKEN_KEY);
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getToken();
  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(options.headers ?? {}),
    },
  });

  if (res.status === 401) {
    clearToken();
    window.location.href = "/login";
    throw new Error("Unauthorized");
  }
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail ?? `Request failed (${res.status})`);
  }
  if (res.status === 204) return undefined as T;
  return res.json();
}

export const api = {
  login: (email: string, password: string) =>
    request<{ access_token: string }>("/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),

  listRecords: (filters: RecordFilters) => {
    const params = new URLSearchParams();
    Object.entries(filters).forEach(([k, v]) => {
      if (v !== undefined && v !== "" && v !== null) params.set(k, String(v));
    });
    return request<PaginatedRecords>(`/records?${params.toString()}`);
  },

  getRecord: (id: string) => request<RecordOut>(`/records/${id}`),

  correctSpecies: (id: string, species: string, note?: string) =>
    request<RecordOut>(`/records/${id}`, {
      method: "PATCH",
      body: JSON.stringify({ species, correction_note: note }),
    }),

  deleteRecord: (id: string) => request<void>(`/records/${id}`, { method: "DELETE" }),

  getStats: () => request<StatsResponse>("/stats"),

  getMobileSettings: () => request<MobileSettings>("/mobile-settings"),

  updateMobileSettings: (settings: MobileSettingsUpdate) =>
    request<MobileSettings>("/mobile-settings", {
      method: "PUT",
      body: JSON.stringify(settings),
    }),

  getMobileSettingsHistory: () =>
    request<MobileSettings[]>("/mobile-settings/history?limit=50"),

  listMobileDevices: () => request<MobileDevice[]>("/devices"),

  revokeMobileDevice: (deviceId: string) =>
    request<void>(`/devices/${encodeURIComponent(deviceId)}/revoke`, { method: "POST" }),

  getSyncHealth: () => request<SyncHealth>("/sync-health?limit=100"),

  listBoundaries: () => request<InspectionBoundary[]>("/boundaries"),

  createBoundary: (name: string, geojson: GeoJsonObject) =>
    request<InspectionBoundary>("/boundaries", {
      method: "POST",
      body: JSON.stringify({ name, geojson }),
    }),

  updateBoundary: (id: string, active: boolean) =>
    request<InspectionBoundary>(`/boundaries/${encodeURIComponent(id)}`, {
      method: "PATCH",
      body: JSON.stringify({ active }),
    }),

  getSpatialClusters: (radiusM = 50) =>
    request<SpatialCluster[]>(`/spatial/clusters?radius_m=${radiusM}`),

  async downloadRecordMedia(id: string, mediaType: "image" | "confidence_log" | "gradcam") {
    const token = getToken();
    const res = await fetch(
      `${API_BASE}/records/${encodeURIComponent(id)}/media/${mediaType}`,
      { headers: token ? { Authorization: `Bearer ${token}` } : {} },
    );
    if (!res.ok) {
      const body = await res.json().catch(() => ({}));
      throw new Error(body.detail ?? `Media download failed (${res.status})`);
    }
    const url = URL.createObjectURL(await res.blob());
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `${mediaType}-${id}.encrypted`;
    anchor.click();
    URL.revokeObjectURL(url);
  },

  // Export requires the Authorization header, so a plain <a href> link
  // won't carry the token — fetch as a blob and trigger the download instead.
  async downloadExport(format: "csv" | "geojson" = "csv") {
    const token = getToken();
    const res = await fetch(`${API_BASE}/export?format=${format}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) throw new Error(`Export failed (${res.status})`);
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `records.${format === "geojson" ? "geojson" : "csv"}`;
    a.click();
    URL.revokeObjectURL(url);
  },
};
