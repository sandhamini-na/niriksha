"""
Phase 1: Data Audit & Pilot Corridor Verification.
Maintains the official data-source register and verifies OpenStreetMap geometry
for the configurable pilot corridor (Rajamahendravaram -> Rampachodavaram -> Maredumilli).
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests
import yaml

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_RAW_DIR = ROOT_DIR / "data" / "raw"
CORRIDOR_CONFIG_PATH = ROOT_DIR / "config" / "corridor.yaml"
OVERPASS_URL = "https://overpass-api.de/api/interpreter"


def load_corridor_config(path: Path = CORRIDOR_CONFIG_PATH) -> dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)["corridor"]


def build_data_source_register(osm_status: str, osm_note: str, osm_date: str | None) -> list[dict[str, Any]]:
    return [
        {
            "id": "src_osm",
            "name": "OpenStreetMap (Overpass API)",
            "licence": "ODbL 1.0",
            "url": "https://overpass-api.de/api/interpreter",
            "download_date": osm_date,
            "precision": "1-10 m (crowd-mapped vector geometry)",
            "coverage": "Rajamahendravaram - Rampachodavaram - Maredumilli corridor (Andhra Pradesh)",
            "status": osm_status,
            "known_limitations": (
                f"{osm_note} Speed limits (maxspeed), street lighting (lit), and lane counts are "
                "frequently untagged on rural Indian highways; missing tags must remain UNKNOWN."
            ),
        },
        {
            "id": "src_pmgsy",
            "name": "PMGSY GeoSadak (OMMAS)",
            "licence": "Government of India Open Data / Public Portal",
            "url": "https://omms.nic.in/",
            "download_date": None,
            "precision": "Village-level / rural road centerline",
            "coverage": "Rural habitations & PMGSY links in East Godavari / ASR District, AP",
            "status": "UNAVAILABLE_BULK_API",
            "known_limitations": (
                "No unauthenticated machine-readable bulk GeoJSON/REST endpoint available for automated "
                "ingestion. Rural facility & habitation cross-checks await manual GeoSadak shapefile export."
            ),
        },
        {
            "id": "src_bhuvan",
            "name": "ISRO Bhuvan (Terrain & Land Use)",
            "licence": "ISRO / NRSC Bhuvan Open Data Policy",
            "url": "https://bhuvan.nrsc.gov.in/",
            "download_date": None,
            "precision": "30 m (Cartosat-1 DEM) / 56 m (LULC)",
            "coverage": "Andhra Pradesh Eastern Ghats / Godavari basin",
            "status": "UNAVAILABLE_BULK_API",
            "known_limitations": (
                "Requires interactive portal login/tile selection for CartoDEM and LULC rasters. "
                "No terrain data is ingested yet; zones are fixed latitude bands from corridor.yaml."
            ),
        },
        {
            "id": "src_viirs",
            "name": "NASA/NOAA VIIRS Day/Night Band (VNP46A4 / EOG)",
            "licence": "Public Domain (NASA/NOAA)",
            "url": "https://eogdata.mines.edu/products/vnl/",
            "download_date": None,
            "precision": "~500 m (15 arc-second pixel)",
            "coverage": "Global / Pilot corridor bounding box",
            "status": "NOT_INGESTED",
            "known_limitations": (
                "~500 m spatial resolution cannot prove whether an individual carriageway or junction has "
                "working street lighting. No VIIRS data is ingested yet; night-light is UNKNOWN for every segment."
            ),
        },
        {
            "id": "src_imd",
            "name": "India Meteorological Department (IMD)",
            "licence": "Government of India / IMD Public Portal",
            "url": "https://mausam.imd.gov.in/",
            "download_date": None,
            "precision": "District / station level (~25-50 km)",
            "coverage": "East Godavari & Alluri Sitharama Raju districts, AP",
            "status": "UNAVAILABLE_LOCAL_FEED",
            "known_limitations": (
                "Station-level rainfall/fog advisories lack 500 m highway spatial precision. "
                "No IMD data is ingested yet; weather is UNKNOWN for every segment."
            ),
        },
        {
            "id": "src_morth",
            "name": "MoRTH Road Accidents in India & Black-Spot Register",
            "licence": "Government of India Open Government Data (OGD)",
            "url": "https://morth.nic.in/road-accident-in-india",
            "download_date": None,
            "precision": "District / Police-station / Black-spot chainage",
            "coverage": "Andhra Pradesh (stored separately in data/crash_validation/)",
            "status": "VALIDATION_ONLY_SEPARATE",
            "known_limitations": (
                "Kept strictly isolated from the risk engine inputs. Used only for post-freeze independent "
                "validation; exact geo-located FIR crash coordinates are not publicly published in bulk."
            ),
        },
    ]


def fetch_osm_corridor(corridor: dict[str, Any], timeout_s: int = 45) -> dict[str, Any] | None:
    bbox = corridor["bbox_wgs84"]
    s, w, n, e = bbox["min_lat"], bbox["min_lon"], bbox["max_lat"], bbox["max_lon"]
    query = f"""
    [out:json][timeout:{timeout_s}];
    (
      way["highway"~"^(trunk|primary|secondary|tertiary|trunk_link|primary_link|secondary_link|tertiary_link|unclassified|residential)$"]({s},{w},{n},{e});
      node["highway"~"^(bus_stop|crossing|traffic_signals|turning_circle)$"]({s},{w},{n},{e});
      node["amenity"~"^(school|college|hospital)$"]({s},{w},{n},{e});
      way["amenity"~"^(school|college|hospital)$"]({s},{w},{n},{e});
      node["place"~"^(city|town|village|hamlet)$"]({s},{w},{n},{e});
      node["public_transport"="platform"]({s},{w},{n},{e});
    );
    out body;
    >;
    out skel qt;
    """
    headers = {
        "User-Agent": "NIRIKSHA-RoadSafety-Pipeline/1.0 (https://github.com/niriksha-safety)",
        "Accept": "application/json",
    }
    resp = requests.post(OVERPASS_URL, data={"data": query}, headers=headers, timeout=timeout_s + 10)
    resp.raise_for_status()
    return resp.json()


def run_audit(force_refresh: bool = False) -> dict[str, Any]:
    DATA_RAW_DIR.mkdir(parents=True, exist_ok=True)
    corridor = load_corridor_config()
    osm_raw_path = DATA_RAW_DIR / "osm_corridor_raw.json"
    register_path = DATA_RAW_DIR / "data_sources_register.json"

    osm_status = "CACHED"
    osm_note = "Loaded cached Overpass API extract."
    osm_data = None

    if force_refresh or not osm_raw_path.exists():
        try:
            print(f"Fetching OpenStreetMap Overpass data for {corridor['name']}...")
            osm_data = fetch_osm_corridor(corridor)
            with open(osm_raw_path, "w", encoding="utf-8") as f:
                json.dump(osm_data, f)
            osm_status = "LIVE_OSM"
            osm_note = f"Live Overpass API fetch succeeded ({len(osm_data.get('elements', []))} elements)."
            print(osm_note)
        except Exception as exc:
            raise RuntimeError(f"Overpass fetch failed and no sample data exists: {exc}") from exc
    else:
        with open(osm_raw_path, "r", encoding="utf-8") as f:
            osm_data = json.load(f)
        osm_status = "LIVE_OSM_CACHED"
        osm_note = f"Using cached Overpass extract ({len(osm_data.get('elements', []))} elements)."

    # Date of the data itself, so that a cached extract can become outdated.
    stamp = (osm_data.get("osm3s") or {}).get("timestamp_osm_base")
    osm_date = stamp[:10] if stamp else datetime.fromtimestamp(
        osm_raw_path.stat().st_mtime, timezone.utc
    ).date().isoformat()
    register = build_data_source_register(osm_status, osm_note, osm_date)
    with open(register_path, "w", encoding="utf-8") as f:
        json.dump(register, f, indent=2)

    # Summarize OSM road refs found
    refs: dict[str, int] = {}
    if osm_data:
        for el in osm_data.get("elements", []):
            if el.get("type") == "way" and "highway" in el.get("tags", {}):
                ref = el["tags"].get("ref", el["tags"].get("name", "untagged"))
                refs[ref] = refs.get(ref, 0) + 1

    summary = {
        "corridor": corridor["name"],
        "osm_status": osm_status,
        "osm_note": osm_note,
        "top_road_refs": sorted(refs.items(), key=lambda x: -x[1])[:15],
        "register_count": len(register),
    }
    print(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    run_audit(force_refresh=True)
