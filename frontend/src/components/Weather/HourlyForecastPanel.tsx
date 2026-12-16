import React, { useState } from "react";
import {
  Clock,
  Thermometer,
  CloudRain,
  Droplets,
  Wind,
} from "lucide-react";
import {
  AreaChart,
  Area,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
} from "recharts";
import WeatherIcon from "./WeatherIcon";
import { AXIS_LINE, AXIS_TICK, BAR_CURSOR, GRID, LINE_CURSOR } from "./chartTheme";
import { show } from "./fmt";

interface HourlyItem {
  time: string;
  hour_label: string;
  is_day?: boolean | null;
  temperature: number | null;
  apparent_temperature: number | null;
  relative_humidity: number | null;
  precipitation_probability: number | null;
  precipitation: number | null;
  rain: number | null;
  showers: number | null;
  wind_speed: number | null;
  wind_direction_cardinal: string;
  cloud_cover: number | null;
  condition?: {
    label: string;
    description: string;
    icon_type: string;
    is_day?: boolean | null;
  };
}

interface HourlyForecastPanelProps {
  hourly: HourlyItem[];
}

export const HourlyForecastPanel: React.FC<HourlyForecastPanelProps> = ({ hourly }) => {
  const [activeTab, setActiveTab] = useState<"temp" | "rain" | "humidity" | "wind">("temp");

  // Format data for recharts (first 24 hours)
  const chartData = hourly.slice(0, 24).map((h) => ({
    time: h.hour_label,
    temp: h.temperature,
    feelsLike: h.apparent_temperature,
    rainProb: h.precipitation_probability,
    rainMm: h.precipitation,
    humidity: h.relative_humidity,
    wind: h.wind_speed,
    condition: h.condition?.label ?? "—",
  }));

  const CustomTooltip = ({ active, payload, label }: any) => {
    if (active && payload && payload.length) {
      const data = payload[0].payload;
      return (
        <div className="weather-chart-tooltip">
          <div className="weather-chart-tooltip-title">
            {label} · {data.condition}
          </div>
          {activeTab === "temp" && (
            <>
              <div>Temperature: <strong>{data.temp}°C</strong></div>
              <div>Feels Like: <strong>{data.feelsLike}°C</strong></div>
            </>
          )}
          {activeTab === "rain" && (
            <>
              <div>Rain Probability: <strong>{data.rainProb}%</strong></div>
              <div>Precipitation: <strong>{data.rainMm} mm</strong></div>
            </>
          )}
          {activeTab === "humidity" && (
            <div>Relative Humidity: <strong>{data.humidity}%</strong></div>
          )}
          {activeTab === "wind" && (
            <div>Wind Speed: <strong>{data.wind} km/h</strong></div>
          )}
        </div>
      );
    }
    return null;
  };

  return (
    <div className="weather-card">
      <div className="hourly-controls-bar">
        <div className="weather-card-title-group">
          <div className="weather-card-title-icon">
            <Clock size={18} />
          </div>
          <div>
            <h3 className="weather-card-title">Next 24 hours</h3>
            <span className="weather-card-subtitle">Hourly forecast and trend</span>
          </div>
        </div>

        {/* Metric Selector Tabs */}
        <div className="hourly-tab-switcher">
          <button
            className={`hourly-tab-btn ${activeTab === "temp" ? "active" : ""}`}
            onClick={() => setActiveTab("temp")}
          >
            <Thermometer size={14} /> Temp
          </button>
          <button
            className={`hourly-tab-btn ${activeTab === "rain" ? "active" : ""}`}
            onClick={() => setActiveTab("rain")}
          >
            <CloudRain size={14} /> Rain
          </button>
          <button
            className={`hourly-tab-btn ${activeTab === "humidity" ? "active" : ""}`}
            onClick={() => setActiveTab("humidity")}
          >
            <Droplets size={14} /> Humidity
          </button>
          <button
            className={`hourly-tab-btn ${activeTab === "wind" ? "active" : ""}`}
            onClick={() => setActiveTab("wind")}
          >
            <Wind size={14} /> Wind
          </button>
        </div>
      </div>

      {/* Horizontal Scrollable Hourly Cards */}
      <div className="hourly-cards-scroll-container">
        {hourly.slice(0, 24).map((h) => (
          <div key={h.time} className="hourly-card-item">
            <span className="hourly-time">{show(h.hour_label)}</span>
            <WeatherIcon
              iconType={h.condition?.icon_type ?? "cloudy"}
              isDay={h.is_day ?? h.condition?.is_day ?? true}
              size={24}
            />
            <span className="hourly-temp">{show(h.temperature)}°C</span>
            <span className="hourly-rain-badge">
              <CloudRain size={11} />
              {show(h.precipitation_probability)}%
            </span>
          </div>
        ))}
      </div>

      {/* Dynamic Metric Trend Chart */}
      <div className="weather-chart" style={{ height: 170 }}>
        <ResponsiveContainer width="100%" height="100%">
          {activeTab === "rain" ? (
            <BarChart data={chartData} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
              <CartesianGrid stroke={GRID} vertical={false} />
              <XAxis dataKey="time" tick={AXIS_TICK} axisLine={AXIS_LINE} tickLine={false} interval={2} />
              <YAxis tick={AXIS_TICK} axisLine={false} tickLine={false} unit="%" />
              <Tooltip content={<CustomTooltip />} cursor={BAR_CURSOR} />
              <Bar dataKey="rainProb" fill="#3b82f6" radius={[3, 3, 0, 0]} maxBarSize={18} name="Rain Probability" />
            </BarChart>
          ) : (
            <AreaChart data={chartData} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
              <defs>
                <linearGradient id="tempGradient" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#8eb69b" stopOpacity={0.2} />
                  <stop offset="95%" stopColor="#8eb69b" stopOpacity={0.0} />
                </linearGradient>
                <linearGradient id="humidityGradient" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#2563eb" stopOpacity={0.16} />
                  <stop offset="95%" stopColor="#2563eb" stopOpacity={0.0} />
                </linearGradient>
                <linearGradient id="windGradient" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#0d9488" stopOpacity={0.18} />
                  <stop offset="95%" stopColor="#0d9488" stopOpacity={0.0} />
                </linearGradient>
              </defs>
              <CartesianGrid stroke={GRID} vertical={false} />
              <XAxis dataKey="time" tick={AXIS_TICK} axisLine={AXIS_LINE} tickLine={false} interval={2} />
              <YAxis
                tick={AXIS_TICK}
                axisLine={false}
                tickLine={false}
                unit={activeTab === "temp" ? "°C" : activeTab === "humidity" ? "%" : " km/h"}
              />
              <Tooltip content={<CustomTooltip />} cursor={LINE_CURSOR} />
              {activeTab === "temp" && (
                <>
                  <Area
                    type="monotone"
                    dataKey="temp"
                    stroke="#235347"
                    strokeWidth={2}
                    fillOpacity={1}
                    fill="url(#tempGradient)"
                    name="Temperature"
                  />
                  <Area
                    type="monotone"
                    dataKey="feelsLike"
                    stroke="#9aa79f"
                    strokeWidth={1.5}
                    strokeDasharray="4 4"
                    fill="none"
                    name="Feels Like"
                  />
                </>
              )}
              {activeTab === "humidity" && (
                <Area
                  type="monotone"
                  dataKey="humidity"
                  stroke="#2563eb"
                  strokeWidth={2}
                  fillOpacity={1}
                  fill="url(#humidityGradient)"
                  name="Humidity"
                />
              )}
              {activeTab === "wind" && (
                <Area
                  type="monotone"
                  dataKey="wind"
                  stroke="#0d9488"
                  strokeWidth={2}
                  fillOpacity={1}
                  fill="url(#windGradient)"
                  name="Wind Speed"
                />
              )}
            </AreaChart>
          )}
        </ResponsiveContainer>
      </div>
    </div>
  );
};

export default HourlyForecastPanel;
