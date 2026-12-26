export type RiskStatus = "ELEVATED RISK" | "NO ELEVATED RISK IDENTIFIED" | "INSUFFICIENT DATA";
export type FeatureState = "PRESENT" | "CONFIRMED_ABSENT" | "UNKNOWN";

export interface HealthSummary {
  status: string;
  database_backend: string;
  corridor_name: string;
  rules_version: string;
  total_segments: number;
  total_length_km: number;
  elevated_risk_segments: number;
  no_elevated_risk_segments: number;
  insufficient_data_segments: number;
  assessment_coverage_pct: number;
}

export interface RiskReason {
  rule: string;
  title: string;
  detail: string;
  basis: string;
}

export interface SegmentSummary {
  id: string;
  road: string;
  road_section: string;
  zone: string;
  length_m: number;
  is_divided_carriageway: boolean;
  start_lat: number;
  start_lon: number;
  end_lat: number;
  end_lon: number;
  geometry: {
    type: "LineString";
    coordinates: [number, number][];
  };
  status: RiskStatus;
  rank: number;
  confidence: "HIGH" | "MEDIUM" | "LOW";
  triggered_count: number;
  exposure_count: number;
  reasons: RiskReason[];
  unknowns: string[];
  recommended_inspections: string[];
  rules_version: string;
  assessment_date: string;
}

export interface FeatureItem {
  id: string;
  type: string;
  value: unknown;
  state: FeatureState;
  source_id: string | null;
}

export interface DataSource {
  id: string;
  name: string;
  licence: string;
  url: string;
  download_date: string | null;
  precision: string;
  coverage: string;
  status: string;
  known_limitations: string | null;
}

export interface SegmentDetail extends SegmentSummary {
  version: string;
  evidence: {
    confirmed: string[];
    inferred: string[];
    context_only: string[];
  };
  features: FeatureItem[];
  sources: DataSource[];
  disclaimer: string;
}

export interface DataQualityIssue {
  id: string;
  source_id: string | null;
  category: string;
  severity: "QUARANTINED" | "WARNING";
  record_ref: string | null;
  detail: string;
  detected_at: string;
}

export interface GeoJSONFeatureCollection {
  type: "FeatureCollection";
  features: Array<{
    type: "Feature";
    geometry: { type: string; coordinates: unknown };
    properties: Record<string, unknown>;
  }>;
}
