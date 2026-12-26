"""Run API tests against a throwaway database, never the real one."""
import os
import tempfile

os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/test.db"

from api.database import SessionLocal, init_db  # noqa: E402
from api.models import Assessment, Segment  # noqa: E402

init_db()
with SessionLocal() as db:
    db.add(Segment(id="T-001", road="=HYPERLINK(1)", road_section="NH 516E", version="1.0.0",
                   geometry='{"type":"LineString","coordinates":[[81.8,17.1],[81.8,17.105]]}',
                   zone="Dark Rural Stretches", length_m=500, start_lat=17.1, start_lon=81.8,
                   end_lat=17.105, end_lon=81.8))
    db.add(Assessment(id="A-001", segment_id="T-001", status="ELEVATED RISK", rank=1, confidence="HIGH",
                      reasons="[]", unknowns="[]", evidence="{}", recommended_inspections="[]",
                      rules_version="1.0.0", assessment_date="2026-12-26"))
    db.commit()
