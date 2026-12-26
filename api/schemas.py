"""Pydantic response schemas for NIRIKSHA REST API."""
from __future__ import annotations

from typing import Any
from pydantic import BaseModel


class SourceOut(BaseModel):
    id: str
    name: str
    licence: str
    url: str
    download_date: str | None
    precision: str
    coverage: str
    status: str
    known_limitations: str | None


class QualityIssueOut(BaseModel):
    id: str
    source_id: str | None
    category: str
    severity: str
    record_ref: str | None
    detail: str
    detected_at: str


class FeatureOut(BaseModel):
    id: str
    type: str
    value: Any
    state: str
    source_id: str | None


class SegmentSummaryOut(BaseModel):
    id: str
    road: str
    road_section: str
    zone: str
    length_m: float
    is_divided_carriageway: bool
    start_lat: float
    start_lon: float
    end_lat: float
    end_lon: float
    geometry: dict[str, Any]
    status: str
    rank: int
    confidence: str
    triggered_count: int
    exposure_count: int
    reasons: list[dict[str, Any]]
    unknowns: list[str]
    recommended_inspections: list[str]
    rules_version: str
    assessment_date: str


class SegmentDetailOut(SegmentSummaryOut):
    version: str
    evidence: dict[str, list[str]]
    features: list[FeatureOut]
    sources: list[SourceOut]
    disclaimer: str


class HealthOut(BaseModel):
    status: str
    database_backend: str
    corridor_name: str
    rules_version: str
    total_segments: int
    total_length_km: float
    elevated_risk_segments: int
    no_elevated_risk_segments: int
    insufficient_data_segments: int
    assessment_coverage_pct: float
