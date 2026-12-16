import React from "react";
import {
  Gauge,
  Droplets,
  Cloud,
  Eye,
  Activity,
  Thermometer,
} from "lucide-react";
import { show } from "./fmt";

interface AtmosphericPanelProps {
  atmospheric: {
    relative_humidity_percent: number | null;
    dew_point_c: number | null;
    apparent_temperature_c: number | null;
    surface_pressure_hpa: number | null;
    sea_level_pressure_hpa: number | null;
    cloud_cover_percent: number | null;
    visibility_km: number | null;
    vpd_kpa: number | null;
    vpd_status: string;
  };
}

export const AtmosphericPanel: React.FC<AtmosphericPanelProps> = ({ atmospheric }) => {
  return (
    <div className="weather-card">
      <div className="weather-card-header">
        <div className="weather-card-title-group">
          <div className="weather-card-title-icon">
            <Gauge size={18} />
          </div>
          <div>
            <h3 className="weather-card-title">Atmosphere</h3>
            <span className="weather-card-subtitle">Humidity, pressure, cloud and visibility</span>
          </div>
        </div>
      </div>

      <div className="weather-stat-grid">
        <div className="weather-stat-tile">
          <span className="weather-stat-label">
            <Droplets size={14} color="#2563eb" /> Relative humidity
          </span>
          <span className="weather-stat-value">{show(atmospheric.relative_humidity_percent)}%</span>
        </div>
        <div className="weather-stat-tile">
          <span className="weather-stat-label">
            <Thermometer size={14} color="#0891b2" /> Dew point
          </span>
          <span className="weather-stat-value">{show(atmospheric.dew_point_c)}°C</span>
        </div>
        <div className="weather-stat-tile">
          <span className="weather-stat-label">
            <Gauge size={14} color="#d97706" /> Sea-level pressure
          </span>
          <span className="weather-stat-value">{show(atmospheric.sea_level_pressure_hpa)} <small className="weather-unit">hPa</small></span>
        </div>
        <div className="weather-stat-tile">
          <span className="weather-stat-label">
            <Cloud size={14} color="#74857b" /> Cloud cover
          </span>
          <span className="weather-stat-value">{show(atmospheric.cloud_cover_percent)}%</span>
        </div>
        <div className="weather-stat-tile">
          <span className="weather-stat-label">
            <Eye size={14} color="#0d9488" /> Visibility
          </span>
          <span className="weather-stat-value">{show(atmospheric.visibility_km)} <small className="weather-unit">km</small></span>
        </div>
        <div className="weather-stat-tile">
          <span className="weather-stat-label">
            <Activity size={14} color="#7c3aed" /> Vapour pressure deficit
          </span>
          <span className="weather-stat-value">{show(atmospheric.vpd_kpa)} <small className="weather-unit">kPa</small></span>
        </div>
      </div>
    </div>
  );
};

export default AtmosphericPanel;
