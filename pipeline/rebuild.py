"""
Reproducible end-to-end database rebuild script from raw datasets.
Usage: python -m pipeline.rebuild
"""
from __future__ import annotations

import json

from pipeline.data_audit import run_audit
from pipeline.ingest import run_ingestion
from pipeline.risk_engine import run_risk_assessment
from pipeline.segment import run_segmentation


def rebuild_all(refresh_osm: bool = False) -> dict:
    audit_res = run_audit(force_refresh=refresh_osm)
    ingest_res = run_ingestion()
    seg_res = run_segmentation()
    risk_res = run_risk_assessment()
    return {
        "audit": audit_res,
        "ingestion": ingest_res,
        "segmentation": seg_res,
        "risk_assessment": risk_res,
    }


if __name__ == "__main__":
    result = rebuild_all(refresh_osm=False)
    print("\n=== NIRIKSHA DATABASE REBUILD COMPLETE ===")
    print(json.dumps(result["risk_assessment"], indent=2))
