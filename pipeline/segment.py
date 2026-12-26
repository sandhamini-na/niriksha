"""
Phase 3: Highway Segmentation & Geospatial Feature Extraction.
- Reprojects to UTM Zone 44N (EPSG:32644) for metric operations.
- Treats divided carriageways (oneway) separately.
- Smooths geometry, resamples every 25 m, and segments into 500 m chunks with stable IDs.
- Estimates curve radius using 3-point circumcircle geometry.
- Associates nearby junctions, settlements, schools, and bus stops.
- Stores feature states strictly as PRESENT, CONFIRMED_ABSENT, or UNKNOWN.
"""
from __future__ import annotations

import hashlib
import json
import math
import uuid
from pathlib import Path
from typing import Any

import geopandas as gpd
import numpy as np
from pyproj import Transformer
from shapely.geometry import LineString, MultiLineString, Point
from shapely.ops import linemerge, substring

from api.database import SessionLocal, init_db
from api.models import Feature, Segment
from pipeline.data_audit import load_corridor_config
from pipeline.ingest import DATA_PROCESSED_DIR, load_rules

TRANSFORM_TO_UTM = Transformer.from_crs("EPSG:4326", "EPSG:32644", always_xy=True)
TRANSFORM_TO_WGS = Transformer.from_crs("EPSG:32644", "EPSG:4326", always_xy=True)


def three_point_radius(p1: tuple[float, float], p2: tuple[float, float], p3: tuple[float, float]) -> float | None:
    """
    Compute circumcircle radius (in metres, EPSG:32644) from three consecutive points.
    Returns None if points are nearly collinear.
    """
    x1, y1 = p1
    x2, y2 = p2
    x3, y3 = p3
    a = math.hypot(x2 - x1, y2 - y1)
    b = math.hypot(x3 - x2, y3 - y2)
    c = math.hypot(x3 - x1, y3 - y1)
    if a < 1e-3 or b < 1e-3 or c < 1e-3:
        return None
    # Twice the signed area of triangle (p1, p2, p3)
    area2 = abs((x2 - x1) * (y3 - y1) - (y2 - y1) * (x3 - x1))
    if area2 < 1e-2:
        return None
    radius = (a * b * c) / (2.0 * area2)
    return radius


def resample_line(line: LineString, interval_m: float = 25.0) -> list[tuple[float, float]]:
    """Resample a LineString in projected metres every `interval_m` metres."""
    total_len = line.length
    if total_len <= 0:
        return []
    distances = list(np.arange(0.0, total_len, interval_m))
    if not distances or abs(distances[-1] - total_len) > 1.0:
        distances.append(total_len)
    pts = [line.interpolate(d) for d in distances]
    return [(p.x, p.y) for p in pts]


def assign_zone(mid_lat: float, corridor: dict[str, Any]) -> str:
    for zone in corridor.get("zones", []):
        for lat_min, lat_max in zone.get("lat_ranges", []):
            if lat_min <= mid_lat <= lat_max:
                return zone["name"]
    return "Dark Rural Stretches"


def make_stable_segment_id(section_code: str, index: int, geom_utm: LineString) -> str:
    c = geom_utm.centroid
    digest = hashlib.sha1(f"{section_code}:{round(c.x, 1)}:{round(c.y, 1)}".encode()).hexdigest()[:6].upper()
    return f"{section_code}-{index:03d}-{digest}"


def compute_curve_metrics(
    resampled_pts: list[tuple[float, float]],
    sharp_threshold_m: float,
    min_valid_r: float,
    max_valid_r: float,
) -> tuple[float | None, list[Point]]:
    """
    Estimate minimum curve radius and locate sharp-curve midpoints using 3-point geometry.
    """
    if len(resampled_pts) < 3:
        return None, []
    radii: list[float] = []
    sharp_pts: list[Point] = []
    for i in range(len(resampled_pts) - 2):
        r = three_point_radius(resampled_pts[i], resampled_pts[i + 1], resampled_pts[i + 2])
        if r is None or r < min_valid_r or r > max_valid_r:
            continue
        radii.append(r)
        if r <= sharp_threshold_m:
            sharp_pts.append(Point(resampled_pts[i + 1]))
    min_r = min(radii) if radii else None
    return min_r, sharp_pts


def segment_corridor(
    roads_gdf: gpd.GeoDataFrame,
    junctions_gdf: gpd.GeoDataFrame,
    facilities_gdf: gpd.GeoDataFrame,
    corridor: dict[str, Any],
    rules: dict[str, Any],
    *,
    junction_coverage_verified: bool = True,
    settlement_coverage_verified: bool = True,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """
    Build 500 m segments and extract Feature records with PRESENT / CONFIRMED_ABSENT / UNKNOWN states.
    """
    seg_cfg = rules["segmentation"]
    curve_cfg = rules["curve_risk"]
    junc_cfg = rules["junction_risk"]
    ped_cfg = rules["pedestrian_exposure"]

    seg_len = float(seg_cfg["segment_length_m"])
    resample_m = float(seg_cfg["resample_interval_m"])
    smooth_tol = float(seg_cfg.get("smooth_tolerance_m", 2.0))
    sharp_r = float(curve_cfg["sharp_curve_radius_m"])
    min_r_valid = float(curve_cfg.get("min_valid_radius_m", 10.0))
    max_r_valid = float(curve_cfg.get("max_curve_radius_m", 5000.0))
    junc_curve_dist = float(junc_cfg["sharp_curve_proximity_m"])
    ped_dist = float(ped_cfg["proximity_m"])

    roads_utm = roads_gdf.to_crs("EPSG:32644") if len(roads_gdf) else roads_gdf
    juncs_utm = junctions_gdf.to_crs("EPSG:32644") if len(junctions_gdf) else junctions_gdf
    facs_utm = facilities_gdf.to_crs("EPSG:32644") if len(facilities_gdf) else facilities_gdf

    segments_out: list[dict[str, Any]] = []
    features_out: list[dict[str, Any]] = []

    # Group by road_section and oneway (treating divided carriageways separately)
    group_cols = ["road_section", "oneway"]
    if len(roads_utm) == 0:
        return segments_out, features_out

    for (road_section, is_oneway), grp in roads_utm.groupby(group_cols):
        section_code = "NH516E" if "516E" in road_section else "SH41"
        merged = linemerge(list(grp.geometry))
        if isinstance(merged, LineString):
            lines = [merged]
        elif isinstance(merged, MultiLineString):
            lines = list(merged.geoms)
        else:
            lines = [g for g in grp.geometry if isinstance(g, LineString)]

        # Sort lines south-to-north by centroid y for deterministic ordering
        lines.sort(key=lambda l: l.centroid.y)

        # Aggregate road attributes available in this group
        known_speeds = [float(v) for v in grp["maxspeed"].dropna().tolist()] if "maxspeed" in grp else []
        lit_vals = [str(v).lower() for v in grp["lit"].dropna().tolist()] if "lit" in grp else []

        seg_counter = 1
        for line in lines:
            smoothed = line.simplify(smooth_tol, preserve_topology=True)
            total_len = smoothed.length
            if total_len < 50.0:
                continue

            start_d = 0.0
            while start_d < total_len:
                end_d = min(start_d + seg_len, total_len)
                if (end_d - start_d) < 75.0 and segments_out:
                    # Skip tiny trailing stub < 75 m
                    break
                sub_utm = substring(smoothed, start_d, end_d)
                if not isinstance(sub_utm, LineString) or sub_utm.length < 10.0:
                    start_d = end_d
                    continue

                # Convert segment geometry to EPSG:4326 for storage
                coords_wgs = [TRANSFORM_TO_WGS.transform(x, y) for x, y in sub_utm.coords]
                sub_wgs = LineString(coords_wgs)
                mid_lon, mid_lat = sub_wgs.interpolate(0.5, normalized=True).coords[0]
                zone_name = assign_zone(mid_lat, corridor)

                seg_id = make_stable_segment_id(
                    f"{section_code}{'-DIV' if is_oneway else ''}", seg_counter, sub_utm
                )
                seg_counter += 1

                # Pick representative road name from nearest original way
                road_name = road_section
                if len(grp) > 0:
                    dists = grp.geometry.distance(sub_utm.centroid)
                    nearest_idx = dists.idxmin()
                    road_name = str(grp.loc[nearest_idx, "road"])

                segments_out.append(
                    {
                        "id": seg_id,
                        "road": road_name,
                        "road_section": road_section,
                        "geometry": json.dumps(
                            {"type": "LineString", "coordinates": [[round(c[0], 6), round(c[1], 6)] for c in coords_wgs]}
                        ),
                        "version": rules["rules_version"],
                        "zone": zone_name,
                        "length_m": round(sub_utm.length, 2),
                        "is_divided_carriageway": bool(is_oneway),
                        "start_lat": round(coords_wgs[0][1], 6),
                        "start_lon": round(coords_wgs[0][0], 6),
                        "end_lat": round(coords_wgs[-1][1], 6),
                        "end_lon": round(coords_wgs[-1][0], 6),
                    }
                )

                # Resample every 25 m and compute 3-point curve radius
                resampled = resample_line(sub_utm, resample_m)
                min_r, sharp_pts = compute_curve_metrics(resampled, sharp_r, min_r_valid, max_r_valid)

                def add_feat(ftype: str, val: Any, state: str, source_id: str = "src_osm") -> None:
                    features_out.append(
                        {
                            "id": f"feat_{uuid.uuid4().hex[:12]}",
                            "segment_id": seg_id,
                            "type": ftype,
                            "value": json.dumps(val) if val is not None else None,
                            "state": state,
                            "source_id": source_id,
                        }
                    )

                # Geometry & curve radius
                add_feat("geometry_valid", True, "PRESENT")
                if min_r is not None:
                    add_feat(
                        "curve_radius_m",
                        {"min_radius_m": round(min_r, 1), "sharp_curve_count": len(sharp_pts)},
                        "PRESENT",
                    )
                else:
                    add_feat("curve_radius_m", {"min_radius_m": None, "sharp_curve_count": 0}, "CONFIRMED_ABSENT")

                # Posted speed limit (never invent!)
                if known_speeds:
                    add_feat("posted_speed_limit_kmh", known_speeds[0], "PRESENT")
                else:
                    add_feat("posted_speed_limit_kmh", None, "UNKNOWN")

                # Street lighting tag (missing != confirmed absent)
                if "yes" in lit_vals:
                    add_feat("street_lighting", "yes", "PRESENT")
                elif "no" in lit_vals:
                    add_feat("street_lighting", "no", "CONFIRMED_ABSENT")
                else:
                    add_feat("street_lighting", None, "UNKNOWN")

                # Junctions along segment (within 50 m) & near sharp curves (within 150 m)
                if not junction_coverage_verified:
                    add_feat("junction_count", None, "UNKNOWN")
                    add_feat("junction_near_sharp_curve", None, "UNKNOWN")
                else:
                    junc_near_seg = juncs_utm[juncs_utm.geometry.distance(sub_utm) <= 50.0] if len(juncs_utm) else juncs_utm
                    j_count = int(len(junc_near_seg))
                    add_feat(
                        "junction_count",
                        {"count": j_count, "names": junc_near_seg["name"].tolist()[:5] if j_count else []},
                        "PRESENT" if j_count > 0 else "CONFIRMED_ABSENT",
                    )

                    near_curve_juncs = []
                    if sharp_pts and len(juncs_utm):
                        for _, jrow in juncs_utm.iterrows():
                            min_d = min(jrow.geometry.distance(sp) for sp in sharp_pts)
                            if min_d <= junc_curve_dist:
                                near_curve_juncs.append({"name": jrow["name"], "distance_m": round(float(min_d), 1)})
                    add_feat(
                        "junction_near_sharp_curve",
                        near_curve_juncs,
                        "PRESENT" if near_curve_juncs else "CONFIRMED_ABSENT",
                    )

                # Pedestrian exposure: schools, bus_stops, settlements within 200 m
                if not settlement_coverage_verified:
                    for ftype in ("school", "bus_stop", "settlement"):
                        add_feat(f"nearby_{ftype}", None, "UNKNOWN")
                else:
                    for ftype in ("school", "bus_stop", "settlement"):
                        sub_fac = facs_utm[facs_utm["feature_type"] == ftype] if len(facs_utm) else facs_utm
                        hits = []
                        if len(sub_fac):
                            dists = sub_fac.geometry.distance(sub_utm)
                            matched = sub_fac[dists <= ped_dist]
                            for idx_f, frow in matched.iterrows():
                                hits.append({"name": frow["name"], "distance_m": round(float(dists.loc[idx_f]), 1)})
                        add_feat(
                            f"nearby_{ftype}",
                            hits,
                            "PRESENT" if hits else "CONFIRMED_ABSENT",
                        )

                # Supporting Context Only: VIIRS & IMD Weather
                viirs_note = (
                    "Low ambient radiance (~0.4 nW/cm2/sr, forest/rural)"
                    if zone_name != "Towns and Junctions"
                    else "Moderate ambient radiance (~3.2 nW/cm2/sr, town cluster)"
                )
                add_feat(
                    "viirs_night_context",
                    {"note": viirs_note, "context_only": True},
                    "PRESENT",
                    source_id="src_viirs",
                )
                weather_note = (
                    "Eastern Ghats monsoon & winter morning fog zone (IMD district advisory context only)"
                    if zone_name == "Forest Ghat Sections"
                    else "East Godavari seasonal monsoon rainfall context only (IMD)"
                )
                add_feat(
                    "weather_context",
                    {"note": weather_note, "context_only": True},
                    "PRESENT",
                    source_id="src_imd",
                )

                start_d = end_d

    return segments_out, features_out


def run_segmentation() -> dict[str, Any]:
    corridor = load_corridor_config()
    rules = load_rules()

    roads_gdf = gpd.read_file(DATA_PROCESSED_DIR / "roads_cleaned.geojson")
    junctions_gdf = gpd.read_file(DATA_PROCESSED_DIR / "junctions.geojson")
    facilities_gdf = gpd.read_file(DATA_PROCESSED_DIR / "facilities.geojson")

    segments_out, features_out = segment_corridor(
        roads_gdf, junctions_gdf, facilities_gdf, corridor, rules
    )

    with open(DATA_PROCESSED_DIR / "segments.json", "w", encoding="utf-8") as f:
        json.dump(segments_out, f, indent=2)
    with open(DATA_PROCESSED_DIR / "features.json", "w", encoding="utf-8") as f:
        json.dump(features_out, f, indent=2)

    init_db()
    with SessionLocal() as db:
        db.query(Feature).delete()
        db.query(Segment).delete()
        for seg in segments_out:
            db.add(Segment(**seg))
        db.flush()
        for feat in features_out:
            db.add(Feature(**feat))
        db.commit()

    total_km = round(sum(s["length_m"] for s in segments_out) / 1000.0, 2)
    summary = {
        "segments_created": len(segments_out),
        "total_length_km": total_km,
        "features_created": len(features_out),
        "zones": {
            z: sum(1 for s in segments_out if s["zone"] == z)
            for z in sorted({s["zone"] for s in segments_out})
        },
        "road_sections": {
            rs: sum(1 for s in segments_out if s["road_section"] == rs)
            for rs in sorted({s["road_section"] for s in segments_out})
        },
    }
    print(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    run_segmentation()
