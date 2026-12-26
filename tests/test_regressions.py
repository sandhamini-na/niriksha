from fastapi.testclient import TestClient

from api.main import app
from pipeline.data_audit import load_corridor_config
from pipeline.ingest import load_rules, validate_and_clean_osm
from pipeline.segment import segment_corridor


def _node(i, lat, lon, **tags):
    return {"type": "node", "id": i, "lat": lat, "lon": lon, **({"tags": tags} if tags else {})}


def _way(i, nodes, **tags):
    return {"type": "way", "id": i, "nodes": nodes, "tags": tags}


OSM = {"elements": [
    _node(1, 17.10, 81.80), _node(2, 17.109, 81.80), _node(3, 17.118, 81.80),
    _node(4, 17.109, 81.801), _node(5, 17.101, 81.8005),
    _way(10, [1, 2], highway="trunk", ref="NH516E", maxspeed="80", lit="yes"),
    _way(11, [2, 3], highway="trunk", ref="NH516E"),
    _way(12, [2, 4], highway="residential"),  # T-junction
    _way(13, [5], amenity="school"),
    _node(1, 17.10, 81.80),  # "out skel" repeat
]}


def _run():
    corridor = load_corridor_config()
    roads, juncs, facs, issues = validate_and_clean_osm(OSM, corridor)
    segs, feats = segment_corridor(roads, juncs, facs, corridor, load_rules())
    segs.sort(key=lambda s: s["start_lat"])
    by = [{f["type"]: f for f in feats if f["segment_id"] == s["id"]} for s in segs]
    return juncs, facs, issues, by


def test_t_junction_way_school_and_skel_repeat():
    juncs, facs, issues, _ = _run()
    assert len(juncs) == 1
    assert list(facs["feature_type"]) == ["school"]
    assert not [i for i in issues if i["category"] == "DUPLICATE_FEATURE"]


def test_road_tags_do_not_leak_to_other_segments():
    *_, by = _run()
    assert by[0]["posted_speed_limit_kmh"]["state"] == "PRESENT"
    assert by[-1]["posted_speed_limit_kmh"]["state"] == "UNKNOWN"
    assert by[-1]["street_lighting"]["state"] == "UNKNOWN"
    assert by[0]["viirs_night_context"]["state"] == "UNKNOWN"


def test_csv_formula_and_cors():
    client = TestClient(app)
    assert "'=HYPERLINK" in client.get("/export/csv").text
    r = client.get("/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in r.headers


def test_unmapped_is_unknown_not_safe():
    from pipeline.risk_engine import evaluate_segment

    rules = load_rules()
    roads, *_ = validate_and_clean_osm(OSM, load_corridor_config())
    empty = validate_and_clean_osm({"elements": []}, load_corridor_config())
    segs, feats = segment_corridor(roads, empty[1], empty[2], load_corridor_config(), rules)
    for seg in segs:
        by = {f["type"]: f for f in feats if f["segment_id"] == seg["id"]}
        assert by["nearby_school"]["state"] == "UNKNOWN"
        assert by["junction_count"]["state"] == "UNKNOWN"
        assert evaluate_segment(seg, by, rules, 2)["status"] == "INSUFFICIENT DATA"
