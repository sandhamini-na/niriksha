import React from "react";
import { AlertTriangle, Database, ShieldAlert } from "lucide-react";
import type { DataQualityIssue, DataSource } from "../types";

interface DataQualityViewProps {
  sources: DataSource[];
  issues: DataQualityIssue[];
}

export const DataQualityView: React.FC<DataQualityViewProps> = ({ sources, issues }) => {
  return (
    <div className="space-y-6">
      {/* Data Source Register */}
      <div className="rounded-lg border border-slate-800 bg-slate-900/90">
        <div className="border-b border-slate-800 px-4 py-3">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-100">
            <Database className="h-4 w-4 text-sky-400" />
            Official Data-Source Register ({sources.length} Sources)
          </h2>
          <p className="text-xs text-slate-400">
            Provenance, licence, spatial precision, and known limitations. Raw datasets are never mutated.
          </p>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-950 text-[11px] uppercase tracking-wider text-slate-400">
              <tr>
                <th className="px-3 py-2.5">Dataset</th>
                <th className="px-3 py-2.5">Status</th>
                <th className="px-3 py-2.5">Last Updated</th>
                <th className="px-3 py-2.5">Coverage & Precision</th>
                <th className="px-3 py-2.5">Known Limitations</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {sources.map((s) => (
                <tr key={s.id} className="align-top">
                  <td className="px-3 py-2.5">
                    <div className="font-semibold text-slate-200">{s.name}</div>
                    <div className="text-[11px] text-slate-400">{s.licence}</div>
                  </td>
                  <td className="px-3 py-2.5">
                    <span
                      className={`inline-block rounded border px-1.5 py-0.5 font-mono text-[10px] ${
                        s.status.includes("LIVE")
                          ? "border-emerald-700 bg-emerald-950/60 text-emerald-300"
                          : "border-amber-700 bg-amber-950/60 text-amber-300"
                      }`}
                    >
                      {s.status}
                    </span>
                  </td>
                  <td className="px-3 py-2.5 font-mono text-slate-300">
                    {s.download_date || "Not fetched"}
                  </td>
                  <td className="px-3 py-2.5 text-slate-300">
                    <div>{s.coverage}</div>
                    <div className="text-[11px] text-slate-400">{s.precision}</div>
                  </td>
                  <td className="max-w-md px-3 py-2.5 text-slate-300">{s.known_limitations}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Data Quality Checks & Quarantined Records */}
      <div className="rounded-lg border border-slate-800 bg-slate-900/90">
        <div className="border-b border-slate-800 px-4 py-3">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-100">
            <ShieldAlert className="h-4 w-4 text-amber-400" />
            Automated Data-Quality Checks & Warnings ({issues.length})
          </h2>
          <p className="text-xs text-slate-400">
            Invalid coordinates and missing geometries are quarantined; incomplete attributes are preserved as UNKNOWN.
          </p>
        </div>
        <div className="divide-y divide-slate-800/70">
          {issues.map((q) => (
            <div key={q.id} className="flex items-start justify-between gap-4 px-4 py-2.5 text-xs">
              <div className="flex items-start gap-2.5">
                <AlertTriangle
                  className={`mt-0.5 h-3.5 w-3.5 shrink-0 ${
                    q.severity === "QUARANTINED" ? "text-rose-400" : "text-amber-400"
                  }`}
                />
                <div>
                  <div className="font-semibold text-slate-200">
                    {q.category}{" "}
                    <span className="font-mono text-[11px] text-slate-400">({q.record_ref})</span>
                  </div>
                  <div className="text-slate-300">{q.detail}</div>
                </div>
              </div>
              <span
                className={`shrink-0 rounded border px-1.5 py-0.5 font-mono text-[10px] ${
                  q.severity === "QUARANTINED"
                    ? "border-rose-700 bg-rose-950/60 text-rose-300"
                    : "border-amber-700 bg-amber-950/60 text-amber-300"
                }`}
              >
                {q.severity}
              </span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
