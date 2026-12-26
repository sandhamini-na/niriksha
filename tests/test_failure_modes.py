"""
Section 11 Mandatory Failure Tests for NIRIKSHA:
1. Remove lighting tags -> lighting becomes UNKNOWN (and VIIRS never triggers risk).
2. Remove settlement data -> affected segments cannot retain NO ELEVATED RISK IDENTIFIED.
3. Add invalid coordinates -> record is quarantined.
4. Add outdated data -> displays OUTDATED_DATASET warning.
5. Change a rule -> creates/records a new rules_version.
"""
from __future__ import annotations

import copy
from datetime import datetime, timedelta, timezone

import geopandas as gpd
from shapely.geometry import LineString

from pipeline.data_audit import load_corridor_config
from pipeline.ingest import check_dataset_freshness, load_rules, validate_and_clean_osm
from pipeline.risk_engine import evaluate_segment
from pipeline.segment import segment_corridor


def _sample_road_gdf() -> gpd.GeoDataFrame:
    # ~1.2 km straight road in corridor without sharp curves or lighting
    return gpd.GeoDataFrame(
        [
            {
                "osm_id": 999001,
                "road": "Test Rural Stretch",
                "ref": "NH516E",
                "road_section": "NH 516E",
                "highway": "trunk",
                "oneway": False,
                "maxspeed": None,
                "lit": None,
                "surface": None,
                "lanes": None,
                "geometry": LineString([(81.80, 17.15), (81.80, 17.162)]),
            }
        ],
        crs="EPSG:4326",
    )


def test_1_remove_lighting_tags_becomes_unknown_and_never_triggers_risk():
    corridor = load_corridor_config()
    rules = load_rules()
    roads = _sample_road_gdf()
    empty_pts = gpd.GeoDataFrame(columns=["osm_id", "feature_type", "name", "geometry"], crs="EPSG:4326")

    segs, feats = segment_corridor(
        roads, empty_pts, empty_pts, corridor, rules,
        junction_coverage_verified=True,
        settlement_coverage_verified=True,
    )
    assert len(segs) >= 1
    seg = segs[0]
    feats_by_type = {f["type"]: f for f in feats if f["segment_id"] == seg["id"]}

    assert feats_by_type["street_lighting"]["state"] == "UNKNOWN"
    asmt = evaluate_segment(seg, feats_by_type, rules, corridor_junction_threshold=2)
    assert asmt["status"] == "NO ELEVATED RISK IDENTIFIED"
    assert any("Street lighting" in u for u in asmt["unknowns"])


def test_2_remove_settlement_data_prevents_no_elevated_risk():
    corridor = load_corridor_config()
    rules = load_rules()
    roads = _sample_road_gdf()
    empty_pts = gpd.GeoDataFrame(columns=["osm_id", "feature_type", "name", "geometry"], crs="EPSG:4326")

    # Settlement coverage unverified (removed)
    segs, feats = segment_corridor(
        roads, empty_pts, empty_pts, corridor, rules,
        junction_coverage_verified=True,
        settlement_coverage_verified=False,
    )
    seg = segs[0]
    feats_by_type = {f["type"]: f for f in feats if f["segment_id"] == seg["id"]}

    assert feats_by_type["nearby_settlement"]["state"] == "UNKNOWN"
    asmt = evaluate_segment(seg, feats_by_type, rules, corridor_junction_threshold=2)
    assert asmt["status"] == "INSUFFICIENT DATA"
    assert asmt["status"] != "NO ELEVATED RISK IDENTIFIED"


def test_3_invalid_coordinates_are_quarantined():
    corridor = load_corridor_config()
    bad_osm = {
        "elements": [
            {"type": "node", "id": 1, "lat": 999.0, "lon": 81.8},  # Invalid latitude!
            {"type": "node", "id": 2, "lat": "NaN", "lon": 81.8},  # NaN latitude!
        ]
    }
    _, _, _, issues = validate_and_clean_osm(bad_osm, corridor)
    quarantined = [i for i in issues if i["category"] == "INVALID_COORDINATES" and i["severity"] == "QUARANTINED"]
    assert len(quarantined) == 2


def test_4_outdated_dataset_triggers_warning():
    old_date = (datetime.now(timezone.utc).date() - timedelta(days=500)).isoformat()
    sources = [{"id": "src_old", "name": "Old Test Dataset", "download_date": old_date, "status": "CACHED"}]
    issues = check_dataset_freshness(sources, max_age_days=365)
    assert len(issues) == 1
    assert issues[0]["category"] == "OUTDATED_DATASET"
    assert issues[0]["severity"] == "WARNING"


def test_5_rule_change_records_new_rules_version():
    corridor = load_corridor_config()
    rules_v2 = copy.deepcopy(load_rules())
    rules_v2["rules_version"] = "2.0.0-test"

    roads = _sample_road_gdf()
    empty_pts = gpd.GeoDataFrame(columns=["osm_id", "feature_type", "name", "geometry"], crs="EPSG:4326")
    segs, feats = segment_corridor(roads, empty_pts, empty_pts, corridor, rules_v2)
    seg = segs[0]
    feats_by_type = {f["type"]: f for f in feats if f["segment_id"] == seg["id"]}

    asmt = evaluate_segment(seg, feats_by_type, rules_v2, corridor_junction_threshold=2)
    assert asmt["rules_version"] == "2.0.0-test"
