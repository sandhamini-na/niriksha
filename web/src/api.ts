import type {
  DataQualityIssue,
  DataSource,
  GeoJSONFeatureCollection,
  HealthSummary,
  SegmentDetail,
  SegmentSummary,
} from "./types";

const API_BASE = "/api";

async function fetchJson<T>(path: string): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`);
  if (!res.ok) {
    throw new Error(`API error ${res.status}: ${await res.text()}`);
  }
  return res.json() as Promise<T>;
}

export function buildFilterQuery(filters: {
  status?: string;
  zone?: string;
  road_section?: string;
  max_priority?: number;
}): string {
  const params = new URLSearchParams();
  if (filters.status) params.set("status", filters.status);
  if (filters.zone) params.set("zone", filters.zone);
  if (filters.road_section) params.set("road_section", filters.road_section);
  if (filters.max_priority) params.set("max_priority", String(filters.max_priority));
  const qs = params.toString();
  return qs ? `?${qs}` : "";
}

export const api = {
  getHealth: () => fetchJson<HealthSummary>("/health"),
  getSegments: (filters: {
    status?: string;
    zone?: string;
    road_section?: string;
    max_priority?: number;
  } = {}) => fetchJson<SegmentSummary[]>(`/segments${buildFilterQuery(filters)}`),
  getSegmentDetail: (id: string) => fetchJson<SegmentDetail>(`/segments/${encodeURIComponent(id)}`),
  getSources: () => fetchJson<DataSource[]>("/sources"),
  getQualityIssues: () => fetchJson<DataQualityIssue[]>("/quality"),
  getLayer: (name: "junctions" | "facilities") =>
    fetchJson<GeoJSONFeatureCollection>(`/layers/${name}`),
  getExportCsvUrl: (filters: {
    status?: string;
    zone?: string;
    road_section?: string;
    max_priority?: number;
  } = {}) => `${API_BASE}/export/csv${buildFilterQuery(filters)}`,
  getExportGeoJsonUrl: (filters: {
    status?: string;
    zone?: string;
    road_section?: string;
    max_priority?: number;
  } = {}) => `${API_BASE}/export/geojson${buildFilterQuery(filters)}`,
};
