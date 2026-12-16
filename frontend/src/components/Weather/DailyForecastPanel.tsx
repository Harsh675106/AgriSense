import React, { useState } from "react";
import {
  Calendar,
  ChevronDown,
  ChevronUp,
  CloudRain,
  Wind,
  Sunrise,
  Sunset,
} from "lucide-react";
import WeatherIcon from "./WeatherIcon";
import { isNum, show } from "./fmt";

interface DailyItem {
  date: string;
  day_name: string;
  formatted_date: string;
  weather_code: number | null;
  condition?: {
    label: string;
    description: string;
    icon_type: string;
    is_day?: boolean | null;
  };
  temp_max: number | null;
  temp_min: number | null;
  apparent_temp_max: number | null;
  apparent_temp_min: number | null;
  sunrise: string;
  sunset: string;
  daylight_duration_hours: number | null;
  sunshine_duration_hours: number | null;
  uv_index_max: number | null;
  precipitation_sum: number | null;
  precipitation_probability_max: number | null;
  wind_speed_max: number | null;
  wind_gusts_max: number | null;
  wind_direction_cardinal: string;
  et0_fao_sum?: number | null;
}

interface DailyForecastPanelProps {
  daily: DailyItem[];
}

export const DailyForecastPanel: React.FC<DailyForecastPanelProps> = ({ daily }) => {
  const [expandedIndex, setExpandedIndex] = useState<number | null>(null);

  const toggleExpand = (idx: number) => {
    setExpandedIndex(expandedIndex === idx ? null : idx);
  };

  // Find min and max across all days for normalized temp bar
  const mins = daily.map((d) => d.temp_min).filter(isNum);
  const maxs = daily.map((d) => d.temp_max).filter(isNum);
  const globalMin = mins.length ? Math.min(...mins) : 0;
  const globalMax = maxs.length ? Math.max(...maxs) : 1;
  const tempRange = globalMax - globalMin || 1;

  return (
    <div className="weather-card">
      <div className="weather-card-header">
        <div className="weather-card-title-group">
          <div className="weather-card-title-icon">
            <Calendar size={18} />
          </div>
          <div>
            <h3 className="weather-card-title">10-day outlook</h3>
            <span className="weather-card-subtitle">Medium-range forecast · tap a day for details</span>
          </div>
        </div>
      </div>

      <div className="daily-forecast-list">
        {daily.map((day, idx) => {
          const isExpanded = expandedIndex === idx;
          const tMin = day.temp_min;
          const tMax = day.temp_max;
          const barLeftPct = isNum(tMin) && isNum(tMax) ? Math.max(0, ((tMin - globalMin) / tempRange) * 100) : 0;
          const barWidthPct = isNum(tMin) && isNum(tMax) ? Math.max(4, ((tMax - tMin) / tempRange) * 100) : 0;

          return (
            <div
              key={day.date}
              className={`daily-forecast-item ${isExpanded ? "is-expanded" : ""}`}
              onClick={() => toggleExpand(idx)}
            >
              <div className="daily-row-main">
                {/* Day / Date */}
                <div>
                  <div className="daily-day-label">
                    {idx === 0 ? "Today" : idx === 1 ? "Tomorrow" : day.day_name}
                  </div>
                  <div className="daily-date-sub">{show(day.formatted_date)}</div>
                </div>

                {/* Condition Icon & Label */}
                <div className="daily-condition-col">
                  <WeatherIcon
                    iconType={day.condition?.icon_type ?? "cloudy"}
                    size={24}
                  />
                  <span>{day.condition?.label ?? "—"}</span>
                </div>

                {/* Min / Max Temp Bar */}
                <div className="daily-temp-bar-col">
                  <span className="daily-temp-min">{show(day.temp_min)}°</span>
                  <div className="daily-temp-visual-bar">
                    <div
                      className="daily-temp-bar-fill"
                      style={{
                        marginLeft: `${barLeftPct}%`,
                        width: `${barWidthPct}%`,
                      }}
                    />
                  </div>
                  <span className="daily-temp-max">{show(day.temp_max)}°</span>
                </div>

                {/* Precipitation */}
                <div className={`daily-extra-col ${(day.precipitation_probability_max ?? 0) > 25 ? "daily-extra-col--rain" : ""}`}>
                  <CloudRain size={14} />
                  <span>{show(day.precipitation_probability_max)}{isNum(day.precipitation_probability_max) ? "%" : ""} ({show(day.precipitation_sum)} mm)</span>
                </div>

                {/* Wind */}
                <div className="daily-extra-col">
                  <Wind size={14} />
                  <span>{show(day.wind_speed_max)} km/h</span>
                </div>

                {/* Expand Toggle */}
                <div className="daily-chevron">
                  {isExpanded ? <ChevronUp size={16} /> : <ChevronDown size={16} />}
                </div>
              </div>

              {/* Expandable Details Drawer */}
              {isExpanded && (
                <div className="daily-expanded-drawer">
                  <div>
                    <span className="daily-detail-label">Feels like</span>
                    <div className="daily-detail-value">
                      {show(day.apparent_temp_min)}°C – {show(day.apparent_temp_max)}°C
                    </div>
                  </div>

                  <div>
                    <span className="daily-detail-label">Sunrise / sunset (IST)</span>
                    <div className="daily-detail-value">
                      <Sunrise size={13} color="#d97706" /> {day.sunrise.split("T")[1]?.slice(0, 5) || day.sunrise}
                      <Sunset size={13} color="#ea580c" /> {day.sunset.split("T")[1]?.slice(0, 5) || day.sunset}
                    </div>
                  </div>

                  <div>
                    <span className="daily-detail-label">Daylight / sunshine</span>
                    <div className="daily-detail-value">
                      {show(day.daylight_duration_hours)}h / {show(day.sunshine_duration_hours)}h
                    </div>
                  </div>

                  <div>
                    <span className="daily-detail-label">Max wind gusts</span>
                    <div className="daily-detail-value">
                      {show(day.wind_gusts_max)} km/h ({show(day.wind_direction_cardinal)})
                    </div>
                  </div>

                  {day.et0_fao_sum !== null && day.et0_fao_sum !== undefined && (
                    <div>
                      <span className="daily-detail-label">Reference ET₀</span>
                      <div className="daily-detail-value" style={{ color: "var(--brand)" }}>
                        {show(day.et0_fao_sum)} mm/day
                      </div>
                    </div>
                  )}

                  <div>
                    <span className="daily-detail-label">Max UV index</span>
                    <div className="daily-detail-value" style={{ color: isNum(day.uv_index_max) && day.uv_index_max >= 8 ? "var(--danger)" : "var(--text)" }}>
                      {isNum(day.uv_index_max)
                        ? `${day.uv_index_max} (${day.uv_index_max >= 11 ? "Extreme" : day.uv_index_max >= 8 ? "Very high" : day.uv_index_max >= 6 ? "High" : day.uv_index_max >= 3 ? "Moderate" : "Low"})`
                        : "Not provided by this model"}
                    </div>
                  </div>
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
};

export default DailyForecastPanel;
