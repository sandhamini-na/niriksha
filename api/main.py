"""
Phase 5: NIRIKSHA FastAPI Backend.
Provides REST endpoints for segments, assessments, data sources, data quality,
MapLibre auxiliary layers, and QGIS-compatible CSV / GeoJSON exports.
"""
from __future__ import annotations

import csv
import io
import json
import os
from pathlib import Path
from typing import Any

import yaml
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy.orm import Session, joinedload

from api.database import IS_POSTGRES, get_db, init_db
from api.models import Assessment, DataQualityIssue, Feature, Segment, Source
from api.schemas import HealthOut, QualityIssueOut, SegmentDetailOut, SegmentSummaryOut, SourceOut

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_PROCESSED_DIR = ROOT_DIR / "data" / "processed"
RULES_PATH = ROOT_DIR / "rules.yaml"
CORRIDOR_PATH = ROOT_DIR / "config" / "corridor.yaml"

DISCLAIMER = (
    "Screening & inspection-prioritisation output only. Does NOT predict accidents, "
    "certify road safety, or override legal speed limits. Missing data is never treated as safety."
)

app = FastAPI(
    title="NIRIKSHA — Rural Highway Night-Risk Intelligence API",
    description=(
        "Explainable, rule-based geospatial road-safety screening and inspection-prioritisation API "
        "for the Rajamahendravaram -> Rampachodavaram -> Maredumilli pilot corridor."
    ),
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=os.environ.get("ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(","),
    allow_methods=["GET"],
    allow_headers=["*"],
)


@app.on_event("startup")
def on_startup() -> None:
    init_db()


def _load_json_field(raw: str | None, default: Any) -> Any:
    if not raw:
        return default
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return default


def _csv_safe(value: Any) -> Any:
    """Stop spreadsheets running text from public map data as a formula."""
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + value
    return value


def _segment_to_summary(seg: Segment, asmt: Assessment) -> dict[str, Any]:
    return {
        "id": seg.id,
        "road": seg.road,
        "road_section": seg.road_section,
        "zone": seg.zone,
        "length_m": seg.length_m,
        "is_divided_carriageway": seg.is_divided_carriageway,
        "start_lat": seg.start_lat,
        "start_lon": seg.start_lon,
        "end_lat": seg.end_lat,
        "end_lon": seg.end_lon,
        "geometry": _load_json_field(seg.geometry, {}),
        "status": asmt.status,
        "rank": asmt.rank,
        "confidence": asmt.confidence,
        "triggered_count": asmt.triggered_count,
        "exposure_count": asmt.exposure_count,
        "reasons": _load_json_field(asmt.reasons, []),
        "unknowns": _load_json_field(asmt.unknowns, []),
        "recommended_inspections": _load_json_field(asmt.recommended_inspections, []),
        "rules_version": asmt.rules_version,
        "assessment_date": asmt.assessment_date,
    }


def _query_filtered_segments(
    db: Session,
    status: str | None = None,
    zone: str | None = None,
    road_section: str | None = None,
    max_priority: int | None = None,
) -> list[tuple[Segment, Assessment]]:
    q = (
        db.query(Segment, Assessment)
        .join(Assessment, Segment.id == Assessment.segment_id)
        .order_by(Assessment.rank.asc())
    )
    if status:
        q = q.filter(Assessment.status == status)
    if zone:
        q = q.filter(Segment.zone == zone)
    if road_section:
        q = q.filter(Segment.road_section == road_section)
    if max_priority is not None:
        q = q.filter(Assessment.rank <= max_priority)
    return q.all()


@app.get("/health", response_model=HealthOut)
def get_health(db: Session = Depends(get_db)):
    rules_ver = "unknown"
    if RULES_PATH.exists():
        with open(RULES_PATH, "r", encoding="utf-8") as f:
            rules_ver = str(yaml.safe_load(f).get("rules_version", "unknown"))
    corridor_name = "Rajamahendravaram -> Rampachodavaram -> Maredumilli"
    if CORRIDOR_PATH.exists():
        with open(CORRIDOR_PATH, "r", encoding="utf-8") as f:
            corridor_name = yaml.safe_load(f)["corridor"]["name"]

    segments = db.query(Segment).all()
    assessments = db.query(Assessment).all()
    total_seg = len(segments)
    total_km = round(sum(s.length_m for s in segments) / 1000.0, 2)
    elevated = sum(1 for a in assessments if a.status == "ELEVATED RISK")
    no_elev = sum(1 for a in assessments if a.status == "NO ELEVATED RISK IDENTIFIED")
    insuff = sum(1 for a in assessments if a.status == "INSUFFICIENT DATA")
    cov = round(((total_seg - insuff) / total_seg) * 100.0, 1) if total_seg else 0.0

    return {
        "status": "ok",
        "database_backend": "PostgreSQL/PostGIS" if IS_POSTGRES else "SQLite (local fallback)",
        "corridor_name": corridor_name,
        "rules_version": rules_ver,
        "total_segments": total_seg,
        "total_length_km": total_km,
        "elevated_risk_segments": elevated,
        "no_elevated_risk_segments": no_elev,
        "insufficient_data_segments": insuff,
        "assessment_coverage_pct": cov,
    }


@app.get("/segments", response_model=list[SegmentSummaryOut])
def list_segments(
    status: str | None = Query(None, description="Filter by risk status"),
    zone: str | None = Query(None, description="Filter by geographic zone"),
    road_section: str | None = Query(None, description="Filter by road section (NH 516E / Maredumilli Road (SH 41))"),
    max_priority: int | None = Query(None, ge=1, description="Filter to top N inspection priority ranks"),
    db: Session = Depends(get_db),
):
    rows = _query_filtered_segments(db, status=status, zone=zone, road_section=road_section, max_priority=max_priority)
    return [_segment_to_summary(seg, asmt) for seg, asmt in rows]


@app.get("/segments/{segment_id}", response_model=SegmentDetailOut)
def get_segment_detail(segment_id: str, db: Session = Depends(get_db)):
    seg = (
        db.query(Segment)
        .options(joinedload(Segment.features), joinedload(Segment.assessments))
        .filter(Segment.id == segment_id)
        .first()
    )
    if not seg or not seg.assessments:
        raise HTTPException(status_code=404, detail=f"Segment '{segment_id}' not found.")

    asmt = seg.assessments[0]
    summary = _segment_to_summary(seg, asmt)
    sources = db.query(Source).all()

    features_out = [
        {
            "id": f.id,
            "type": f.type,
            "value": _load_json_field(f.value, f.value),
            "state": f.state,
            "source_id": f.source_id,
        }
        for f in seg.features
    ]

    return {
        **summary,
        "version": seg.version,
        "evidence": _load_json_field(asmt.evidence, {"confirmed": [], "inferred": [], "context_only": []}),
        "features": features_out,
        "sources": [
            {
                "id": s.id,
                "name": s.name,
                "licence": s.licence,
                "url": s.url,
                "download_date": s.download_date,
                "precision": s.precision,
                "coverage": s.coverage,
                "status": s.status,
                "known_limitations": s.known_limitations,
            }
            for s in sources
        ],
        "disclaimer": DISCLAIMER,
    }


@app.get("/assessments", response_model=list[SegmentSummaryOut])
def list_assessments(
    status: str | None = Query(None),
    zone: str | None = Query(None),
    road_section: str | None = Query(None),
    max_priority: int | None = Query(None, ge=1),
    db: Session = Depends(get_db),
):
    rows = _query_filtered_segments(db, status=status, zone=zone, road_section=road_section, max_priority=max_priority)
    return [_segment_to_summary(seg, asmt) for seg, asmt in rows]


@app.get("/sources", response_model=list[SourceOut])
def list_sources(db: Session = Depends(get_db)):
    return db.query(Source).all()


@app.get("/quality", response_model=list[QualityIssueOut])
def list_quality_issues(db: Session = Depends(get_db)):
    return db.query(DataQualityIssue).all()


@app.get("/layers/{layer_name}")
def get_auxiliary_layer(layer_name: str):
    allowed = {"junctions", "facilities"}
    if layer_name not in allowed:
        raise HTTPException(status_code=404, detail=f"Layer must be one of {sorted(allowed)}")
    path = DATA_PROCESSED_DIR / f"{layer_name}.geojson"
    if not path.exists():
        return {"type": "FeatureCollection", "features": []}
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


@app.get("/export/csv")
def export_csv(
    status: str | None = Query(None),
    zone: str | None = Query(None),
    road_section: str | None = Query(None),
    max_priority: int | None = Query(None, ge=1),
    db: Session = Depends(get_db),
):
    rows = _query_filtered_segments(db, status=status, zone=zone, road_section=road_section, max_priority=max_priority)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "rank_inspection_priority",
            "segment_id",
            "road",
            "road_section",
            "zone",
            "length_m",
            "is_divided_carriageway",
            "status",
            "confidence",
            "triggered_count",
            "exposure_count",
            "reasons",
            "unknowns",
            "recommended_inspections",
            "rules_version",
            "assessment_date",
            "start_lat",
            "start_lon",
            "end_lat",
            "end_lon",
        ]
    )
    for seg, asmt in rows:
        reasons = _load_json_field(asmt.reasons, [])
        unknowns = _load_json_field(asmt.unknowns, [])
        inspections = _load_json_field(asmt.recommended_inspections, [])
        writer.writerow(
            [_csv_safe(v) for v in [
                asmt.rank,
                seg.id,
                seg.road,
                seg.road_section,
                seg.zone,
                seg.length_m,
                seg.is_divided_carriageway,
                asmt.status,
                asmt.confidence,
                asmt.triggered_count,
                asmt.exposure_count,
                " | ".join(r.get("title", "") + ": " + r.get("detail", "") for r in reasons),
                " | ".join(unknowns),
                " | ".join(inspections),
                asmt.rules_version,
                asmt.assessment_date,
                seg.start_lat,
                seg.start_lon,
                seg.end_lat,
                seg.end_lon,
            ]]
        )
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=niriksha_segments_export.csv"},
    )


@app.get("/export/geojson")
def export_geojson(
    status: str | None = Query(None),
    zone: str | None = Query(None),
    road_section: str | None = Query(None),
    max_priority: int | None = Query(None, ge=1),
    db: Session = Depends(get_db),
):
    rows = _query_filtered_segments(db, status=status, zone=zone, road_section=road_section, max_priority=max_priority)
    features = []
    for seg, asmt in rows:
        geom = _load_json_field(seg.geometry, None)
        if not geom:
            continue
        reasons = _load_json_field(asmt.reasons, [])
        unknowns = _load_json_field(asmt.unknowns, [])
        inspections = _load_json_field(asmt.recommended_inspections, [])
        features.append(
            {
                "type": "Feature",
                "geometry": geom,
                "properties": {
                    "segment_id": seg.id,
                    "road": seg.road,
                    "road_section": seg.road_section,
                    "zone": seg.zone,
                    "length_m": seg.length_m,
                    "is_divided_carriageway": seg.is_divided_carriageway,
                    "status": asmt.status,
                    "inspection_priority_rank": asmt.rank,
                    "confidence": asmt.confidence,
                    "triggered_count": asmt.triggered_count,
                    "exposure_count": asmt.exposure_count,
                    "reasons_summary": "; ".join(r.get("title", "") for r in reasons),
                    "unknowns_count": len(unknowns),
                    "recommended_inspections": "; ".join(inspections),
                    "rules_version": asmt.rules_version,
                    "assessment_date": asmt.assessment_date,
                },
            }
        )

    fc = {
        "type": "FeatureCollection",
        "name": "niriksha_highway_risk_segments",
        "crs": {"type": "name", "properties": {"name": "urn:ogc:def:crs:OGC:1.3:CRS84"}},
        "features": features,
    }
    return JSONResponse(
        content=fc,
        headers={"Content-Disposition": "attachment; filename=niriksha_segments_export.geojson"},
    )
