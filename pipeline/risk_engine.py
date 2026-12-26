"""
Phase 4: Explainable Rule-Based Road-Risk Engine.
- Transparent, deterministic rule evaluation driven by rules.yaml.
- Never uses crash locations as inputs.
- Never treats missing data as confirmed absence or evidence of safety.
- Night-light (VIIRS) and weather are strictly supporting context only.
"""
from __future__ import annotations

import json
import math
import statistics
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from api.database import SessionLocal, init_db
from api.models import Assessment, Feature, Segment
from pipeline.ingest import DATA_PROCESSED_DIR, load_rules

CONFIDENCE_ORDER = {"HIGH": 3, "MEDIUM": 2, "LOW": 1}


def parse_val(raw: str | None) -> Any:
    if raw is None:
        return None
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return raw


def estimate_curve_speed_kmh(radius_m: float, e: float, f: float) -> float:
    """V = sqrt(127 * R * (e + f)) — starting assumption requiring IRC verification."""
    return math.sqrt(127.0 * radius_m * (e + f))


def corridor_junction_threshold(
    segments: list[dict[str, Any]],
    feats_by_seg: dict[str, dict[str, dict[str, Any]]],
    rules: dict[str, Any],
) -> int:
    """Median junction count x multiplier, never below the configured minimum."""
    counts = []
    for seg in segments:
        jf = feats_by_seg.get(seg["id"], {}).get("junction_count", {})
        # Median of *mapped* junctions, so unmapped segments still count as zero mapped.
        value = parse_val(jf.get("value"))
        if value is not None:
            counts.append(int(value.get("count", 0)))
    cfg = rules["junction_density"]
    median = statistics.median(counts) if counts else 0.0
    return max(
        int(cfg.get("min_junctions_per_segment", 2)),
        math.ceil(median * float(cfg.get("corridor_median_multiplier", 1.5))),
    )


def evaluate_segment(
    seg: dict[str, Any],
    feats_by_type: dict[str, dict[str, Any]],
    rules: dict[str, Any],
    corridor_junction_threshold: float,
) -> dict[str, Any]:
    curve_cfg = rules["curve_risk"]
    junc_dens_cfg = rules["junction_density"]
    e_val = float(curve_cfg["superelevation_e"])
    f_val = float(curve_cfg["side_friction_f"])
    min_junc_thresh = max(int(junc_dens_cfg.get("min_junctions_per_segment", 2)), corridor_junction_threshold)

    reasons: list[dict[str, Any]] = []
    inspections: list[str] = []
    unknowns: list[str] = []
    confirmed_evidence: list[str] = []
    inferred_evidence: list[str] = []
    context_notes: list[str] = []

    def add_inspection(item: str) -> None:
        if item not in inspections:
            inspections.append(item)

    # Check required coverage gates (Section 7)
    geom_feat = feats_by_type.get("geometry_valid", {})
    junc_feat = feats_by_type.get("junction_count", {})
    sett_feat = feats_by_type.get("nearby_settlement", {})

    geom_ok = geom_feat.get("state") == "PRESENT"
    facilities_checked = all(
        feats_by_type.get(f"nearby_{t}", {}).get("state") in ("PRESENT", "CONFIRMED_ABSENT")
        for t in ("school", "bus_stop", "settlement")
    )
    junc_checked = junc_feat.get("state") in ("PRESENT", "CONFIRMED_ABSENT")
    sett_checked = sett_feat.get("state") in ("PRESENT", "CONFIRMED_ABSENT")

    if not geom_ok:
        unknowns.append("Segment geometry failed or lacks verification.")
    else:
        confirmed_evidence.append(f"Verified 500 m geometry ({seg['length_m']} m, EPSG:32644).")

    if not junc_checked:
        unknowns.append("Junction coverage has not been verified for this segment.")
    if not sett_checked:
        unknowns.append("Settlement coverage has not been verified for this segment.")

    # A. CURVE RISK
    curve_feat = feats_by_type.get("curve_radius_m", {})
    speed_feat = feats_by_type.get("posted_speed_limit_kmh", {})
    posted_speed = parse_val(speed_feat.get("value")) if speed_feat.get("state") == "PRESENT" else None

    if speed_feat.get("state") != "PRESENT":
        unknowns.append("Posted speed limit (maxspeed) is UNKNOWN in OpenStreetMap; never invented.")

    if curve_feat.get("state") == "PRESENT":
        c_val = parse_val(curve_feat.get("value")) or {}
        min_r = c_val.get("min_radius_m")
        if min_r is not None:
            v_est = round(estimate_curve_speed_kmh(float(min_r), e_val, f_val), 1)
            inferred_evidence.append(
                f"3-point curve radius R={min_r} m -> estimated curve speed V={v_est} km/h "
                f"(using starting assumptions e={e_val}, f={f_val}; verify against IRC guidance)."
            )
            if posted_speed is not None:
                confirmed_evidence.append(f"Tagged posted speed limit: {posted_speed} km/h.")
                deficit = float(posted_speed) - v_est
                if deficit > float(curve_cfg.get("speed_deficit_threshold_kmh", 0.0)):
                    reasons.append(
                        {
                            "rule": "CURVE_RISK",
                            "title": "Estimated curve speed below posted speed limit",
                            "detail": (
                                f"Estimated curve speed {v_est} km/h (R={min_r} m) is {round(deficit, 1)} km/h "
                                f"below posted limit {posted_speed} km/h."
                            ),
                            "basis": "inferred_from_geometry_and_posted_limit",
                        }
                    )
                    add_inspection("Curve warning signage and advisory/speed-zone engineering review (verify IRC compliance)")
            else:
                inferred_evidence.append(
                    f"Curve speed estimate is {v_est} km/h, but posted speed limit is UNKNOWN — cannot confirm speed-limit deficit."
                )

    # B. JUNCTION RISK (junction within 150 m of a sharp curve)
    jnc_curve_feat = feats_by_type.get("junction_near_sharp_curve", {})
    if jnc_curve_feat.get("state") == "UNKNOWN":
        unknowns.append("Junction proximity to sharp curves is UNKNOWN.")
    elif jnc_curve_feat.get("state") == "PRESENT":
        hits = parse_val(jnc_curve_feat.get("value")) or []
        if hits:
            nearest = min(hits, key=lambda h: h.get("distance_m", 999))
            reasons.append(
                {
                    "rule": "JUNCTION_RISK",
                    "title": "Junction within 150 m of a sharp curve",
                    "detail": (
                        f"{len(hits)} junction(s) within 150 m of a sharp curve "
                        f"(nearest: {nearest.get('name')} at {nearest.get('distance_m')} m)."
                    ),
                    "basis": "confirmed_spatial_proximity",
                }
            )
            confirmed_evidence.append(
                f"Junction '{nearest.get('name')}' located {nearest.get('distance_m')} m from sharp curve."
            )
            add_inspection("Sight distance")
            add_inspection("Junction visibility")
            add_inspection("Road access configuration")

    # C. PEDESTRIAN EXPOSURE (school, bus_stop, or settlement within 200 m)
    exposure_count = 0
    exposure_details: list[str] = []
    for ftype, label in [("school", "School"), ("bus_stop", "Bus stop"), ("settlement", "Settlement")]:
        f_rec = feats_by_type.get(f"nearby_{ftype}", {})
        if f_rec.get("state") == "UNKNOWN":
            unknowns.append(f"Nearby {ftype.replace('_', ' ')} coverage is UNKNOWN.")
        elif f_rec.get("state") == "PRESENT":
            hits = parse_val(f_rec.get("value")) or []
            if hits:
                exposure_count += len(hits)
                names = ", ".join(h.get("name", label) for h in hits[:3])
                exposure_details.append(f"{len(hits)} {label.lower()}(s) within 200 m ({names})")

    if exposure_details:
        reasons.append(
            {
                "rule": "PEDESTRIAN_EXPOSURE",
                "title": "Pedestrian & community exposure within 200 m",
                "detail": "; ".join(exposure_details) + ".",
                "basis": "confirmed_osm_facility_proximity",
            }
        )
        confirmed_evidence.extend(exposure_details)
        add_inspection("Speed management")
        add_inspection("Pedestrian crossings")
        add_inspection("Warning signage")

    # D. JUNCTION DENSITY (above corridor usual level)
    if junc_feat.get("state") == "PRESENT":
        j_val = parse_val(junc_feat.get("value")) or {}
        j_count = int(j_val.get("count", 0))
        if j_count >= min_junc_thresh:
            reasons.append(
                {
                    "rule": "JUNCTION_DENSITY",
                    "title": "Junction density above corridor usual level",
                    "detail": (
                        f"{j_count} junctions on this 500 m segment "
                        f"(exceeds corridor threshold of {min_junc_thresh})."
                    ),
                    "basis": "confirmed_junction_count",
                }
            )
            confirmed_evidence.append(f"{j_count} junctions mapped on segment.")
            add_inspection("Access management")
            add_inspection("Junction configuration")

    # E. NIGHT CONTEXT & F. WEATHER (STRICTLY CONTEXT ONLY — NEVER triggers risk independently)
    lit_feat = feats_by_type.get("street_lighting", {})
    if lit_feat.get("state") == "UNKNOWN":
        unknowns.append("Street lighting (lit tag) is UNKNOWN; VIIRS night-light cannot prove road illumination.")
    elif lit_feat.get("state") == "CONFIRMED_ABSENT":
        context_notes.append("Street lighting tagged as absent (lit=no) in OSM (context only).")
    elif lit_feat.get("state") == "PRESENT":
        context_notes.append("Street lighting tagged as present (lit=yes) in OSM (context only).")

    for ctx_type in ("viirs_night_context", "weather_context"):
        c_feat = feats_by_type.get(ctx_type, {})
        c_val = parse_val(c_feat.get("value"))
        if isinstance(c_val, dict) and c_val.get("note"):
            context_notes.append(c_val["note"])

    # Determine Classification Status (Section 7)
    triggered_count = len(reasons)
    if triggered_count > 0:
        status = "ELEVATED RISK"
    elif not (geom_ok and junc_checked and facilities_checked):
        status = "INSUFFICIENT DATA"
    else:
        status = "NO ELEVATED RISK IDENTIFIED"

    # Determine Assessment Confidence
    unknown_count = len(unknowns)
    if not (geom_ok and junc_checked and facilities_checked):
        confidence = "LOW"
    elif unknown_count <= 1:
        confidence = "HIGH"
    else:
        confidence = "MEDIUM"

    return {
        "segment_id": seg["id"],
        "status": status,
        "confidence": confidence,
        "triggered_count": triggered_count,
        "exposure_count": exposure_count,
        "reasons": reasons,
        "unknowns": unknowns,
        "evidence": {
            "confirmed": confirmed_evidence,
            "inferred": inferred_evidence,
            "context_only": context_notes,
        },
        "recommended_inspections": inspections,
        "rules_version": rules["rules_version"],
        "assessment_date": datetime.now(timezone.utc).date().isoformat(),
    }


def run_risk_assessment() -> dict[str, Any]:
    rules = load_rules()
    with open(DATA_PROCESSED_DIR / "segments.json", "r", encoding="utf-8") as f:
        segments = json.load(f)
    with open(DATA_PROCESSED_DIR / "features.json", "r", encoding="utf-8") as f:
        features = json.load(f)

    feats_by_seg: dict[str, dict[str, dict[str, Any]]] = {}
    for feat in features:
        feats_by_seg.setdefault(feat["segment_id"], {})[feat["type"]] = feat

    junc_thresh = corridor_junction_threshold(segments, feats_by_seg, rules)

    raw_assessments = [
        evaluate_segment(seg, feats_by_seg.get(seg["id"], {}), rules, junc_thresh)
        for seg in segments
    ]

    # Rank segments by:
    # 1. Number of triggered hazard indicators (desc)
    # 2. Nearby human exposure (desc)
    # 3. Assessment confidence (HIGH > MEDIUM > LOW)
    raw_assessments.sort(
        key=lambda a: (
            -a["triggered_count"],
            -a["exposure_count"],
            -CONFIDENCE_ORDER.get(a["confidence"], 0),
            a["segment_id"],
        )
    )

    assessments_out: list[dict[str, Any]] = []
    for rank_idx, a in enumerate(raw_assessments, start=1):
        assessments_out.append(
            {
                "id": f"asmt_{uuid.uuid4().hex[:12]}",
                "segment_id": a["segment_id"],
                "status": a["status"],
                "rank": rank_idx,
                "confidence": a["confidence"],
                "triggered_count": a["triggered_count"],
                "exposure_count": a["exposure_count"],
                "reasons": json.dumps(a["reasons"]),
                "unknowns": json.dumps(a["unknowns"]),
                "evidence": json.dumps(a["evidence"]),
                "recommended_inspections": json.dumps(a["recommended_inspections"]),
                "rules_version": a["rules_version"],
                "assessment_date": a["assessment_date"],
            }
        )

    with open(DATA_PROCESSED_DIR / "assessments.json", "w", encoding="utf-8") as f:
        json.dump(assessments_out, f, indent=2)

    init_db()
    with SessionLocal() as db:
        db.query(Assessment).delete()
        for row in assessments_out:
            db.add(Assessment(**row))
        db.commit()

    elevated = sum(1 for a in raw_assessments if a["status"] == "ELEVATED RISK")
    no_elev = sum(1 for a in raw_assessments if a["status"] == "NO ELEVATED RISK IDENTIFIED")
    insuff = sum(1 for a in raw_assessments if a["status"] == "INSUFFICIENT DATA")
    summary = {
        "rules_version": rules["rules_version"],
        "total_assessed": len(assessments_out),
        "elevated_risk": elevated,
        "no_elevated_risk_identified": no_elev,
        "insufficient_data": insuff,
        "top_5_priority": [
            {
                "rank": idx + 1,
                "segment_id": a["segment_id"],
                "status": a["status"],
                "triggered_count": a["triggered_count"],
                "exposure_count": a["exposure_count"],
                "confidence": a["confidence"],
            }
            for idx, a in enumerate(raw_assessments[:5])
        ],
    }
    print(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    run_risk_assessment()
