import React, { useMemo, useState } from "react";
import { ArrowUpDown } from "lucide-react";
import type { SegmentSummary } from "../types";

interface RankedSegmentListProps {
  segments: SegmentSummary[];
  selectedSegmentId: string | null;
  onSelectSegment: (id: string) => void;
}

const STATUS_BADGE: Record<string, string> = {
  "ELEVATED RISK": "border-rose-700/70 bg-rose-950/60 text-rose-300",
  "NO ELEVATED RISK IDENTIFIED": "border-emerald-700/70 bg-emerald-950/60 text-emerald-300",
  "INSUFFICIENT DATA": "border-amber-700/70 bg-amber-950/60 text-amber-300",
};

export const RankedSegmentList: React.FC<RankedSegmentListProps> = ({
  segments,
  selectedSegmentId,
  onSelectSegment,
}) => {
  const [sortBy, setSortBy] = useState<"rank" | "triggered_count" | "zone">("rank");
  const [sortAsc, setSortAsc] = useState(true);
  const [search, setSearch] = useState("");

  const sorted = useMemo(() => {
    const q = search.trim().toLowerCase();
    const filtered = q
      ? segments.filter(
          (s) =>
            s.id.toLowerCase().includes(q) ||
            s.road.toLowerCase().includes(q) ||
            s.zone.toLowerCase().includes(q)
        )
      : segments;

    return [...filtered].sort((a, b) => {
      let cmp = 0;
      if (sortBy === "rank") cmp = a.rank - b.rank;
      else if (sortBy === "triggered_count") cmp = a.triggered_count - b.triggered_count;
      else cmp = a.zone.localeCompare(b.zone);
      return sortAsc ? cmp : -cmp;
    });
  }, [segments, sortBy, sortAsc, search]);

  const toggleSort = (col: "rank" | "triggered_count" | "zone") => {
    if (sortBy === col) setSortAsc(!sortAsc);
    else {
      setSortBy(col);
      setSortAsc(col === "rank");
    }
  };

  return (
    <div className="rounded-lg border border-slate-800 bg-slate-900/90">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 px-4 py-3">
        <div>
          <h2 className="text-sm font-semibold text-slate-100">
            Ranked Highway Segments ({sorted.length})
          </h2>
          <p className="text-xs text-slate-400">
            Ordered by inspection priority (triggered indicators, human exposure, confidence) — NOT accident probability.
          </p>
        </div>
        <input
          type="text"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search segment ID, road, or zone..."
          className="w-64 rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-200 placeholder-slate-500 focus:border-sky-500 focus:outline-none"
        />
      </div>

      <div className="max-h-[420px] overflow-auto">
        <table className="w-full text-left text-xs">
          <thead className="sticky top-0 bg-slate-950 text-[11px] uppercase tracking-wider text-slate-400">
            <tr>
              <th className="cursor-pointer px-3 py-2.5" onClick={() => toggleSort("rank")}>
                <span className="inline-flex items-center gap-1">
                  Priority <ArrowUpDown className="h-3 w-3" />
                </span>
              </th>
              <th className="px-3 py-2.5">Segment ID</th>
              <th className="px-3 py-2.5">Road / Section</th>
              <th className="cursor-pointer px-3 py-2.5" onClick={() => toggleSort("zone")}>
                <span className="inline-flex items-center gap-1">
                  Zone <ArrowUpDown className="h-3 w-3" />
                </span>
              </th>
              <th className="px-3 py-2.5">Risk Status</th>
              <th className="px-3 py-2.5">Confidence</th>
              <th
                className="cursor-pointer px-3 py-2.5 text-right"
                onClick={() => toggleSort("triggered_count")}
              >
                <span className="inline-flex items-center gap-1">
                  Triggers <ArrowUpDown className="h-3 w-3" />
                </span>
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/70">
            {sorted.map((seg) => {
              const isSelected = seg.id === selectedSegmentId;
              return (
                <tr
                  key={seg.id}
                  onClick={() => onSelectSegment(seg.id)}
                  className={`cursor-pointer transition ${
                    isSelected ? "bg-sky-950/50" : "hover:bg-slate-800/50"
                  }`}
                >
                  <td className="px-3 py-2 font-mono font-semibold text-slate-200">
                    #{seg.rank}
                  </td>
                  <td className="px-3 py-2 font-mono text-sky-300">{seg.id}</td>
                  <td className="px-3 py-2 text-slate-200">
                    <div>{seg.road}</div>
                    <div className="text-[11px] text-slate-400">
                      {seg.road_section} • {seg.length_m} m
                      {seg.is_divided_carriageway ? " • Divided" : ""}
                    </div>
                  </td>
                  <td className="px-3 py-2 text-slate-300">{seg.zone}</td>
                  <td className="px-3 py-2">
                    <span
                      className={`inline-block rounded border px-1.5 py-0.5 text-[10px] font-semibold ${
                        STATUS_BADGE[seg.status] || "border-slate-700 text-slate-300"
                      }`}
                    >
                      {seg.status}
                    </span>
                  </td>
                  <td className="px-3 py-2 text-slate-300">{seg.confidence}</td>
                  <td className="px-3 py-2 text-right font-mono font-semibold text-slate-100">
                    {seg.triggered_count}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
};
