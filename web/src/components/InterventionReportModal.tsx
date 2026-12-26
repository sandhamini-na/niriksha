import React from "react";
import { Printer, X } from "lucide-react";
import type { SegmentDetail } from "../types";

interface InterventionReportModalProps {
  detail: SegmentDetail | null;
  onClose: () => void;
}

export const InterventionReportModal: React.FC<InterventionReportModalProps> = ({
  detail,
  onClose,
}) => {
  if (!detail) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4">
      <div className="print-only max-h-[92vh] w-full max-w-3xl overflow-y-auto rounded-lg border border-slate-700 bg-white p-6 text-slate-900 shadow-2xl">
        <div className="no-print mb-4 flex items-center justify-between border-b border-slate-200 pb-3">
          <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">
            One-Page Engineering Inspection Sheet
          </span>
          <div className="flex items-center gap-2">
            <button
              onClick={() => window.print()}
              className="inline-flex items-center gap-1.5 rounded bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800"
            >
              <Printer className="h-3.5 w-3.5" />
              Print / Save PDF
            </button>
            <button
              onClick={onClose}
              className="rounded border border-slate-300 p-1.5 text-slate-600 hover:bg-slate-100"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        {/* Printable Sheet Content */}
        <div className="space-y-4 text-xs">
          <div className="flex items-start justify-between border-b-2 border-slate-900 pb-3">
            <div>
              <h1 className="text-lg font-bold tracking-tight text-slate-950">
                NIRIKSHA — HIGHWAY SAFETY INSPECTION SHEET
              </h1>
              <p className="text-slate-600">
                Corridor: Rajamahendravaram → Rampachodavaram → Maredumilli (Andhra Pradesh)
              </p>
            </div>
            <div className="text-right font-mono">
              <div className="font-bold text-slate-900">{detail.id}</div>
              <div className="text-slate-600">Priority Rank: #{detail.rank}</div>
              <div className="text-slate-600">Date: {detail.assessment_date}</div>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3 rounded border border-slate-300 bg-slate-50 p-3">
            <div>
              <span className="font-semibold">Road & Section:</span> {detail.road} (
              {detail.road_section})
            </div>
            <div>
              <span className="font-semibold">Pilot Zone:</span> {detail.zone}
            </div>
            <div>
              <span className="font-semibold">Risk Classification:</span>{" "}
              <span className="font-bold">{detail.status}</span>
            </div>
            <div>
              <span className="font-semibold">Confidence / Rules:</span> {detail.confidence} (v
              {detail.rules_version})
            </div>
            <div className="col-span-2 font-mono text-[11px]">
              <span className="font-sans font-semibold">Map Location (EPSG:4326):</span>{" "}
              {detail.start_lat}, {detail.start_lon} → {detail.end_lat}, {detail.end_lon} (
              {detail.length_m} m)
            </div>
          </div>

          <div>
            <h2 className="mb-1 font-bold uppercase tracking-wide text-slate-800">
              1. Triggered Hazards ({detail.reasons.length})
            </h2>
            {detail.reasons.length === 0 ? (
              <p className="text-slate-600">No screening triggers fired.</p>
            ) : (
              <ul className="list-inside list-disc space-y-1">
                {detail.reasons.map((r, i) => (
                  <li key={i}>
                    <span className="font-semibold">[{r.rule}]</span> {r.title} — {r.detail}
                  </li>
                ))}
              </ul>
            )}
          </div>

          <div>
            <h2 className="mb-1 font-bold uppercase tracking-wide text-slate-800">
              2. Supporting Evidence
            </h2>
            <ul className="list-inside list-disc space-y-0.5 text-slate-700">
              {detail.evidence.confirmed.map((e, i) => (
                <li key={`c-${i}`}>[Confirmed] {e}</li>
              ))}
              {detail.evidence.inferred.map((e, i) => (
                <li key={`i-${i}`}>[Inferred] {e}</li>
              ))}
              {detail.evidence.context_only.map((e, i) => (
                <li key={`x-${i}`}>[Context Only] {e}</li>
              ))}
            </ul>
          </div>

          <div>
            <h2 className="mb-1 font-bold uppercase tracking-wide text-slate-800">
              3. Unknown / Missing Information
            </h2>
            <ul className="list-inside list-disc space-y-0.5 text-slate-700">
              {detail.unknowns.map((u, i) => (
                <li key={i}>{u}</li>
              ))}
            </ul>
          </div>

          <div>
            <h2 className="mb-1 font-bold uppercase tracking-wide text-slate-800">
              4. Suggested Engineering Inspection Actions
            </h2>
            <ul className="list-inside list-disc space-y-0.5 text-slate-800">
              {detail.recommended_inspections.length > 0 ? (
                detail.recommended_inspections.map((act, i) => <li key={i}>{act}</li>)
              ) : (
                <li>Routine corridor verification during scheduled highway patrol.</li>
              )}
            </ul>
          </div>

          <div>
            <h2 className="mb-1 font-bold uppercase tracking-wide text-slate-800">
              5. Data Sources
            </h2>
            <p className="text-slate-700">
              {detail.sources.map((s) => `${s.name} (${s.status})`).join(" • ")}
            </p>
          </div>

          <div className="border-t border-slate-300 pt-2 text-[11px] italic text-slate-600">
            {detail.disclaimer}
          </div>
        </div>
      </div>
    </div>
  );
};
