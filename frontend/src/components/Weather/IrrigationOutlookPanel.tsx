import React from "react";
import { Droplets, HelpCircle } from "lucide-react";

export interface WaterOutlook {
  hours_covered_48h: number;
  hours_covered_72h: number;
  rain_48h_mm: number | null;
  rain_72h_mm: number | null;
  et0_48h_mm: number | null;
  et0_72h_mm: number | null;
  balance_48h_mm: number | null;
  balance_72h_mm: number | null;
  rain_probability_max_48h: number | null;
  rain_7d_mm: number | null;
  et0_7d_mm: number | null;
  dry_days_7d: number | null;
  headline: string;
  note: string;
}

const mm = (v: number | null | undefined, digits = 1) => (v === null || v === undefined ? "—" : `${v.toFixed(digits)} mm`);
const signed = (v: number | null | undefined) =>
  v === null || v === undefined ? "—" : `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(1)} mm`;

/** Weather-only water balance: rain against reference evapotranspiration. Not irrigation advice. */
export const IrrigationOutlookPanel: React.FC<{ outlook?: WaterOutlook | null }> = ({ outlook }) => {
  if (!outlook) return null;
  return (
    <div className="weather-card">
      <div className="weather-card-header">
        <div className="weather-card-title-group">
          <div className="weather-card-title-icon">
            <Droplets size={18} />
          </div>
          <div>
            <h3 className="weather-card-title">Rain and water loss</h3>
            <span className="weather-card-subtitle">Forecast rain against the water fields lose to the air</span>
          </div>
        </div>
      </div>

      <div className="irrigation-outlook-box">
        <div className="irrigation-advisory">
          <h4>{outlook.headline}</h4>
        </div>

        <div className="water-balance-strip">
          <div className="balance-item">
            <span className="balance-label">Rain, next 48 h</span>
            <span className="balance-val" style={{ color: "var(--info)" }}>{mm(outlook.rain_48h_mm)}</span>
          </div>
          <div className="balance-item">
            <span className="balance-label">Water loss, next 48 h</span>
            <span className="balance-val" style={{ color: "var(--brand)" }}>{mm(outlook.et0_48h_mm)}</span>
          </div>
          <div className="balance-item">
            <span className="balance-label" title="Rain minus water loss; below zero means the field loses more than the rain adds">Rain − water loss, 48 h</span>
            <span className="balance-val">{signed(outlook.balance_48h_mm)}</span>
          </div>
          <div className="balance-item">
            <span className="balance-label">Highest rain chance, 48 h</span>
            <span className="balance-val">{outlook.rain_probability_max_48h ?? "—"}{outlook.rain_probability_max_48h != null ? "%" : ""}</span>
          </div>
          <div className="balance-item">
            <span className="balance-label">Rain − water loss, 72 h</span>
            <span className="balance-val">{signed(outlook.balance_72h_mm)}</span>
          </div>
          <div className="balance-item">
            <span className="balance-label">Next 7 days</span>
            <span className="balance-val">{mm(outlook.rain_7d_mm, 0)} rain · {mm(outlook.et0_7d_mm, 0)} water loss</span>
          </div>
          <div className="balance-item">
            <span className="balance-label" title="Days with under 1 mm of rain, not necessarily in a row">Dry days in the next 7</span>
            <span className="balance-val">{outlook.dry_days_7d ?? "—"}</span>
          </div>
        </div>

        <div className="weather-disclaimer">
          <HelpCircle size={14} />
          <span>{outlook.note}</span>
        </div>
      </div>
    </div>
  );
};

export default IrrigationOutlookPanel;
