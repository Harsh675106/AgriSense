import React from "react";
import { useNavigate } from "react-router-dom";
import { CloudRain, Droplets, Sun, TriangleAlert, Sprout } from "lucide-react";
import type { WaterOutlook } from "./IrrigationOutlookPanel";

interface Props {
  summary?: string;
  outlook?: WaterOutlook | null;
  alerts?: { id: string; severity: string; title: string; message?: string; recommendation: string; time_window: string }[];
  /** Irrigation advice for the selected field, from its latest moisture analysis (if any). */
  fieldIrrigation?: { headline: string; status: string; analysedAt?: string | null } | null;
  hasField: boolean;
}

const mm = (v: number | null | undefined) => (v === null || v === undefined ? "—" : `${v.toFixed(1)} mm`);

/** Today's weather in farm terms. Irrigation advice comes only from the field's FAO-56 analysis. */
const TodayAdvice: React.FC<Props> = ({ summary, outlook, alerts = [], fieldIrrigation, hasField }) => {
  const navigate = useNavigate();
  return (
    <section className="weather-card today-advice">
      <div className="weather-card-header">
        <div className="weather-card-title-group">
          <div className="weather-card-title-icon"><Sprout size={18} /></div>
          <div>
            <h3 className="weather-card-title">Today for your field</h3>
            <span className="weather-card-subtitle">Weather alerts and irrigation</span>
          </div>
        </div>
      </div>

      {fieldIrrigation ? (
        <div className="advice-irrigation">
          <span className="weather-label">Irrigation (from your field's water balance)</span>
          <p className="advice-headline">{fieldIrrigation.headline}</p>
          {fieldIrrigation.analysedAt && <small>Analysed {new Date(fieldIrrigation.analysedAt).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}</small>}
        </div>
      ) : (
        <div className="advice-irrigation">
          <span className="weather-label">Irrigation</span>
          <p className="advice-summary">
            {hasField
              ? "Irrigation advice needs your crop, its growth stage, the soil and your last irrigation. Run the Water & Irrigation analysis for this field."
              : "Select a field to get irrigation advice. Weather alone cannot tell when a crop needs water."}
          </p>
          {hasField && (
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => navigate("/moisture-analysis")}>
              Open Water & Irrigation
            </button>
          )}
        </div>
      )}

      {outlook && (
        <div className="advice-facts">
          <div>
            <CloudRain size={16} />
            <span>Rain, next 48 h</span>
            <strong>{mm(outlook.rain_48h_mm)}</strong>
            <small>{outlook.rain_probability_max_48h != null ? `${outlook.rain_probability_max_48h}% highest chance` : "—"}</small>
          </div>
          <div>
            <Droplets size={16} />
            <span>Reference ET₀, 48 h</span>
            <strong>{mm(outlook.et0_48h_mm)}</strong>
            <small>grass reference, not your crop</small>
          </div>
          <div>
            <Sun size={16} />
            <span>Dry days</span>
            <strong>{outlook.dry_days_7d ?? "—"}</strong>
            <small>of the next 7 (under 1 mm)</small>
          </div>
        </div>
      )}

      {alerts.length > 0 && (
        <ul className="advice-list">
          {alerts.map((a) => (
            <li key={a.id} className="advice-item advice-item--alert">
              <TriangleAlert size={15} />
              <div>
                <strong>{a.title}</strong>
                <span>{a.message ? `${a.message} ` : ""}{a.recommendation}</span>
              </div>
              <em>{a.time_window}</em>
            </li>
          ))}
        </ul>
      )}

      {summary && <p className="advice-summary">{summary}</p>}
    </section>
  );
};

export default TodayAdvice;
