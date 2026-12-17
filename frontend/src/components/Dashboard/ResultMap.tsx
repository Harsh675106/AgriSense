import React, { useEffect, useMemo, useRef } from "react";
import L from "leaflet";
import { MapContainer, Polygon, TileLayer, GeoJSON, useMap } from "react-leaflet";
import "leaflet/dist/leaflet.css";
import { fmtDate } from "../../utils/analysisMappers";
import MapAutoResize from "./MapAutoResize";
import { CANOPY_COLORS, MASKED_COLOR, MASKED_LABEL, NO_DATA_COLOR, RELATIVE_MOISTURE_COLORS, featureColor } from "../../utils/mapClasses";
import type { OverlayMode } from "../../utils/mapClasses";
import { SegmentedBar } from "../Analysis/Visuals";

/** Light classes get dark text inside the share bar. */
const DARK_INK = new Set(["Sparse canopy", "Similar to field average", "Drier than field average"]);
// Plain names for the map classes (the keys stay the class names the backend sends)
const CLASS_NAMES: Record<string, string> = { "Dense canopy": "Dense cover", "Sparse canopy": "Thin cover", "Other / unclassified": "Other" };
const className = (label: string) => CLASS_NAMES[label] || label;

const MASK_REASONS: Record<string, string> = { cloud: "cloud", cloud_shadow: "cloud shadow", no_data: "no data", snow: "snow" };

interface ResultMapProps {
  geometry: any;
  overlay: any;
  mode: OverlayMode;
}

const TITLES: Record<OverlayMode, { title: string; kicker: string }> = {
  canopy: { title: "Green cover map", kicker: "Latest clear image of your field" },
  moisture: { title: "Leaf water within the field", kicker: "Compared with the field's own average" },
};

// Re-fits only when the field itself changes. The MapContainer opens at the field's
// bounds, so there is no first-load jump (each jump downloads a new set of tiles).
const FitFieldBounds: React.FC<{ bounds: L.LatLngBounds | null }> = ({ bounds }) => {
  const map = useMap();
  const isFirstRun = useRef(true);
  useEffect(() => {
    if (isFirstRun.current) {
      isFirstRun.current = false;
      return;
    }
    if (bounds) map.fitBounds(bounds, { padding: [18, 18], maxZoom: 17, animate: false });
  }, [map, bounds]);
  return null;
};

const ResultMap: React.FC<ResultMapProps> = ({ geometry, overlay, mode }) => {
  const positions = useMemo<[number, number][]>(
    () => (geometry?.coordinates?.[0] || []).map((point: number[]) => [point[1], point[0]] as [number, number]),
    [geometry],
  );
  const bounds = useMemo(() => (positions.length > 2 ? L.latLngBounds(positions) : null), [positions]);
  const center = useMemo<[number, number]>(() => {
    if (positions.length) {
      const lat = positions.reduce((sum, point) => sum + point[0], 0) / positions.length;
      const lng = positions.reduce((sum, point) => sum + point[1], 0) / positions.length;
      return [lat, lng];
    }
    return [30.901, 75.8573];
  }, [positions]);

  const features = overlay?.features || [];
  const legend = mode === "canopy" ? CANOPY_COLORS : RELATIVE_MOISTURE_COLORS;
  // Canopy mode: shares come from the backend's one classification of every clear pixel (same image, same denominator).
  const stats = mode === "canopy" ? overlay?.stats : null;
  const counts = useMemo(() => {
    const out: Record<string, number> = {};
    if (stats?.classes) {
      Object.values(stats.classes).forEach((c: any) => {
        out[c.label] = c.pixels;
      });
      return out;
    }
    features.forEach((f: any) => {
      const key = mode === "canopy" ? f?.properties?.class : f?.properties?.relative_class;
      if (key) out[key] = (out[key] || 0) + 1;
    });
    return out;
  }, [features, mode, stats]);
  const maskedText = stats?.masked_pixels
    ? Object.entries(stats.masked_by_reason || {})
        .map(([reason]) => MASK_REASONS[reason] || reason)
        .join(", ")
    : "";
  const { title, kicker } = TITLES[mode];

  return (
    <div className="result-map-card">
      <div className="result-map-heading">
        <div>
          <span className="result-map-kicker">
            {kicker}
            {overlay?.image_date ? ` · ${fmtDate(overlay.image_date)}` : ""}
          </span>
          <h3>{title}</h3>
        </div>
        <span className="result-map-badge is-ready">
          {stats ? `${stats.field_coverage_pct ?? 0}% of field visible` : features.length ? "Map ready" : "No map"}
        </span>
      </div>
      <div className="result-map-viewport">
        <MapContainer
          // react-leaflet ignores `bounds` when center+zoom are given, so pass one or the other
          {...(bounds
            ? { bounds, boundsOptions: { padding: [18, 18] as L.PointTuple, maxZoom: 17 } }
            : { center, zoom: 15 })}
          maxZoom={20}
          scrollWheelZoom={false}
          zoomControl={false}
        >
          <MapAutoResize />
          <FitFieldBounds bounds={bounds} />
          <TileLayer
            attribution="&copy; Esri"
            url="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"
            maxNativeZoom={18}
            maxZoom={20}
            updateWhenZooming={false}
          />
          {positions.length > 2 && (
            <Polygon
              positions={positions}
              pathOptions={{ color: "#ffffff", weight: 2, fillOpacity: features.length ? 0 : 0.15, fillColor: NO_DATA_COLOR }}
            />
          )}
          {features.length > 0 && (
            <GeoJSON
              key={`${mode}-${overlay?.image_date}-${features.length}`}
              data={overlay}
              style={(feature: any) => {
                const color = featureColor(mode, feature?.properties);
                return { color, fillColor: color, fillOpacity: 0.85, weight: 0.5 };
              }}
            />
          )}
        </MapContainer>
      </div>
      <div className="result-map-legend">
        {stats && stats.status !== "ok" ? (
          <p className="result-map-note">Your field was covered by cloud on this image. The map returns with the next clear image.</p>
        ) : features.length ? (
          <SegmentedBar
            showAllShares={mode === "canopy"}
            label={mode === "canopy" ? "Share of the field by green cover" : "Share of the field by leaf water"}
            parts={Object.entries(legend).map(([label, color]) => ({
              label: className(label),
              value: counts[label] || 0,
              color,
              ink: DARK_INK.has(label) ? "#051f20" : "#ffffff",
            }))}
          />
        ) : (
          Object.entries(legend).map(([label, color]) => (
            <span key={label} className="result-map-legend-item">
              <i style={{ backgroundColor: color }} />
              {className(label)}
            </span>
          ))
        )}
      </div>
      {stats && (
        <p className="result-map-note">
          Shares are of the visible part of your field on {fmtDate(overlay?.image_date)}
          {maskedText ? ` (not visible: ${maskedText})` : ""}.
          {stats.masked_pixels > 0 && (
            <span className="result-map-legend-item" style={{ marginLeft: 8 }}>
              <i style={{ backgroundColor: MASKED_COLOR }} />
              {MASKED_LABEL}
            </span>
          )}
        </p>
      )}
      {!features.length && overlay?.message && <p className="result-map-note">The map will show with the next clear image of your field.</p>}
    </div>
  );
};

export default ResultMap;
