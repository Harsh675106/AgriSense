import React from "react";
import {
  Droplets,
  Wind,
  CloudRain,
  Gauge,
  Thermometer,
  Cloud,
} from "lucide-react";
import WeatherIcon from "./WeatherIcon";
import { isNum, show } from "./fmt";

interface CurrentWeatherHeroProps {
  current: {
    temperature: number | null;
    apparent_temperature: number | null;
    is_day?: boolean | null;
    relative_humidity: number | null;
    dew_point?: number | null;
    precipitation: number | null;
    rain: number | null;
    showers: number | null;
    cloud_cover: number | null;
    pressure_msl: number | null;
    surface_pressure: number | null;
    wind_speed: number | null;
    wind_direction_cardinal: string;
    wind_gusts: number | null;
    condition?: {
      label: string;
      description: string;
      icon_type: string;
    };
    temp_max_today?: number | null;
    temp_min_today?: number | null;
    precipitation_probability?: number | null;
  };
}

export const CurrentWeatherHero: React.FC<CurrentWeatherHeroProps> = ({ current }) => {
  return (
    <div className="weather-card hero-weather-card">
      <div>
        <div className="weather-card-header">
          <div className="weather-card-title-group">
            <div className="weather-card-title-icon">
              <Thermometer size={18} />
            </div>
            <div>
              <h3 className="weather-card-title">Current conditions</h3>
              <span className="weather-card-subtitle">{current.condition?.description ?? "Condition not available"}</span>
            </div>
          </div>
          <span className="location-chip">
            H {show(current.temp_max_today)}° · L {show(current.temp_min_today)}°
          </span>
        </div>

        {/* Hero Main Temperature & Condition Row */}
        <div className="hero-main-row">
          <div>
            <div className="hero-temp-group">
              <span className="hero-temp-large">{show(current.temperature)}</span>
              <span className="hero-temp-unit">°C</span>
            </div>
            <div className="hero-feels-like">
              Feels like <strong>{show(current.apparent_temperature)}°C</strong>
            </div>
            <div className="hero-condition-badge">
              {current.condition?.label ?? "—"}
            </div>
          </div>

          <div className="hero-icon-container">
            <WeatherIcon
              iconType={current.condition?.icon_type ?? "cloudy"}
              isDay={current.is_day ?? true}
              size={64}
            />
          </div>
        </div>
      </div>

      {/* Metrics Strip */}
      <div className="hero-metrics-strip">
        <div className="metric-strip-item">
          <span className="metric-strip-label">
            <Droplets size={13} color="#2563eb" /> Humidity
          </span>
          <span className="metric-strip-value">{show(current.relative_humidity)}%</span>
        </div>

        <div className="metric-strip-item">
          <span className="metric-strip-label">
            <Wind size={13} color="#0d9488" /> Wind
          </span>
          <span className="metric-strip-value">
            {show(current.wind_speed)} <small className="weather-unit">km/h {show(current.wind_direction_cardinal)}</small>
          </span>
        </div>

        <div className="metric-strip-item">
          <span className="metric-strip-label">
            <CloudRain size={13} color="#2563eb" /> Rain chance
          </span>
          <span className="metric-strip-value">{show(current.precipitation_probability)}{isNum(current.precipitation_probability) ? "%" : ""}</span>
        </div>

        <div className="metric-strip-item">
          <span className="metric-strip-label">
            <Gauge size={13} color="#d97706" /> Pressure
          </span>
          <span className="metric-strip-value">{show(current.pressure_msl)} <small className="weather-unit">hPa</small></span>
        </div>

        <div className="metric-strip-item">
          <span className="metric-strip-label">
            <Cloud size={13} color="#74857b" /> Cloud cover
          </span>
          <span className="metric-strip-value">{show(current.cloud_cover)}%</span>
        </div>
      </div>
    </div>
  );
};

export default CurrentWeatherHero;
