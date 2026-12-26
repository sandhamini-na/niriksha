import React from "react";
import { AlertTriangle, CheckCircle2, HelpCircle, MapPin, Route, ShieldAlert } from "lucide-react";
import type { HealthSummary, SegmentSummary } from "../types";

interface OverviewCardsProps {
  health: HealthSummary | null;
  topPriority: SegmentSummary[];
  onSelectSegment: (id: string) => void;
}

export const OverviewCards: React.FC<OverviewCardsProps> = ({
  health,
  topPriority,
  onSelectSegment,
}) => {
  if (!health) return null;

  const cards = [
    {
      label: "Total Road Length Assessed",
      value: `${health.total_length_km} km`,
      sub: `${health.total_segments} segments (500 m nominal)`,
      icon: Route,
      accent: "text-sky-400",
    },
    {
      label: "Elevated-Risk Segments",
      value: String(health.elevated_risk_segments),
      sub: "Flagged for engineering inspection",
      icon: ShieldAlert,
      accent: "text-rose-400",
    },
    {
      label: "No Elevated Risk Identified",
      value: String(health.no_elevated_risk_segments),
      sub: "Never labelled 'completely safe'",
      icon: CheckCircle2,
      accent: "text-emerald-400",
    },
    {
      label: "Insufficient-Data Segments",
      value: String(health.insufficient_data_segments),
      sub: `${health.assessment_coverage_pct}% geometry & coverage verified`,
      icon: HelpCircle,
      accent: "text-amber-400",
    },
  ];

  return (
    <div className="space-y-3">
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {cards.map((c) => {
          const Icon = c.icon;
          return (
            <div
              key={c.label}
              className="rounded-lg border border-slate-800 bg-slate-900/90 p-3.5 shadow-sm"
            >
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium uppercase tracking-wider text-slate-400">
                  {c.label}
                </span>
                <Icon className={`h-4 w-4 ${c.accent}`} />
              </div>
              <div className="mt-1.5 text-2xl font-semibold text-slate-100">{c.value}</div>
              <div className="mt-0.5 text-xs text-slate-400">{c.sub}</div>
            </div>
          );
        })}
      </div>

      {topPriority.length > 0 && (
        <div className="rounded-lg border border-rose-900/60 bg-rose-950/20 px-4 py-2.5">
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span className="inline-flex items-center gap-1.5 font-semibold uppercase tracking-wide text-rose-300">
              <AlertTriangle className="h-3.5 w-3.5" />
              Highest-Priority Inspection Locations:
            </span>
            {topPriority.slice(0, 5).map((seg) => (
              <button
                key={seg.id}
                onClick={() => onSelectSegment(seg.id)}
                className="inline-flex items-center gap-1 rounded border border-rose-800/70 bg-slate-900 px-2 py-1 font-mono text-xs text-slate-200 transition hover:border-rose-500 hover:bg-slate-800"
              >
                <MapPin className="h-3 w-3 text-rose-400" />
                <span>#{seg.rank}</span>
                <span className="font-semibold">{seg.id}</span>
                <span className="text-slate-400">({seg.triggered_count} triggers)</span>
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
