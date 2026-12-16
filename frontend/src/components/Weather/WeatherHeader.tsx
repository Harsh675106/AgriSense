import React from "react";
import {
  CloudSun,
  MapPin,
  RefreshCw,
  Cpu,
  Layers,
} from "lucide-react";

interface WeatherHeaderProps {
  location: {
    field_id?: string | null;
    field_name?: string | null;
    village?: string | null;
    tehsil?: string | null;
    district?: string | null;
    state?: string | null;
    country?: string | null;
    area_hectares?: number | null;
    area_acres?: number | null;
    latitude: number;
    longitude: number;
  };
  metadata: {
    primary_model: string;
    grid_resolution: string;
    model_note?: string | null;
    fetched_at_ist: string;
  };
  isDefaultLocation?: boolean;
  availableFields: any[];
  onSelectField: (fieldId: string) => void;
  onRefresh: () => void;
  isRefreshing: boolean;
}

export const WeatherHeader: React.FC<WeatherHeaderProps> = ({
  location,
  metadata,
  availableFields,
  onSelectField,
  onRefresh,
  isRefreshing,
  isDefaultLocation,
}) => {
  const locationParts = [
    location.village,
    location.tehsil,
    location.district,
    location.state,
  ].filter(Boolean);

  const locationTitle = isDefaultLocation
    ? "Ludhiana (no field selected): select a field for its own forecast"
    : locationParts.length > 0
      ? locationParts.join(" · ")
      : "Field coordinates";

  return (
    <header className="weather-top-bar">
      {/* Title & location */}
      <div className="weather-title-area dashboard-section-header">
        <h1 className="dashboard-section-title">
          <CloudSun />
          <span>Weather</span>
        </h1>
        <p className="dashboard-section-subtitle">
          {location.field_name ? `${location.field_name} — ` : ""}
          {locationTitle}
        </p>

        <div className="weather-location-chips">
          <span className="coord-chip">
            <MapPin size={12} />
            {location.latitude.toFixed(5)}° N, {location.longitude.toFixed(5)}° E
          </span>

          {location.area_hectares != null && (
            <span className="location-chip location-chip--green">
              <Layers size={12} />
              {location.area_hectares} ha ({location.area_acres || (location.area_hectares * 2.471).toFixed(1)} ac)
            </span>
          )}
        </div>
      </div>

      {/* Field switcher, model info, refresh */}
      <div className="weather-actions-group">
        {availableFields.length > 0 && (
          <select
            className="field-select-dropdown"
            value={location.field_id || ""}
            onChange={(e) => onSelectField(e.target.value)}
            aria-label="Switch active field"
          >
            <option value="" disabled>Switch field…</option>
            {availableFields.map((f) => (
              <option key={f.field_id} value={f.field_id}>
                {f.field_name || `Field ${f.field_id}`} ({f.village || f.district || "Custom"})
              </option>
            ))}
          </select>
        )}

        <div className="weather-model-badge">
          <div className="model-badge-name">
            <span className="model-dot" />
            <Cpu size={13} />
            {metadata.primary_model}
          </div>
          <span>Updated {metadata.fetched_at_ist.split(" ")[1]} IST · grid {metadata.grid_resolution}</span>
          {metadata.model_note && <span>{metadata.model_note}</span>}
        </div>

        <button
          onClick={onRefresh}
          disabled={isRefreshing}
          className={`btn btn-secondary btn-sm weather-refresh-btn ${isRefreshing ? "is-spinning" : ""}`}
          title="Fetch the latest forecast"
        >
          <RefreshCw size={14} />
          <span>{isRefreshing ? "Refreshing…" : "Refresh"}</span>
        </button>
      </div>
    </header>
  );
};

export default WeatherHeader;
