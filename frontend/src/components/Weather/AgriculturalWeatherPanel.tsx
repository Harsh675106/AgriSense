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
  moisture_m3m3: number | null;
}

interface SoilTemperatureDepth {
  depth_label: string;
  temperature_c: number | null;
}

interface AgriculturalWeatherProps {
  agricultural: {
    et0_today_mm: number | null;
    et0_weekly_total_mm: number | null;
    et0_interpretation: string | null;
    et0_note: string;
    et0_trend: Array<{ date: string; day: string; et0: number | null; rain: number | null }>;
    soil_moisture_levels: SoilMoistureDepth[];
    soil_moisture_note: string;
    soil_temperatures: SoilTemperatureDepth[];
    current_vpd_kpa: number | null;
    vpd_status: string | null;
    vpd_explanation: string | null;
    vpd_trend: Array<{ time: string; vpd: number | null; temp: number | null }>;
  };
}

const show = (v: number | null | undefined, unit = "") => (v === null || v === undefined ? "—" : `${v}${unit}`);

export const AgriculturalWeatherPanel: React.FC<AgriculturalWeatherProps> = ({ agricultural }) => {
  const getVpdColor = (status: string | null) => {
    if (!status) return { bg: "#f6faf7", text: "#6b827b", border: "#dbe8df" };
    if (status === "Low") return { bg: "#eff6ff", text: "#1e40af", border: "#cfe0fd" };
    if (status === "Moderate") return { bg: "#eef8f0", text: "#163832", border: "#c6e3cf" };
    if (status === "High") return { bg: "#fff7ed", text: "#c2410c", border: "#fed7aa" };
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
            <h3 className="weather-card-title">Evaporation, soil and air</h3>
            <span className="weather-card-subtitle">Reference evapotranspiration, model soil moisture by depth and vapour pressure deficit</span>
          </div>
        </div>
      </div>

      <div className="agri-intel-grid">
        {/* Reference evapotranspiration (ET0) */}
        <div className="weather-subpanel">
          <div className="weather-subpanel-head">
            <div>
              <span className="weather-label">Reference evapotranspiration (ET₀) today</span>
              <div className="weather-big-value" style={{ color: "var(--brand)" }}>
                {show(agricultural.et0_today_mm)} <small className="weather-unit">mm</small>
              </div>
            </div>
            <span className="location-chip location-chip--green">
              Next 7 days: {show(agricultural.et0_weekly_total_mm, " mm")}
            </span>
          </div>

          <p className="weather-body-text" style={{ marginBottom: 6 }}>
            {agricultural.et0_interpretation || "Not available."}
          </p>
          <p className="weather-body-text" style={{ marginBottom: 14, fontSize: 12 }}>
            {agricultural.et0_note}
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
                  formatter={(val: any, name: any) => [val === null || val === undefined ? "—" : `${val} mm`, name === "et0" ? "ET₀" : "Rain"]}
                  labelFormatter={(lbl) => `Day: ${lbl}`}
                />
                <Bar dataKey="et0" fill="#5e9c7c" radius={[3, 3, 0, 0]} maxBarSize={14} name="et0" />
                <Bar dataKey="rain" fill="#60a5fa" radius={[3, 3, 0, 0]} maxBarSize={14} name="rain" />
              </BarChart>
            </ResponsiveContainer>
          </div>

          <div className="weather-legend">
            <span><span className="weather-legend-dot" style={{ background: "#5e9c7c" }} />ET₀</span>
            <span><span className="weather-legend-dot" style={{ background: "#60a5fa" }} />Rain</span>
          </div>
        </div>

        {/* Multi-depth soil moisture profile */}
        <div className="weather-subpanel">
          <div className="weather-subpanel-head">
            <div>
              <span className="weather-label">Soil moisture (weather model)</span>
              <div className="card-title" style={{ marginTop: 2 }}>Volumetric water content by depth</div>
            </div>
            <Layers size={18} color="#2563eb" />
          </div>

          <div>
            {agricultural.soil_moisture_levels.map((lvl) => (
              <div key={lvl.depth_code} className="soil-depth-item">
                <div className="soil-depth-header">
                  <span>{lvl.depth_label}</span>
                  <span>
                    <strong>{lvl.moisture_m3m3 === null ? "—" : `${lvl.moisture_m3m3.toFixed(3)} m³/m³`}</strong>
                  </span>
                </div>
              </div>
            ))}
          </div>

          <p className="weather-body-text" style={{ fontSize: 12 }}>{agricultural.soil_moisture_note}</p>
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
              {agricultural.vpd_status || "—"}
            </div>
          </div>

          <div className="weather-big-value">
            {show(agricultural.current_vpd_kpa)} <small className="weather-unit">kPa</small>
          </div>

          <p className="weather-body-text" style={{ marginTop: 4 }}>
            {agricultural.vpd_explanation || "Not available."}
          </p>

          <hr className="weather-divider" />

          <span className="weather-label">Soil temperature</span>

          <div className="soil-temp-grid">
            {agricultural.soil_temperatures.map((st) => (
              <div key={st.depth_label} className="soil-temp-card">
                <Thermometer size={15} color="#d97706" />
                <div>
                  <div className="soil-temp-label">{st.depth_label}</div>
                  <div className="soil-temp-val">{show(st.temperature_c, "°C")}</div>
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
