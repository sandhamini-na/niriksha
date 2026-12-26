import React from "react";
import { AlertCircle, ClipboardList, FileText, HelpCircle, ShieldCheck } from "lucide-react";
import type { SegmentDetail } from "../types";

interface SegmentDetailPanelProps {
  detail: SegmentDetail | null;
  loading: boolean;
  onOpenReport: () => void;
}

export const SegmentDetailPanel: React.FC<SegmentDetailPanelProps> = ({
  detail,
  loading,
  onOpenReport,
}) => {
  if (loading) {
    return (
      <div className="flex h-[520px] items-center justify-center rounded-lg border border-slate-800 bg-slate-900/90 text-sm text-slate-400">
        Loading segment assessment...
      </div>
    );
  }

  if (!detail) {
    return (
      <div className="flex h-[520px] flex-col items-center justify-center rounded-lg border border-slate-800 bg-slate-900/90 p-6 text-center text-sm text-slate-400">
        <ShieldCheck className="mb-2 h-8 w-8 text-slate-600" />
        <p className="font-medium text-slate-300">Select a highway segment</p>
        <p className="mt-1 text-xs">
          Click any 500 m segment on the map or in the ranked table to inspect risk triggers,
          evidence, missing data, and recommended engineering inspections.
        </p>
      </div>
    );
  }

  const statusColor =
    detail.status === "ELEVATED RISK"
      ? "border-rose-700 bg-rose-950/60 text-rose-300"
      : detail.status === "INSUFFICIENT DATA"
      ? "border-amber-700 bg-amber-950/60 text-amber-300"
      : "border-emerald-700 bg-emerald-950/60 text-emerald-300";

  return (
    <div className="flex h-[520px] flex-col overflow-hidden rounded-lg border border-slate-800 bg-slate-900/90">
      <div className="flex items-start justify-between gap-2 border-b border-slate-800 p-4">
        <div>
          <div className="flex items-center gap-2">
            <span className="font-mono text-sm font-bold text-sky-300">{detail.id}</span>
            <span className={`rounded border px-2 py-0.5 text-[10px] font-semibold ${statusColor}`}>
              {detail.status}
            </span>
          </div>
          <p className="mt-1 text-xs text-slate-300">
            {detail.road} ({detail.road_section}) • {detail.zone}
          </p>
          <p className="mt-0.5 font-mono text-[11px] text-slate-400">
            Priority #{detail.rank} • Confidence: {detail.confidence} • Length: {detail.length_m} m •
            Rules v{detail.rules_version}
          </p>
        </div>
        <button
          onClick={onOpenReport}
          className="inline-flex shrink-0 items-center gap-1.5 rounded bg-sky-600 px-2.5 py-1.5 text-xs font-medium text-white transition hover:bg-sky-500"
        >
          <FileText className="h-3.5 w-3.5" />
          Inspection Sheet
        </button>
      </div>

      <div className="flex-1 space-y-4 overflow-y-auto p-4 text-xs">
        {/* Location */}
        <div className="rounded border border-slate-800 bg-slate-950/70 p-2.5">
          <div className="font-semibold text-slate-300">Geographic Coordinates (EPSG:4326)</div>
          <div className="mt-1 font-mono text-[11px] text-slate-400">
            Start: {detail.start_lat}, {detail.start_lon} → End: {detail.end_lat}, {detail.end_lon}
          </div>
        </div>

        {/* Triggered Hazards */}
        <div>
          <h3 className="mb-1.5 flex items-center gap-1.5 font-semibold text-slate-200">
            <AlertCircle className="h-3.5 w-3.5 text-rose-400" />
            Triggered Risk Indicators ({detail.reasons.length})
          </h3>
          {detail.reasons.length === 0 ? (
            <p className="rounded border border-slate-800 bg-slate-950/50 p-2.5 text-slate-400">
              No screening triggers fired under rules v{detail.rules_version}. Note: This does not
              certify the segment as completely safe.
            </p>
          ) : (
            <ul className="space-y-1.5">
              {detail.reasons.map((r, i) => (
                <li key={i} className="rounded border border-rose-900/50 bg-rose-950/20 p-2.5">
                  <div className="font-semibold text-rose-200">
                    [{r.rule}] {r.title}
                  </div>
                  <div className="mt-0.5 text-slate-300">{r.detail}</div>
                </li>
              ))}
            </ul>
          )}
        </div>

        {/* Suggested Inspections */}
        {detail.recommended_inspections.length > 0 && (
          <div>
            <h3 className="mb-1.5 flex items-center gap-1.5 font-semibold text-slate-200">
              <ClipboardList className="h-3.5 w-3.5 text-sky-400" />
              Suggested Engineering Inspections
            </h3>
            <ul className="list-inside list-disc space-y-1 rounded border border-slate-800 bg-slate-950/50 p-2.5 text-slate-300">
              {detail.recommended_inspections.map((item, idx) => (
                <li key={idx}>{item}</li>
              ))}
            </ul>
          </div>
        )}

        {/* Supporting Evidence */}
        <div>
          <h3 className="mb-1.5 font-semibold text-slate-200">Supporting Evidence</h3>
          <div className="space-y-2 rounded border border-slate-800 bg-slate-950/50 p-2.5">
            {detail.evidence.confirmed.length > 0 && (
              <div>
                <div className="text-[11px] font-semibold uppercase text-emerald-400">Confirmed</div>
                <ul className="mt-0.5 list-inside list-disc text-slate-300">
                  {detail.evidence.confirmed.map((e, i) => (
                    <li key={i}>{e}</li>
                  ))}
                </ul>
              </div>
            )}
            {detail.evidence.inferred.length > 0 && (
              <div>
                <div className="text-[11px] font-semibold uppercase text-sky-400">
                  Inferred (Geometry / Physics)
                </div>
                <ul className="mt-0.5 list-inside list-disc text-slate-300">
                  {detail.evidence.inferred.map((e, i) => (
                    <li key={i}>{e}</li>
                  ))}
                </ul>
              </div>
            )}
            {detail.evidence.context_only.length > 0 && (
              <div>
                <div className="text-[11px] font-semibold uppercase text-slate-400">
                  Context Only (Non-Triggering)
                </div>
                <ul className="mt-0.5 list-inside list-disc text-slate-400">
                  {detail.evidence.context_only.map((e, i) => (
                    <li key={i}>{e}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        </div>

        {/* Missing Information / Unknowns */}
        <div>
          <h3 className="mb-1.5 flex items-center gap-1.5 font-semibold text-amber-300">
            <HelpCircle className="h-3.5 w-3.5" />
            Missing Information / Unknowns ({detail.unknowns.length})
          </h3>
          <ul className="list-inside list-disc space-y-1 rounded border border-amber-900/50 bg-amber-950/20 p-2.5 text-amber-100/90">
            {detail.unknowns.map((u, i) => (
              <li key={i}>{u}</li>
            ))}
          </ul>
        </div>

        {/* Dataset Sources */}
        <div>
          <h3 className="mb-1.5 font-semibold text-slate-200">Dataset Sources</h3>
          <div className="flex flex-wrap gap-1.5">
            {detail.sources.map((s) => (
              <span
                key={s.id}
                className="rounded border border-slate-700 bg-slate-950 px-2 py-0.5 text-[11px] text-slate-300"
              >
                {s.name} ({s.status})
              </span>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
};
