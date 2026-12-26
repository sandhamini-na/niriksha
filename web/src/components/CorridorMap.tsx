import React, { useEffect, useRef, useState } from "react";
import maplibregl from "maplibre-gl";
import { Layers } from "lucide-react";
import type { GeoJSONFeatureCollection, SegmentSummary } from "../types";

interface CorridorMapProps {
  segments: SegmentSummary[];
  junctions: GeoJSONFeatureCollection | null;
  facilities: GeoJSONFeatureCollection | null;
  selectedSegmentId: string | null;
  onSelectSegment: (id: string) => void;
}

const ZONE_BANDS: GeoJSONFeatureCollection = {
  type: "FeatureCollection",
  features: [
    {
      type: "Feature",
      properties: { zone: "Zone 1: Towns and Junctions (Rajamahendravaram)" },
      geometry: {
        type: "Polygon",
        coordinates: [[[81.65, 16.95], [81.92, 16.95], [81.92, 17.06], [81.65, 17.06], [81.65, 16.95]]],
      },
    },
    {
      type: "Feature",
      properties: { zone: "Zone 2: Dark Rural Stretches" },
      geometry: {
        type: "Polygon",
        coordinates: [[[81.65, 17.06], [81.92, 17.06], [81.92, 17.42], [81.65, 17.42], [81.65, 17.06]]],
      },
    },
    {
      type: "Feature",
      properties: { zone: "Zone 3: Forest Ghat Sections (Rampachodavaram - Maredumilli)" },
      geometry: {
        type: "Polygon",
        coordinates: [[[81.62, 17.46], [81.92, 17.46], [81.92, 17.65], [81.62, 17.65], [81.62, 17.46]]],
      },
    },
  ],
};

export const CorridorMap: React.FC<CorridorMapProps> = ({
  segments,
  junctions,
  facilities,
  selectedSegmentId,
  onSelectSegment,
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const [mapReady, setMapReady] = useState(false);

  const [layers, setLayers] = useState({
    segments: true,
    zones: true,
    junctions: true,
    facilities: true,
    labels: true,
  });

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const map = new maplibregl.Map({
      container: containerRef.current,
      style: {
        version: 8,
        sources: {
          osm: {
            type: "raster",
            tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
            tileSize: 256,
            attribution: "© OpenStreetMap contributors",
          },
        },
        layers: [
          {
            id: "osm-basemap",
            type: "raster",
            source: "osm",
            paint: { "raster-brightness-max": 0.85, "raster-saturation": -0.35 },
          },
        ],
      },
      center: [81.79, 17.30],
      zoom: 9.5,
    });

    map.addControl(new maplibregl.NavigationControl(), "top-right");

    map.on("load", () => {
      map.addSource("zone-bands", { type: "geojson", data: ZONE_BANDS as GeoJSON.FeatureCollection });
      map.addLayer({
        id: "zone-bands-fill",
        type: "fill",
        source: "zone-bands",
        paint: {
          "fill-color": [
            "match",
            ["get", "zone"],
            "Zone 1: Towns and Junctions (Rajamahendravaram)",
            "#38bdf8",
            "Zone 2: Dark Rural Stretches",
            "#a855f7",
            "#10b981",
          ],
          "fill-opacity": 0.08,
        },
      });
      map.addLayer({
        id: "zone-bands-outline",
        type: "line",
        source: "zone-bands",
        paint: { "line-color": "#64748b", "line-width": 1, "line-dasharray": [4, 4] },
      });

      map.addSource("segments", {
        type: "geojson",
        data: { type: "FeatureCollection", features: [] },
      });
      map.addLayer({
        id: "segments-line",
        type: "line",
        source: "segments",
        layout: { "line-join": "round", "line-cap": "round" },
        paint: {
          "line-width": ["case", ["==", ["get", "selected"], true], 7, 4],
          "line-color": [
            "match",
            ["get", "status"],
            "ELEVATED RISK",
            "#f43f5e",
            "INSUFFICIENT DATA",
            "#f59e0b",
            "#10b981",
          ],
        },
      });

      map.addLayer({
        id: "segments-labels",
        type: "symbol",
        source: "segments",
        filter: ["==", ["get", "status"], "ELEVATED RISK"],
        layout: {
          "symbol-placement": "line-center",
          "text-field": ["concat", "#", ["to-string", ["get", "rank"]], " ", ["get", "id"]],
          "text-size": 10,
          "text-allow-overlap": false,
        },
        paint: {
          "text-color": "#fef2f2",
          "text-halo-color": "#0f172a",
          "text-halo-width": 1.5,
        },
      });

      map.addSource("junctions", {
        type: "geojson",
        data: { type: "FeatureCollection", features: [] },
      });
      map.addLayer({
        id: "junctions-circle",
        type: "circle",
        source: "junctions",
        paint: {
          "circle-radius": 5,
          "circle-color": "#fbbf24",
          "circle-stroke-width": 1.5,
          "circle-stroke-color": "#0f172a",
        },
      });

      map.addSource("facilities", {
        type: "geojson",
        data: { type: "FeatureCollection", features: [] },
      });
      map.addLayer({
        id: "facilities-circle",
        type: "circle",
        source: "facilities",
        paint: {
          "circle-radius": 4,
          "circle-color": [
            "match",
            ["get", "feature_type"],
            "school",
            "#38bdf8",
            "bus_stop",
            "#c084fc",
            "#94a3b8",
          ],
          "circle-stroke-width": 1,
          "circle-stroke-color": "#0f172a",
        },
      });

      map.on("click", "segments-line", (e) => {
        const feat = e.features?.[0];
        if (feat?.properties?.id) {
          onSelectSegment(String(feat.properties.id));
        }
      });

      map.on("mouseenter", "segments-line", () => {
        map.getCanvas().style.cursor = "pointer";
      });
      map.on("mouseleave", "segments-line", () => {
        map.getCanvas().style.cursor = "";
      });

      setMapReady(true);
    });

    mapRef.current = map;
    return () => {
      map.remove();
      mapRef.current = null;
    };
  }, []);

  // Update segment GeoJSON when segments or selection changes
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;
    const src = map.getSource("segments") as maplibregl.GeoJSONSource | undefined;
    if (!src) return;

    const fc: GeoJSON.FeatureCollection = {
      type: "FeatureCollection",
      features: segments.map((s) => ({
        type: "Feature",
        geometry: s.geometry,
        properties: {
          id: s.id,
          status: s.status,
          rank: s.rank,
          zone: s.zone,
          road_section: s.road_section,
          selected: s.id === selectedSegmentId,
        },
      })),
    };
    src.setData(fc);

    if (selectedSegmentId) {
      const sel = segments.find((s) => s.id === selectedSegmentId);
      if (sel) {
        map.flyTo({
          center: [(sel.start_lon + sel.end_lon) / 2, (sel.start_lat + sel.end_lat) / 2],
          zoom: Math.max(map.getZoom(), 12.5),
          duration: 600,
        });
      }
    }
  }, [segments, selectedSegmentId, mapReady]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;
    if (junctions) {
      (map.getSource("junctions") as maplibregl.GeoJSONSource | undefined)?.setData(
        junctions as GeoJSON.FeatureCollection
      );
    }
    if (facilities) {
      (map.getSource("facilities") as maplibregl.GeoJSONSource | undefined)?.setData(
        facilities as GeoJSON.FeatureCollection
      );
    }
  }, [junctions, facilities, mapReady]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;
    map.setLayoutProperty("segments-line", "visibility", layers.segments ? "visible" : "none");
    map.setLayoutProperty("segments-labels", "visibility", layers.segments && layers.labels ? "visible" : "none");
    map.setLayoutProperty("zone-bands-fill", "visibility", layers.zones ? "visible" : "none");
    map.setLayoutProperty("zone-bands-outline", "visibility", layers.zones ? "visible" : "none");
    map.setLayoutProperty("junctions-circle", "visibility", layers.junctions ? "visible" : "none");
    map.setLayoutProperty("facilities-circle", "visibility", layers.facilities ? "visible" : "none");
  }, [layers, mapReady]);

  return (
    <div className="relative h-[520px] w-full overflow-hidden rounded-lg border border-slate-800 bg-slate-900">
      <div ref={containerRef} className="h-full w-full" />

      {/* Layer Controls */}
      <div className="absolute left-3 top-3 rounded-md border border-slate-700/80 bg-slate-950/90 p-2.5 text-xs shadow-lg backdrop-blur">
        <div className="mb-1.5 flex items-center gap-1.5 font-semibold text-slate-200">
          <Layers className="h-3.5 w-3.5 text-sky-400" />
          Map Layers
        </div>
        <div className="space-y-1 text-slate-300">
          {[
            { key: "segments", label: "500m Highway Segments" },
            { key: "labels", label: "Priority Text Labels" },
            { key: "zones", label: "3 Pilot Comparison Zones" },
            { key: "junctions", label: "Junctions" },
            { key: "facilities", label: "Schools, Bus Stops & Settlements" },
          ].map((item) => (
            <label key={item.key} className="flex cursor-pointer items-center gap-2">
              <input
                type="checkbox"
                checked={layers[item.key as keyof typeof layers]}
                onChange={(e) =>
                  setLayers((prev) => ({ ...prev, [item.key]: e.target.checked }))
                }
                className="accent-sky-500"
              />
              <span>{item.label}</span>
            </label>
          ))}
        </div>
      </div>

      {/* Legend (Text + Colour) */}
      <div className="absolute bottom-3 left-3 rounded-md border border-slate-700/80 bg-slate-950/90 p-2.5 text-[11px] shadow-lg backdrop-blur">
        <div className="mb-1 font-semibold text-slate-200">Risk & Feature Legend</div>
        <div className="grid grid-cols-2 gap-x-4 gap-y-1 text-slate-300">
          <div className="flex items-center gap-1.5">
            <span className="inline-block h-1.5 w-4 rounded bg-rose-500" />
            <span>ELEVATED RISK</span>
          </div>
          <div className="flex items-center gap-1.5">
            <span className="inline-block h-2.5 w-2.5 rounded-full bg-amber-400" />
            <span>Junction</span>
          </div>
          <div className="flex items-center gap-1.5">
            <span className="inline-block h-1.5 w-4 rounded bg-emerald-500" />
            <span>NO ELEVATED RISK IDENTIFIED</span>
          </div>
          <div className="flex items-center gap-1.5">
            <span className="inline-block h-2.5 w-2.5 rounded-full bg-sky-400" />
            <span>School / College</span>
          </div>
          <div className="flex items-center gap-1.5">
            <span className="inline-block h-1.5 w-4 rounded bg-amber-500" />
            <span>INSUFFICIENT DATA</span>
          </div>
          <div className="flex items-center gap-1.5">
            <span className="inline-block h-2.5 w-2.5 rounded-full bg-purple-400" />
            <span>Bus Stop / Settlement</span>
          </div>
        </div>
      </div>
    </div>
  );
};
