import React from "react";
import { Wind, Compass } from "lucide-react";
import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
} from "recharts";
import { AXIS_LINE, AXIS_TICK, GRID, LINE_CURSOR, TOOLTIP_LABEL_STYLE, TOOLTIP_STYLE } from "./chartTheme";
import { isNum, show } from "./fmt";

interface WindPanelProps {
  wind: {
    speed_kmh: number | null;
    direction_degrees: number | null;
    cardinal_direction: string;
    gusts_kmh: number | null;
    wind_scale_description: string;
    hourly_trend: Array<{
      time: string;
      speed: number | null;
      gusts: number | null;
      direction: number | null;
    }>;
  };
}

export const WindPanel: React.FC<WindPanelProps> = ({ wind }) => {
  return (
    <div className="weather-card">
      <div className="weather-card-header">
        <div className="weather-card-title-group">
          <div className="weather-card-title-icon">
            <Wind size={18} />
          </div>
          <div>
            <h3 className="weather-card-title">Wind</h3>
            <span className="weather-card-subtitle">Speed, direction and spray drift risk</span>
          </div>
        </div>
      </div>

      <div className="wind-summary">
        {/* Compass rose */}
        <div className="compass-wrapper">
          <span className="compass-cardinal compass-n">N</span>
          <span className="compass-cardinal compass-s">S</span>
          <span className="compass-cardinal compass-e">E</span>
          <span className="compass-cardinal compass-w">W</span>

          {isNum(wind.direction_degrees) && (
            <div
              className="compass-arrow-needle"
              style={{ transform: `rotate(${wind.direction_degrees}deg)` }}
            >
              <div className="needle-north" />
              <div className="needle-south" />
              <div className="needle-center-dot" />
            </div>
          )}
        </div>

        {/* Wind statistics */}
        <div>
          <div className="weather-big-value">
            {show(wind.speed_kmh)} <small className="weather-unit">km/h</small>
          </div>

          <div className="wind-summary-meta">
            <span className="location-chip">
              <Compass size={12} />
              {show(wind.cardinal_direction)} ({show(wind.direction_degrees)}°)
            </span>
            <span>{show(wind.wind_scale_description)}</span>
          </div>

          <div className="wind-gusts">
            Peak gusts: <strong>{show(wind.gusts_kmh)} km/h</strong>
          </div>
        </div>
      </div>

      <span className="weather-label">24-hour speed & gusts</span>

      <div className="weather-chart" style={{ height: 120, marginTop: 6 }}>
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart data={wind.hourly_trend} margin={{ top: 5, right: 5, left: -25, bottom: 0 }}>
            <defs>
              <linearGradient id="windSpeedGrad" x1="0" y1="0" x2="0" y2="1">
                <stop offset="5%" stopColor="#0d9488" stopOpacity={0.18} />
                <stop offset="95%" stopColor="#0d9488" stopOpacity={0.0} />
              </linearGradient>
            </defs>
            <CartesianGrid stroke={GRID} vertical={false} />
            <XAxis dataKey="time" tick={AXIS_TICK} axisLine={AXIS_LINE} tickLine={false} interval={3} />
            <YAxis tick={AXIS_TICK} axisLine={false} tickLine={false} unit="k" />
            <Tooltip
              cursor={LINE_CURSOR}
              contentStyle={TOOLTIP_STYLE}
              labelStyle={TOOLTIP_LABEL_STYLE}
              formatter={(val: any, name: any) => [`${val} km/h`, name === "speed" ? "Wind Speed" : "Gusts"]}
            />
            <Area
              type="monotone"
              dataKey="speed"
              stroke="#0d9488"
              strokeWidth={2}
              fillOpacity={1}
              fill="url(#windSpeedGrad)"
              name="speed"
            />
            <Area
              type="monotone"
              dataKey="gusts"
              stroke="#9aa79f"
              strokeWidth={1.5}
              strokeDasharray="3 3"
              fill="none"
              name="gusts"
            />
          </AreaChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
};

export default WindPanel;
