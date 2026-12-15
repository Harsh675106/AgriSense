import {
  Sprout,
  Layers,
  Thermometer,
  Activity,
} from "lucide-react";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
} from "recharts";
import { AXIS_LINE, AXIS_TICK, BAR_CURSOR, GRID, TOOLTIP_LABEL_STYLE, TOOLTIP_STYLE } from "./chartTheme";

interface SoilMoistureDepth {
  depth_label: string;
  depth_code: string;
  moisture_m3m3: number;
  moisture_percentage: number;
  status: string;
}

interface SoilTemperatureDepth {
  depth_label: string;
  temperature_c: number;
}

interface AgriculturalWeatherProps {
  agricultural: {
    et0_today_mm: number;
    et0_weekly_total_mm: number;
    et0_interpretation: string;
    et0_trend: Array<{ date: string; day: string; et0: number; rain: number }>;
    soil_moisture_levels: SoilMoistureDepth[];
    soil_temperatures: SoilTemperatureDepth[];
    current_vpd_kpa: number;
    vpd_status: string;
    vpd_explanation: string;
    vpd_trend: Array<{ time: string; vpd: number; temp: number }>;
  };
}

export const AgriculturalWeatherPanel: React.FC<AgriculturalWeatherProps> = ({ agricultural }) => {
  const getSoilStatusColor = (status: string) => {
    if (status.includes("Dry")) return "#ef4444";
    if (status.includes("Moderate Deficit")) return "#f59e0b";
    if (status.includes("Adequate")) return "#5e9c7c";
    return "#3b82f6";
  };

  const getVpdColor = (status: string) => {
    if (status.includes("Low")) return { bg: "#eff6ff", text: "#1e40af", border: "#cfe0fd" };
    if (status.includes("Optimal")) return { bg: "#eef8f0", text: "#163832", border: "#c6e3cf" };
    if (status.includes("Moderate")) return { bg: "#fffbeb", text: "#92400e", border: "#fde3a7" };
    if (status.includes("High")) return { bg: "#fff7ed", text: "#c2410c", border: "#fed7aa" };
    return { bg: "#fef2f2", text: "#991b1b", border: "#fbd0d0" };
  };

  const vpdColors = getVpdColor(agricultural.vpd_status);

  return (
    <div className="weather-card">
      <div className="weather-card-header">
        <div className="weather-card-title-group">
          <div className="weather-card-title-icon">
            <Sprout size={18} />
          </div>
          <div>
            <h3 className="weather-card-title">Crop water & soil</h3>
            <span className="weather-card-subtitle">FAO-56 evapotranspiration, soil moisture by depth and vapour pressure deficit</span>
          </div>
        </div>
      </div>

      <div className="agri-intel-grid">
        {/* Reference evapotranspiration (ET0) */}
        <div className="weather-subpanel">
          <div className="weather-subpanel-head">
            <div>
              <span className="weather-label">Reference ET₀ (FAO-56)</span>
              <div className="weather-big-value" style={{ color: "var(--brand)" }}>
                {agricultural.et0_today_mm} <small className="weather-unit">mm/day</small>
              </div>
            </div>
            <span className="location-chip location-chip--green">
              7-day sum: {agricultural.et0_weekly_total_mm} mm
            </span>
          </div>

          <p className="weather-body-text" style={{ marginBottom: 14 }}>
            {agricultural.et0_interpretation}
          </p>

          <span className="weather-label">7-day ET₀ vs rainfall</span>

          <div className="weather-chart" style={{ height: 130, marginTop: 6 }}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={agricultural.et0_trend} margin={{ top: 5, right: 5, left: -25, bottom: 0 }}>
                <CartesianGrid stroke={GRID} vertical={false} />
                <XAxis dataKey="day" tick={AXIS_TICK} axisLine={AXIS_LINE} tickLine={false} />
                <YAxis tick={AXIS_TICK} axisLine={false} tickLine={false} unit="mm" />
                <Tooltip
                  cursor={BAR_CURSOR}
                  contentStyle={TOOLTIP_STYLE}
                  labelStyle={TOOLTIP_LABEL_STYLE}
                  formatter={(val: any, name: any) => [`${val} mm`, name === "et0" ? "ET₀ Demand" : "Rainfall"]}
                  labelFormatter={(lbl) => `Day: ${lbl}`}
                />
                <Bar dataKey="et0" fill="#5e9c7c" radius={[3, 3, 0, 0]} maxBarSize={14} name="et0" />
                <Bar dataKey="rain" fill="#60a5fa" radius={[3, 3, 0, 0]} maxBarSize={14} name="rain" />
              </BarChart>
            </ResponsiveContainer>
          </div>

          <div className="weather-legend">
            <span><span className="weather-legend-dot" style={{ background: "#5e9c7c" }} />ET₀ demand</span>
            <span><span className="weather-legend-dot" style={{ background: "#60a5fa" }} />Rainfall</span>
          </div>
        </div>

        {/* Multi-depth soil moisture profile */}
        <div className="weather-subpanel">
          <div className="weather-subpanel-head">
            <div>
              <span className="weather-label">Soil moisture profile</span>
              <div className="card-title" style={{ marginTop: 2 }}>Volumetric water by depth</div>
            </div>
            <Layers size={18} color="#2563eb" />
          </div>

          <div>
            {agricultural.soil_moisture_levels.map((lvl) => {
              const statusColor = getSoilStatusColor(lvl.status);
              return (
                <div key={lvl.depth_code} className="soil-depth-item">
                  <div className="soil-depth-header">
                    <span>{lvl.depth_label}</span>
                    <span>
                      <strong>{lvl.moisture_m3m3} m³/m³</strong> ({lvl.status})
                    </span>
                  </div>
                  <div className="soil-progress-track">
                    <div
                      className="soil-progress-fill"
                      style={{
                        width: `${lvl.moisture_percentage}%`,
                        backgroundColor: statusColor,
                      }}
                    />
                  </div>
                </div>
              );
            })}
          </div>

          <div className="weather-legend">
            <span><span className="weather-legend-dot" style={{ background: "#5e9c7c" }} />Adequate</span>
            <span><span className="weather-legend-dot" style={{ background: "#f59e0b" }} />Moderate deficit</span>
            <span><span className="weather-legend-dot" style={{ background: "#ef4444" }} />Below refill</span>
          </div>
        </div>

        {/* VPD + soil temperatures */}
        <div className="weather-subpanel">
          <div className="weather-subpanel-head" style={{ marginBottom: 6 }}>
            <span className="weather-label">Vapour pressure deficit (VPD)</span>
            <div
              className="vpd-badge-container"
              style={{
                background: vpdColors.bg,
                color: vpdColors.text,
                border: `1px solid ${vpdColors.border}`,
              }}
            >
              <Activity size={12} />
              {agricultural.vpd_status}
            </div>
          </div>

          <div className="weather-big-value">
            {agricultural.current_vpd_kpa} <small className="weather-unit">kPa</small>
          </div>

          <p className="weather-body-text" style={{ marginTop: 4 }}>
            {agricultural.vpd_explanation}
          </p>

          <hr className="weather-divider" />

          <span className="weather-label">Soil temperature</span>

          <div className="soil-temp-grid">
            {agricultural.soil_temperatures.map((st) => (
              <div key={st.depth_label} className="soil-temp-card">
                <Thermometer size={15} color="#d97706" />
                <div>
                  <div className="soil-temp-label">{st.depth_label}</div>
                  <div className="soil-temp-val">{st.temperature_c}°C</div>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
};

export default AgriculturalWeatherPanel;
