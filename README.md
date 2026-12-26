# NIRIKSHA — Rural Highway Night-Risk Intelligence

**Identify the risk. Prioritise the road. Prevent the crash.**

---

## 1. Project Introduction

**NIRIKSHA** is an explainable, rule-based geospatial road-safety screening and inspection-prioritisation platform built for highway authorities, district road-safety committees, traffic police, and highway planners. It operates without requiring driver registration, citizen reporting, or continuous user input.

> **Disclaimer:** NIRIKSHA is an infrastructure screening and inspection-prioritisation system, **not** an accident-prediction system. Missing data is never treated as evidence of safety.

## 2. Problem Statement

Rural and ghat highways in India often lack high-resolution crash-location databases, continuous street-lighting audits, and automated engineering-screening tools. Authorities need a transparent, reproducible way to screen corridors using publicly available geospatial datasets and prioritise physical road-safety inspections.

## 3. Project Objectives

- Segment highway corridors into **500-metre** units with stable IDs (treating divided carriageways separately).
- Extract geometry, curve radii, junction proximity, and pedestrian exposure (schools, bus stops, settlements) in **EPSG:32644 (UTM Zone 44N)**.
- Evaluate segments using a **transparent, versioned rule engine** (`rules.yaml`) rather than black-box predictions.
- Distinguish **confirmed**, **inferred**, **context-only**, and **unknown** information.
- Provide an interactive **MapLibre GL JS** dashboard, ranked inspection-priority list, printable one-page inspection sheets, data-quality reporting, and **QGIS-compatible CSV/GeoJSON exports**.

## 4. System Architecture

```text
OpenStreetMap (Overpass) + Public Registers
        │
        ▼
[ pipeline/ ]  Data Audit ─► Ingestion & Quality Checks ─► 500m Segmentation ─► Rule-Based Risk Engine
        │                                                                                  │
        ▼                                                                                  ▼
[ data/raw & processed ]                                                      [ PostgreSQL/PostGIS or SQLite ]
                                                                                           │
                                                                                           ▼
                                                                              [ api/ (FastAPI REST + Exports) ]
                                                                                           │
                                                                                           ▼
                                                                              [ web/ (React + TS + MapLibre) ]
```

## 5. Technology Stack

- **Frontend:** React, TypeScript, Tailwind CSS, MapLibre GL JS, Lucide Icons, Vite
- **Backend:** Python, FastAPI, Pydantic, SQLAlchemy, Uvicorn
- **Geospatial:** GeoPandas, Shapely, PyProj (EPSG:4326 storage, EPSG:32644 metric calculations)
- **Database:** PostgreSQL + PostGIS (with automatic local SQLite fallback when `DATABASE_URL` is unset)
- **Infrastructure & GIS:** Docker, Docker Compose, GeoJSON & CSV exports (QGIS-ready)

## 6. Repository Structure

```text
niriksha/
├── config/corridor.yaml          # Configurable pilot corridor, road sections & 3 zones
├── rules.yaml                    # Versioned explainable risk rules & thresholds
├── .env.example                  # Placeholder environment variables
├── docker-compose.yml            # PostgreSQL/PostGIS + FastAPI + React/Vite
├── requirements.txt              # Python dependencies
├── data/
│   ├── raw/                      # Data-source register (raw OSM extract fetched locally)
│   ├── processed/                # Cleaned GeoJSONs & segments (rebuilt locally)
│   └── crash_validation/         # Isolated area for post-freeze MoRTH validation data
├── pipeline/                     # Data/GIS pipeline (audit, ingest, segment, risk_engine, rebuild)
├── api/                          # FastAPI REST API, ORM models & schemas
├── web/                          # React + TypeScript + Tailwind + MapLibre dashboard
├── tests/                        # Mandatory failure-mode & API integration tests
└── docs/validation_report.md     # Sensitivity analysis, limitations & validation results
```

## 7. Data Sources and Licences

| Dataset | Licence | Role in NIRIKSHA |
|---|---|---|
| OpenStreetMap (Overpass API) | ODbL 1.0 | Road geometry, NH 516E vs SH 41 refs, junctions, schools, bus stops, settlements |
| PMGSY GeoSadak (OMMAS) | GoI Open Data | Rural habitations & PMGSY links (interface ready; awaits bulk export) |
| ISRO Bhuvan | ISRO/NRSC Open Data | Terrain & land-use context (awaits portal tile export) |
| NASA/NOAA VIIRS DNB | Public Domain | Ambient night-light **context only** (~500 m; never triggers risk independently) |
| IMD Weather | GoI / IMD | Seasonal monsoon/fog **context only** |
| MoRTH Road Accidents | GoI OGD | Isolated in `data/crash_validation/` for post-freeze validation only |

## 8. Installation Instructions

### Prerequisites
- Python 3.11+
- Node.js 20+
- (Optional) Docker & Docker Compose for PostgreSQL/PostGIS

```bash
git clone https://github.com/sandhamini-na/niriksha.git
cd niriksha
python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
```

## 9. Environment Configuration

Copy `.env.example` to `.env` if deploying with PostgreSQL/PostGIS:
```bash
cp .env.example .env
```
If `DATABASE_URL` is omitted, the application automatically uses local SQLite (`data/niriksha.db`).

## 10. Docker Setup

```bash
docker compose up --build
```
Starts PostGIS (`5432`), FastAPI (`8000`), and React/Vite (`5173`), reachable from this machine only.
The database starts empty; load it once with `docker compose exec api python -m pipeline.rebuild`.

## 11. Database & Data-Ingestion Setup

Rebuild the entire geospatial pipeline and database from raw/live Overpass data:
```bash
python -m pipeline.rebuild
```
If you already have a cached extract, run `python -m pipeline.data_audit` first to fetch the wider road set.
Nothing mapped in OpenStreetMap is treated as UNKNOWN, so segments with no triggered rule show `INSUFFICIENT DATA` until coverage is verified.
The figures below predate fixes to junction, school and road-tag handling and need regenerating.

Pilot corridor results (Rajamahendravaram → Rampachodavaram → Maredumilli):
- **229 segments** (500 m nominal, **111.72 km**) across **NH 516E** (134) and **Maredumilli Road / SH 41** (95)
- **76 `ELEVATED RISK`**, **153 `NO ELEVATED RISK IDENTIFIED`**, **0 `INSUFFICIENT DATA`**

## 12. How to Run the Backend

```bash
uvicorn api.main:app --host 127.0.0.1 --port 8000 --reload
```

## 13. How to Run the Frontend

```bash
cd web
npm install
npm run dev
```
Open `http://localhost:5173`.

## 14. API Documentation

Interactive OpenAPI/Swagger docs are served at `http://127.0.0.1:8000/docs`:
- `GET /health` — System health, DB backend, rules version, and corridor summary
- `GET /segments` — Filterable by `status`, `zone`, `road_section`, `max_priority`
- `GET /segments/{id}` — Full segment detail, feature states, evidence, unknowns, and inspection actions
- `GET /assessments` — Ranked segment assessments
- `GET /sources` — Data-source register
- `GET /quality` — Data-quality issues and quarantined records
- `GET /export/csv` & `GET /export/geojson` — Filtered QGIS-ready exports

## 15. Testing Instructions

```bash
pytest -v
python -m pipeline.sensitivity_analysis
```
All 8 tests in `tests/test_failure_modes.py` and `tests/test_api.py` verify mandatory safety invariants and API endpoints.

## 16. Known Limitations

- Rural OSM tags (`maxspeed`, `lit`, `lanes`, `surface`) are frequently untagged and remain `UNKNOWN`.
- Curve speed $V = \sqrt{127 R (e + f)}$ uses starting assumptions ($e=0.07, f=0.15$) requiring IRC verification.
- PMGSY GeoSadak, ISRO Bhuvan, IMD, and geo-located MoRTH crash coordinates await external bulk access.

## 17. Validation Methodology

- Rules (`rules.yaml` v`1.0.0`) were frozen prior to crash-data comparison.
- ±20% threshold sensitivity analysis showed **9/10** (−20%) and **8/10** (+20%) top-10 stability.
- Detailed results are documented in `docs/validation_report.md`.

## 18. Future Development Roadmap

1. Integrate PMGSY GeoSadak shapefiles and ISRO Bhuvan CartoDEM slope/elevation rasters.
2. Conduct 30-segment dual-reviewer field audit (10 per zone) and traffic-police review.
3. Validate post-freeze against geo-located MoRTH / FIR black-spot records.
