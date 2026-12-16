import React from "react";
import {
  Sun,
  Sunrise,
  Sunset,
} from "lucide-react";
import { isNum, show } from "./fmt";

interface SolarPanelProps {
  solar: {
    sunrise: string;
    sunset: string;
    daylight_duration_hours: number | null;
    sunshine_duration_hours: number | null;
    uv_index_current: number | null;
    uv_index_max: number | null;
    direct_radiation_wm2: number | null;
    shortwave_radiation_wm2: number | null;
    diffuse_radiation_wm2: number | null;
    sun_position_percent: number | null;
    is_day?: boolean | null;
  };
}

export const SolarPanel: React.FC<SolarPanelProps> = ({ solar }) => {
  // Compute marker position on arc
  const sunPos = isNum(solar.sun_position_percent) ? solar.sun_position_percent : null;
  const markerX = 10 + ((sunPos ?? 0) * 0.8);
  // Parabola height y = 4 * h * x * (1 - x)
  const normX = Math.max(0, Math.min(1, (sunPos ?? 0) / 100));
  const markerY = 80 - Math.sin(normX * Math.PI) * 60;

  return (
    <div className="weather-card">
      <div className="weather-card-header">
        <div className="weather-card-title-group">
          <div className="weather-card-title-icon">
            <Sun size={18} />
          </div>
          <div>
            <h3 className="weather-card-title">Sun & daylight</h3>
            <span className="weather-card-subtitle">Photoperiod, irradiance and UV</span>
          </div>
        </div>

        {isNum(solar.uv_index_max) && (
          <span className={`location-chip ${solar.uv_index_max >= 8 ? "location-chip--danger" : "location-chip--warning"}`}>
            UV max {solar.uv_index_max}
          </span>
        )}
      </div>

      {/* Sun Arc Timeline */}
      <div className="sun-arc-container">
        <div className="sun-arc-path" />

        {solar.is_day && sunPos !== null && (
          <div
            className="sun-arc-marker"
            style={{
              left: `${markerX}%`,
              top: `${markerY}px`,
            }}
          />
        )}

        <div className="sun-arc-label sun-arc-label--rise">
          <Sunrise size={14} /> {show(solar.sunrise)}
        </div>

        <div className="sun-arc-label sun-arc-label--set">
          <Sunset size={14} /> {show(solar.sunset)}
        </div>
      </div>

      {/* Solar metrics */}
      <div className="weather-stat-grid">
        <div className="weather-stat-tile">
          <span className="weather-stat-label">Daylight</span>
          <span className="weather-stat-value">{show(solar.daylight_duration_hours)}h</span>
        </div>

        <div className="weather-stat-tile">
          <span className="weather-stat-label">Sunshine</span>
          <span className="weather-stat-value" style={{ color: "var(--brand)" }}>{show(solar.sunshine_duration_hours)}h</span>
        </div>

        <div className="weather-stat-tile">
          <span className="weather-stat-label">Shortwave radiation</span>
          <span className="weather-stat-value">
            {show(solar.shortwave_radiation_wm2)} <small className="weather-unit">W/m²</small>
          </span>
        </div>

        <div className="weather-stat-tile">
          <span className="weather-stat-label">Direct irradiance</span>
          <span className="weather-stat-value" style={{ color: "#b45309" }}>
            {show(solar.direct_radiation_wm2)} <small className="weather-unit">W/m²</small>
          </span>
        </div>
      </div>
    </div>
  );
};

export default SolarPanel;
