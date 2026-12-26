import React, { useEffect, useState } from "react";
import { Download, FileSpreadsheet, Map as MapIcon, ShieldAlert } from "lucide-react";
import { api } from "./api";
import { CorridorMap } from "./components/CorridorMap";
import { DataQualityView } from "./components/DataQualityView";
import { InterventionReportModal } from "./components/InterventionReportModal";
import { OverviewCards } from "./components/OverviewCards";
import { RankedSegmentList } from "./components/RankedSegmentList";
import { SegmentDetailPanel } from "./components/SegmentDetailPanel";
import type {
  DataQualityIssue,
  DataSource,
  GeoJSONFeatureCollection,
  HealthSummary,
  SegmentDetail,
  SegmentSummary,
} from "./types";

export function App() {
  const [tab, setTab] = useState<"dashboard" | "quality">("dashboard");
  const [health, setHealth] = useState<HealthSummary | null>(null);
  const [segments, setSegments] = useState<SegmentSummary[]>([]);
  const [junctions, setJunctions] = useState<GeoJSONFeatureCollection | null>(null);
  const [facilities, setFacilities] = useState<GeoJSONFeatureCollection | null>(null);
  const [sources, setSources] = useState<DataSource[]>([]);
  const [qualityIssues, setQualityIssues] = useState<DataQualityIssue[]>([]);

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [selectedDetail, setSelectedDetail] = useState<SegmentDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [showReportModal, setShowReportModal] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Filters
  const [statusFilter, setStatusFilter] = useState("");
  const [zoneFilter, setZoneFilter] = useState("");
  const [roadFilter, setRoadFilter] = useState("");

  useEffect(() => {
    Promise.all([
      api.getHealth(),
      api.getLayer("junctions"),
      api.getLayer("facilities"),
      api.getSources(),
      api.getQualityIssues(),
    ])
      .then(([h, j, f, src, dq]) => {
        setHealth(h);
        setJunctions(j);
        setFacilities(f);
        setSources(src);
        setQualityIssues(dq);
      })
      .catch((err) => setError(String(err)));
  }, []);

  useEffect(() => {
    api
      .getSegments({
        status: statusFilter || undefined,
        zone: zoneFilter || undefined,
        road_section: roadFilter || undefined,
      })
      .then((segs) => {
        setSegments(segs);
        if (segs.length > 0 && !selectedId) {
          setSelectedId(segs[0].id);
        }
      })
      .catch((err) => setError(String(err)));
  }, [statusFilter, zoneFilter, roadFilter]);

  useEffect(() => {
    if (!selectedId) return;
    setDetailLoading(true);
    api
      .getSegmentDetail(selectedId)
      .then((det) => setSelectedDetail(det))
      .catch((err) => setError(String(err)))
      .finally(() => setDetailLoading(false));
  }, [selectedId]);

  const filterParams = {
    status: statusFilter || undefined,
    zone: zoneFilter || undefined,
    road_section: roadFilter || undefined,
  };

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      {/* Top Government / Infrastructure Header */}
      <header className="no-print border-b border-slate-800 bg-slate-950/95">
        <div className="mx-auto flex max-w-[1600px] flex-wrap items-center justify-between gap-4 px-5 py-3.5">
          <div>
            <div className="flex items-center gap-2.5">
              <span className="rounded bg-sky-600 px-2 py-0.5 font-mono text-xs font-bold tracking-wider text-white">
                NIRIKSHA
              </span>
              <h1 className="text-base font-semibold tracking-tight text-slate-100">
                Rural Highway Night-Risk Intelligence & Inspection Prioritisation
              </h1>
            </div>
            <p className="mt-0.5 text-xs text-slate-400">
              Pilot Corridor: {health?.corridor_name || "Rajamahendravaram → Rampachodavaram → Maredumilli"} •
              Rules v{health?.rules_version || "1.0.0"} •{" "}
              <span className="text-amber-300/90">
                Infrastructure Screening Only — Not an Accident Prediction System
              </span>
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              onClick={() => setTab("dashboard")}
              className={`inline-flex items-center gap-1.5 rounded px-3 py-1.5 text-xs font-medium transition ${
                tab === "dashboard"
                  ? "bg-slate-800 text-white"
                  : "text-slate-400 hover:bg-slate-900 hover:text-slate-200"
              }`}
            >
              <MapIcon className="h-3.5 w-3.5" />
              Corridor Intelligence
            </button>
            <button
              onClick={() => setTab("quality")}
              className={`inline-flex items-center gap-1.5 rounded px-3 py-1.5 text-xs font-medium transition ${
                tab === "quality"
                  ? "bg-slate-800 text-white"
                  : "text-slate-400 hover:bg-slate-900 hover:text-slate-200"
              }`}
            >
              <ShieldAlert className="h-3.5 w-3.5" />
              Data Quality ({qualityIssues.length})
            </button>

            <div className="mx-1 h-5 w-px bg-slate-800" />

            <a
              href={api.getExportCsvUrl(filterParams)}
              className="inline-flex items-center gap-1.5 rounded border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs font-medium text-slate-200 hover:border-slate-500"
            >
              <FileSpreadsheet className="h-3.5 w-3.5 text-emerald-400" />
              Export CSV
            </a>
            <a
              href={api.getExportGeoJsonUrl(filterParams)}
              className="inline-flex items-center gap-1.5 rounded border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs font-medium text-slate-200 hover:border-slate-500"
            >
              <Download className="h-3.5 w-3.5 text-sky-400" />
              Export GeoJSON (QGIS)
            </a>
          </div>
        </div>
      </header>

      <main className="no-print mx-auto max-w-[1600px] space-y-5 p-5">
        {error && (
          <div className="rounded border border-rose-700 bg-rose-950/50 p-3 text-xs text-rose-200">
            Backend connection error: {error}. Ensure FastAPI is running on port 8000.
          </div>
        )}

        {tab === "dashboard" ? (
          <>
            <OverviewCards
              health={health}
              topPriority={segments.filter((s) => s.status === "ELEVATED RISK")}
              onSelectSegment={(id) => setSelectedId(id)}
            />

            {/* Filter Bar */}
            <div className="flex flex-wrap items-center gap-3 rounded-lg border border-slate-800 bg-slate-900/70 px-4 py-2.5 text-xs">
              <span className="font-semibold uppercase tracking-wider text-slate-400">Filters:</span>
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="rounded border border-slate-700 bg-slate-950 px-2.5 py-1 text-slate-200"
              >
                <option value="">All Risk Statuses</option>
                <option value="ELEVATED RISK">ELEVATED RISK</option>
                <option value="NO ELEVATED RISK IDENTIFIED">NO ELEVATED RISK IDENTIFIED</option>
                <option value="INSUFFICIENT DATA">INSUFFICIENT DATA</option>
              </select>

              <select
                value={zoneFilter}
                onChange={(e) => setZoneFilter(e.target.value)}
                className="rounded border border-slate-700 bg-slate-950 px-2.5 py-1 text-slate-200"
              >
                <option value="">All Pilot Zones</option>
                <option value="Towns and Junctions">Towns and Junctions</option>
                <option value="Dark Rural Stretches">Dark Rural Stretches</option>
                <option value="Forest Ghat Sections">Forest Ghat Sections</option>
              </select>

              <select
                value={roadFilter}
                onChange={(e) => setRoadFilter(e.target.value)}
                className="rounded border border-slate-700 bg-slate-950 px-2.5 py-1 text-slate-200"
              >
                <option value="">All Road Sections</option>
                <option value="NH 516E">NH 516E</option>
                <option value="Maredumilli Road (SH 41)">Maredumilli Road (SH 41)</option>
              </select>

              {(statusFilter || zoneFilter || roadFilter) && (
                <button
                  onClick={() => {
                    setStatusFilter("");
                    setZoneFilter("");
                    setRoadFilter("");
                  }}
                  className="text-sky-400 hover:underline"
                >
                  Reset filters
                </button>
              )}
            </div>

            {/* Map + Detail Panel */}
            <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
              <div className="lg:col-span-7">
                <CorridorMap
                  segments={segments}
                  junctions={junctions}
                  facilities={facilities}
                  selectedSegmentId={selectedId}
                  onSelectSegment={(id) => setSelectedId(id)}
                />
              </div>
              <div className="lg:col-span-5">
                <SegmentDetailPanel
                  detail={selectedDetail}
                  loading={detailLoading}
                  onOpenReport={() => setShowReportModal(true)}
                />
              </div>
            </div>

            {/* Ranked Segment Table */}
            <RankedSegmentList
              segments={segments}
              selectedSegmentId={selectedId}
              onSelectSegment={(id) => setSelectedId(id)}
            />
          </>
        ) : (
          <DataQualityView sources={sources} issues={qualityIssues} />
        )}
      </main>

      {showReportModal && (
        <InterventionReportModal
          detail={selectedDetail}
          onClose={() => setShowReportModal(false)}
        />
      )}
    </div>
  );
}

export default App;
