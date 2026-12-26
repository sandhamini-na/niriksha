"""
Phase 2: Data Ingestion, Cleaning, Data-Quality Checks & Storage.
Reads raw OSM Overpass extract (never mutating data/raw/), applies data-quality
checks (invalid coords, duplicates, missing geometry, incomplete attributes, outdated datasets),
and writes cleaned GeoJSONs to data/processed/ plus SOURCE & DATA_QUALITY_ISSUE rows to DB.
"""
from __future__ import annotations

import json
import math
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import geopandas as gpd
import yaml
from shapely.geometry import LineString, Point

from api.database import SessionLocal, init_db
from api.models import DataQualityIssue, Source
from pipeline.data_audit import DATA_RAW_DIR, load_corridor_config, run_audit

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_PROCESSED_DIR = ROOT_DIR / "data" / "processed"
RULES_PATH = ROOT_DIR / "rules.yaml"


def load_rules(path: Path = RULES_PATH) -> dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def is_valid_coord(lat: Any, lon: Any) -> bool:
    if lat is None or lon is None:
        return False
    try:
        lat_f = float(lat)
        lon_f = float(lon)
    except (TypeError, ValueError):
        return False
    if math.isnan(lat_f) or math.isnan(lon_f):
        return False
    return -90.0 <= lat_f <= 90.0 and -180.0 <= lon_f <= 180.0


def check_dataset_freshness(
    sources: list[dict[str, Any]], max_age_days: int
) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    today = datetime.now(timezone.utc).date()
    for src in sources:
        dl_date = src.get("download_date")
        if not dl_date:
            issues.append(
                {
                    "id": f"dq_{uuid.uuid4().hex[:10]}",
                    "source_id": src["id"],
                    "category": "OUTDATED_DATASET",
                    "severity": "WARNING",
                    "record_ref": src["id"],
                    "detail": f"Dataset '{src['name']}' has no local download_date ({src.get('status')}).",
                    "detected_at": today.isoformat(),
                }
            )
            continue
        try:
            parsed = datetime.fromisoformat(dl_date).date()
            age = (today - parsed).days
            if age > max_age_days:
                issues.append(
                    {
                        "id": f"dq_{uuid.uuid4().hex[:10]}",
                        "source_id": src["id"],
                        "category": "OUTDATED_DATASET",
                        "severity": "WARNING",
                        "record_ref": src["id"],
                        "detail": f"Dataset '{src['name']}' is {age} days old (limit: {max_age_days} days).",
                        "detected_at": today.isoformat(),
                    }
                )
        except ValueError:
            issues.append(
                {
                    "id": f"dq_{uuid.uuid4().hex[:10]}",
                    "source_id": src["id"],
                    "category": "OUTDATED_DATASET",
                    "severity": "WARNING",
                    "record_ref": src["id"],
                    "detail": f"Dataset '{src['name']}' has unparseable download_date '{dl_date}'.",
                    "detected_at": today.isoformat(),
                }
            )
    return issues


def validate_and_clean_osm(
    osm_data: dict[str, Any],
    corridor: dict[str, Any],
) -> tuple[gpd.GeoDataFrame, gpd.GeoDataFrame, gpd.GeoDataFrame, list[dict[str, Any]]]:
    """
    Validate raw OSM elements, quarantine invalid coordinates / missing geometries,
    deduplicate features, and classify NH 516E vs Maredumilli Road (SH 41).
    """
    now_iso = datetime.now(timezone.utc).date().isoformat()
    dq_issues: list[dict[str, Any]] = []

    raw_nodes: dict[int, tuple[float, float]] = {}
    seen_element_keys: set[tuple[str, int]] = set()
    elements = osm_data.get("elements", [])

    # 1. Index nodes and check coordinates
    for el in elements:
        key = (el.get("type", ""), int(el.get("id", -1)))
        if key in seen_element_keys:
            # Overpass "out skel" repeats nodes without tags; that is not a data fault.
            if not el.get("tags"):
                continue
            dq_issues.append(
                {
                    "id": f"dq_{uuid.uuid4().hex[:10]}",
                    "source_id": "src_osm",
                    "category": "DUPLICATE_FEATURE",
                    "severity": "WARNING",
                    "record_ref": f"{key[0]}/{key[1]}",
                    "detail": f"Duplicate OSM element {key[0]}/{key[1]} skipped.",
                    "detected_at": now_iso,
                }
            )
            continue
        seen_element_keys.add(key)

        if el.get("type") == "node":
            lat, lon = el.get("lat"), el.get("lon")
            if not is_valid_coord(lat, lon):
                dq_issues.append(
                    {
                        "id": f"dq_{uuid.uuid4().hex[:10]}",
                        "source_id": "src_osm",
                        "category": "INVALID_COORDINATES",
                        "severity": "QUARANTINED",
                        "record_ref": f"node/{el.get('id')}",
                        "detail": f"Invalid node coordinates lat={lat}, lon={lon}; record quarantined.",
                        "detected_at": now_iso,
                    }
                )
                continue
            raw_nodes[int(el["id"])] = (float(lon), float(lat))

    # Build match refs from corridor config
    nh_refs = {r.replace(" ", "").upper() for r in corridor["road_sections"][0]["match_refs"]}
    sh_refs = {r.replace(" ", "").upper() for r in corridor["road_sections"][1]["match_refs"]}

    road_rows: list[dict[str, Any]] = []
    node_neighbours: dict[int, set[int]] = {}

    def link(ids: list[int]) -> None:
        for a, b in zip(ids, ids[1:]):
            node_neighbours.setdefault(a, set()).add(b)
            node_neighbours.setdefault(b, set()).add(a)

    incomplete_attr_counts = {"maxspeed": 0, "lit": 0, "lanes": 0, "surface": 0}

    # 2. Extract corridor highway ways (NH 516E & SH 41 / Maredumilli Road)
    for el in elements:
        if el.get("type") != "way":
            continue
        tags = el.get("tags", {})
        hw = tags.get("highway")
        if not hw:
            continue

        ref_raw = tags.get("ref", "")
        ref_norm = ref_raw.replace(" ", "").upper()
        name = tags.get("name", "")

        # Keep ways belonging to NH 516E or SH 41 / Maredumilli Road
        is_nh = ref_norm in nh_refs or "516E" in ref_norm
        is_sh = (
            ref_norm in sh_refs
            or "MAREDUMILLI" in name.upper()
            or "RAMPACHODAVARAM" in name.upper()
        )
        if not (is_nh or is_sh):
            # Still count node degree for junction detection on connecting roads
            link(el.get("nodes", []))
            continue

        node_ids = el.get("nodes", [])
        coords = [raw_nodes[nid] for nid in node_ids if nid in raw_nodes]
        if len(coords) < 2:
            dq_issues.append(
                {
                    "id": f"dq_{uuid.uuid4().hex[:10]}",
                    "source_id": "src_osm",
                    "category": "MISSING_GEOMETRY",
                    "severity": "QUARANTINED",
                    "record_ref": f"way/{el.get('id')}",
                    "detail": f"Way {el.get('id')} has fewer than 2 valid coordinate nodes; quarantined.",
                    "detected_at": now_iso,
                }
            )
            continue

        link(node_ids)

        # Track incomplete road attributes (never treat missing as confirmed absent)
        for attr in incomplete_attr_counts:
            if not tags.get(attr):
                incomplete_attr_counts[attr] += 1

        road_section = "NH 516E" if is_nh else "Maredumilli Road (SH 41)"
        road_name = name or (ref_raw if ref_raw else road_section)
        oneway = tags.get("oneway", "no") in ("yes", "1", "true", "-1")

        maxspeed_val = None
        if tags.get("maxspeed"):
            try:
                maxspeed_val = float(str(tags["maxspeed"]).split()[0])
            except ValueError:
                maxspeed_val = None

        road_rows.append(
            {
                "osm_id": int(el["id"]),
                "road": road_name,
                "ref": ref_raw or road_section,
                "road_section": road_section,
                "highway": hw,
                "oneway": oneway,
                "maxspeed": maxspeed_val,
                "lit": tags.get("lit"),
                "surface": tags.get("surface"),
                "lanes": tags.get("lanes"),
                "geometry": LineString(coords),
            }
        )

    for attr, cnt in incomplete_attr_counts.items():
        if cnt > 0:
            dq_issues.append(
                {
                    "id": f"dq_{uuid.uuid4().hex[:10]}",
                    "source_id": "src_osm",
                    "category": "INCOMPLETE_ATTRIBUTES",
                    "severity": "WARNING",
                    "record_ref": f"osm_ways:{attr}",
                    "detail": f"{cnt} corridor road ways lack '{attr}' tag; stored as UNKNOWN (never assumed safe/absent).",
                    "detected_at": now_iso,
                }
            )

    roads_gdf = gpd.GeoDataFrame(road_rows, crs="EPSG:4326") if road_rows else gpd.GeoDataFrame(
        columns=["osm_id", "road", "ref", "road_section", "highway", "oneway", "maxspeed", "lit", "surface", "lanes", "geometry"],
        crs="EPSG:4326",
    )

    # 3. Extract junctions (nodes with >= 3 road arms or tagged crossing/traffic_signals/turning_circle)
    corridor_node_ids = {
        nid
        for el in elements
        if el.get("type") == "way"
        and (
            el.get("tags", {}).get("ref", "").replace(" ", "").upper() in (nh_refs | sh_refs)
            or "MAREDUMILLI" in el.get("tags", {}).get("name", "").upper()
        )
        for nid in el.get("nodes", [])
    }

    junction_rows: list[dict[str, Any]] = []
    seen_junc_coords: set[tuple[float, float]] = set()
    for nid in corridor_node_ids:
        if nid not in raw_nodes:
            continue
        degree = len(node_neighbours.get(nid, ()))
        if degree >= 3:
            lon, lat = raw_nodes[nid]
            rounded = (round(lon, 5), round(lat, 5))
            if rounded in seen_junc_coords:
                continue
            seen_junc_coords.add(rounded)
            junction_rows.append(
                {
                    "osm_id": nid,
                    "feature_type": "junction",
                    "degree": degree,
                    "name": f"Junction ({degree}-way)",
                    "geometry": Point(lon, lat),
                }
            )

    # 4. Extract facilities (schools, bus_stops, settlements)
    facility_rows: list[dict[str, Any]] = []
    seen_fac_coords: set[tuple[str, float, float]] = set()
    for el in elements:
        tags = el.get("tags", {})
        if not tags:
            continue
        nid = int(el.get("id", -1))
        if el.get("type") == "node" and nid in raw_nodes:
            lon, lat = raw_nodes[nid]
        elif el.get("type") == "way" and tags.get("amenity") in ("school", "college"):
            # Schools are often mapped as building/campus outlines, not points.
            pts = [raw_nodes[n] for n in dict.fromkeys(el.get("nodes", [])) if n in raw_nodes]
            if not pts:
                continue
            lon = sum(p[0] for p in pts) / len(pts)
            lat = sum(p[1] for p in pts) / len(pts)
        else:
            continue

        ftype = None
        if tags.get("amenity") in ("school", "college"):
            ftype = "school"
        elif tags.get("highway") == "bus_stop" or tags.get("public_transport") == "platform":
            ftype = "bus_stop"
        elif tags.get("place") in ("city", "town", "village", "hamlet"):
            ftype = "settlement"
        elif tags.get("highway") in ("traffic_signals", "turning_circle", "crossing"):
            # Add tagged signal/crossing as junction/crossing if not already present
            rounded = (round(lon, 5), round(lat, 5))
            if rounded not in seen_junc_coords:
                seen_junc_coords.add(rounded)
                junction_rows.append(
                    {
                        "osm_id": nid,
                        "feature_type": "junction",
                        "degree": max(2, len(node_neighbours.get(nid, ()))),
                        "name": tags.get("name") or tags.get("highway", "junction"),
                        "geometry": Point(lon, lat),
                    }
                )
            continue

        if ftype:
            key = (ftype, round(lon, 5), round(lat, 5))
            if key in seen_fac_coords:
                continue
            seen_fac_coords.add(key)
            facility_rows.append(
                {
                    "osm_id": nid,
                    "feature_type": ftype,
                    "name": tags.get("name") or ftype.replace("_", " ").title(),
                    "place_type": tags.get("place", ""),
                    "geometry": Point(lon, lat),
                }
            )

    junctions_gdf = gpd.GeoDataFrame(junction_rows, crs="EPSG:4326") if junction_rows else gpd.GeoDataFrame(
        columns=["osm_id", "feature_type", "degree", "name", "geometry"], crs="EPSG:4326"
    )
    facilities_gdf = gpd.GeoDataFrame(facility_rows, crs="EPSG:4326") if facility_rows else gpd.GeoDataFrame(
        columns=["osm_id", "feature_type", "name", "place_type", "geometry"], crs="EPSG:4326"
    )
    return roads_gdf, junctions_gdf, facilities_gdf, dq_issues


def run_ingestion() -> dict[str, Any]:
    DATA_PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    corridor = load_corridor_config()
    rules = load_rules()

    osm_raw_path = DATA_RAW_DIR / "osm_corridor_raw.json"
    register_path = DATA_RAW_DIR / "data_sources_register.json"
    if not osm_raw_path.exists() or not register_path.exists():
        run_audit(force_refresh=False)

    with open(osm_raw_path, "r", encoding="utf-8") as f:
        osm_data = json.load(f)
    with open(register_path, "r", encoding="utf-8") as f:
        sources = json.load(f)

    roads_gdf, junctions_gdf, facilities_gdf, dq_issues = validate_and_clean_osm(osm_data, corridor)
    max_age = int(rules.get("data_quality", {}).get("max_dataset_age_days", 365))
    dq_issues.extend(check_dataset_freshness(sources, max_age))

    roads_gdf.to_file(DATA_PROCESSED_DIR / "roads_cleaned.geojson", driver="GeoJSON")
    junctions_gdf.to_file(DATA_PROCESSED_DIR / "junctions.geojson", driver="GeoJSON")
    facilities_gdf.to_file(DATA_PROCESSED_DIR / "facilities.geojson", driver="GeoJSON")
    with open(DATA_PROCESSED_DIR / "quality_issues.json", "w", encoding="utf-8") as f:
        json.dump(dq_issues, f, indent=2)

    # Persist SOURCE and DATA_QUALITY_ISSUE to DB
    init_db()
    with SessionLocal() as db:
        db.query(DataQualityIssue).delete()
        # Update in place: features hold foreign keys to sources (PostgreSQL enforces them).
        for src in sources:
            db.merge(Source(**src))
        for issue in dq_issues:
            db.add(DataQualityIssue(**issue))
        db.commit()

    summary = {
        "roads_count": len(roads_gdf),
        "nh516e_ways": int((roads_gdf["road_section"] == "NH 516E").sum()) if len(roads_gdf) else 0,
        "sh41_ways": int((roads_gdf["road_section"] == "Maredumilli Road (SH 41)").sum()) if len(roads_gdf) else 0,
        "junctions_count": len(junctions_gdf),
        "facilities_count": len(facilities_gdf),
        "quality_issues_count": len(dq_issues),
    }
    print(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    run_ingestion()
