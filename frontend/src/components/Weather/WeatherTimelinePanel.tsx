import React from "react";
import { Clock, Droplets, Wind } from "lucide-react";
import WeatherIcon from "./WeatherIcon";
import { isNum, show } from "./fmt";

interface TimelinePeriod {
  period: string;
  time_range: string;
  temperature: number | null;
  condition?: {
    label: string;
    description: string;
    icon_type: string;
    is_day?: boolean | null;
  };
  precipitation_probability: number | null;
  rain_mm: number | null;
  relative_humidity: number | null;
  wind_speed: number | null;
}

interface WeatherTimelinePanelProps {
  timeline: TimelinePeriod[];
}

export const WeatherTimelinePanel: React.FC<WeatherTimelinePanelProps> = ({ timeline }) => {
  return (
    <div className="weather-card">
      <div className="weather-card-header">
        <div className="weather-card-title-group">
          <div className="weather-card-title-icon">
            <Clock size={18} />
          </div>
          <div>
            <h3 className="weather-card-title">Through the day</h3>
            <span className="weather-card-subtitle">Morning to night outlook</span>
          </div>
        </div>
      </div>

      <div className="timeline-card-grid">
        {timeline.map((item) => (
          <div key={item.period} className="timeline-period-item">
            <span className="timeline-period-name">{show(item.period)}</span>
            <span className="timeline-period-range">{show(item.time_range)}</span>

            <WeatherIcon
              iconType={item.condition?.icon_type ?? "cloudy"}
              isDay={item.condition?.is_day ?? true}
              size={32}
            />

            <span className="timeline-period-temp">{show(item.temperature)}°C</span>

            <span className="timeline-period-condition">{item.condition?.label ?? "—"}</span>

            <div className="timeline-period-meta">
              <span className={`inline-meta ${(item.precipitation_probability ?? 0) > 30 ? "inline-meta--rain" : ""}`}>
                <Droplets size={12} />
                {show(item.precipitation_probability)}{isNum(item.precipitation_probability) ? "%" : ""}
              </span>
              <span className="inline-meta">
                <Wind size={12} />
                {show(item.wind_speed)} km/h
              </span>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};

export default WeatherTimelinePanel;
