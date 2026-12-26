# NIRIKSHA — Validation, Limitations & Safety Compliance Report

> The dataset status and sensitivity figures below predate fixes to junction, school and road-tag handling. Regenerate them before citing.

## 1. Non-Negotiable Safety Principles Enforced

- **No "Completely Safe" Labels**: Segments without triggered rules are classified strictly as `NO ELEVATED RISK IDENTIFIED`, never "safe".
- **Missing Data Never Reduces Risk**: Untagged `maxspeed` and `lit` attributes remain `UNKNOWN`. If geometry, junction coverage, or settlement coverage is unverified, segments are classified as `INSUFFICIENT DATA`.
- **No Accident Prediction Claims**: Rankings represent **engineering inspection priority** (triggered hazards, nearby human exposure, assessment confidence), NOT crash probability.
- **VIIRS & Weather Context Only**: Satellite night-light (`src_viirs`) and IMD weather (`src_imd`) are supporting context only and never trigger risk classifications independently.
- **IRC Verification Required**: Curve speed formula $V = \sqrt{127 \cdot R \cdot (e + f)}$ uses starting assumptions ($e = 0.07$, $f = 0.15$) that require field verification against current Indian Roads Congress (IRC) guidance. Advisory speeds never override legal speed limits.

---

## 2. Dataset Availability & Known Limitations

| Dataset | Status | Limitation |
|---|---|---|
| OpenStreetMap (Overpass API) | `LIVE_OSM` (19,194 elements) | `maxspeed`, `lit`, `lanes`, and `surface` are frequently untagged on rural highways; stored as `UNKNOWN`. |
| PMGSY GeoSadak (OMMAS) | `UNAVAILABLE_BULK_API` | No unauthenticated bulk GeoJSON/REST endpoint; awaits manual shapefile export. |
| ISRO Bhuvan (DEM / LULC) | `UNAVAILABLE_BULK_API` | Requires interactive portal login/tile selection for CartoDEM & LULC rasters. |
| NASA/NOAA VIIRS DNB | `CONTEXT_ONLY_SAMPLE` | ~500 m pixel resolution cannot prove individual road or junction illumination. |
| IMD Weather | `UNAVAILABLE_LOCAL_FEED` | Station-level advisories (~25–50 km) lack 500 m highway spatial precision. |
| MoRTH Crash / Black-Spot Data | `VALIDATION_ONLY_SEPARATE` | Isolated in `data/crash_validation/`; exact FIR coordinates are not publicly published in bulk. |

---

## 3. Threshold Sensitivity Analysis (±20% Variation)

Executed via `python -m pipeline.sensitivity_analysis` on `rules.yaml` v`1.0.0` (229 segments, 111.72 km):

- **Baseline Top 10**: `SH41-DIV-007-4081AB`, `NH516E-028-08A28C`, `NH516E-DIV-018-E5D2F5`, `NH516E-DIV-005-58B891`, `NH516E-DIV-032-190FBF`, `NH516E-089-8D9736`, `NH516E-039-CB728E`, `NH516E-054-3B79AE`, `NH516E-063-920442`, `NH516E-064-1605DE`.
- **−20% Tighter Thresholds** (120 m curve/junction, 160 m pedestrian): **9/10 overlap** with baseline top 10.
- **+20% Wider Thresholds** (180 m curve/junction, 240 m pedestrian): **8/10 overlap** with baseline top 10; top 5 segments unchanged.

---

## 4. Crash-Location Validation Status

Risk rules (`rules.yaml` v`1.0.0`) were frozen prior to any crash-location comparison. Because geo-located MoRTH / FIR crash coordinates for the Rajamahendravaram–Maredumilli corridor are not yet available in `data/crash_validation/`, no empirical crash-capture accuracy metrics are claimed or invented. Independent human review of 30 segments (10 per zone) and external traffic-police/IRC expert review are scheduled as field validation steps.

---

## 5. Automated Failure & Integration Tests (`pytest`)

All 8 tests in `tests/test_failure_modes.py` and `tests/test_api.py` passed:
1. Removing lighting tags sets `street_lighting` to `UNKNOWN` and never triggers risk independently.
2. Removing settlement coverage prevents `NO ELEVATED RISK IDENTIFIED` (forces `INSUFFICIENT DATA`).
3. Invalid/NaN coordinates are quarantined under `INVALID_COORDINATES`.
4. Outdated datasets trigger `OUTDATED_DATASET` warnings.
5. Rule changes record a new `rules_version` on assessments.
6. FastAPI `/health`, `/segments`, `/segments/{id}`, `/export/csv`, and `/export/geojson` all return valid responses.
