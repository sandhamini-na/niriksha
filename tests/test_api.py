"""API integration tests for NIRIKSHA FastAPI backend."""
from __future__ import annotations

from fastapi.testclient import TestClient

from api.main import app

client = TestClient(app)


def test_health_endpoint():
    resp = client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["total_segments"] > 0
    assert data["rules_version"] == "1.0.0"


def test_segments_and_detail_endpoints():
    resp = client.get("/segments")
    assert resp.status_code == 200
    segs = resp.json()
    assert len(segs) > 0

    first_id = segs[0]["id"]
    det = client.get(f"/segments/{first_id}")
    assert det.status_code == 200
    body = det.json()
    assert body["id"] == first_id
    assert "evidence" in body
    assert "unknowns" in body
    assert "recommended_inspections" in body


def test_filtering_and_exports():
    elev = client.get("/segments", params={"status": "ELEVATED RISK"}).json()
    assert all(s["status"] == "ELEVATED RISK" for s in elev)

    csv_resp = client.get("/export/csv")
    assert csv_resp.status_code == 200
    assert "rank_inspection_priority" in csv_resp.text

    gj_resp = client.get("/export/geojson")
    assert gj_resp.status_code == 200
    gj = gj_resp.json()
    assert gj["type"] == "FeatureCollection"
    assert len(gj["features"]) > 0
