"""
Section 11.4: Threshold Sensitivity Analysis (±20% variation) on the top 10 segments.
"""
from __future__ import annotations

import copy
import json

import geopandas as gpd

from pipeline.data_audit import load_corridor_config
from pipeline.ingest import DATA_PROCESSED_DIR, load_rules
from pipeline.risk_engine import CONFIDENCE_ORDER, corridor_junction_threshold, evaluate_segment
from pipeline.segment import segment_corridor


def run_with_rules(rules_override: dict) -> list[str]:
    corridor = load_corridor_config()
    roads = gpd.read_file(DATA_PROCESSED_DIR / "roads_cleaned.geojson")
    juncs = gpd.read_file(DATA_PROCESSED_DIR / "junctions.geojson")
    facs = gpd.read_file(DATA_PROCESSED_DIR / "facilities.geojson")

    segs, feats = segment_corridor(roads, juncs, facs, corridor, rules_override)
    feats_by_seg: dict = {}
    for f in feats:
        feats_by_seg.setdefault(f["segment_id"], {})[f["type"]] = f

    threshold = corridor_junction_threshold(segs, feats_by_seg, rules_override)
    asmts = [evaluate_segment(s, feats_by_seg.get(s["id"], {}), rules_override, threshold) for s in segs]
    asmts.sort(
        key=lambda a: (
            -a["triggered_count"],
            -a["exposure_count"],
            -CONFIDENCE_ORDER.get(a["confidence"], 0),
            a["segment_id"],
        )
    )
    return [a["segment_id"] for a in asmts[:10]]


def main() -> None:
    base_rules = load_rules()
    base_top10 = run_with_rules(base_rules)

    # -20% tighter thresholds (120 m curve, 120 m junc-curve, 160 m ped)
    tight = copy.deepcopy(base_rules)
    tight["curve_risk"]["sharp_curve_radius_m"] *= 0.8
    tight["junction_risk"]["sharp_curve_radius_m"] *= 0.8
    tight["junction_risk"]["sharp_curve_proximity_m"] *= 0.8
    tight["pedestrian_exposure"]["proximity_m"] *= 0.8
    tight_top10 = run_with_rules(tight)

    # +20% wider thresholds (180 m curve, 180 m junc-curve, 240 m ped)
    wide = copy.deepcopy(base_rules)
    wide["curve_risk"]["sharp_curve_radius_m"] *= 1.2
    wide["junction_risk"]["sharp_curve_radius_m"] *= 1.2
    wide["junction_risk"]["sharp_curve_proximity_m"] *= 1.2
    wide["pedestrian_exposure"]["proximity_m"] *= 1.2
    wide_top10 = run_with_rules(wide)

    overlap_tight = len(set(base_top10) & set(tight_top10))
    overlap_wide = len(set(base_top10) & set(wide_top10))

    result = {
        "base_top10": base_top10,
        "minus_20pct_top10": tight_top10,
        "plus_20pct_top10": wide_top10,
        "overlap_minus_20pct": f"{overlap_tight}/10",
        "overlap_plus_20pct": f"{overlap_wide}/10",
    }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
