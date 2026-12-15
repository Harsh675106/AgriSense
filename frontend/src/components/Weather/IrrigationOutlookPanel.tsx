import React from "react";
import {
  Droplets,
  AlertCircle,
  CheckCircle2,
  HelpCircle,
} from "lucide-react";

interface IrrigationOutlookProps {
  outlook: {
    forecast_rainfall_48h_mm: number;
    forecast_rainfall_72h_mm: number;
    forecast_et0_48h_mm: number;
    forecast_et0_72h_mm: number;
    net_atmospheric_deficit_48h_mm: number;
    net_atmospheric_deficit_72h_mm: number;
    rain_probability_max_48h: number;
    upcoming_dry_days_count: number;
    risk_level: string;
    advisory_headline: string;
    advisory_body: string;
    field_actions: string[];
    scientific_disclaimer: string;
  };
}

export const IrrigationOutlookPanel: React.FC<IrrigationOutlookProps> = ({ outlook }) => {
  return (
    <div className="weather-card">
      <div className="weather-card-header">
        <div className="weather-card-title-group">
          <div className="weather-card-title-icon">
            <Droplets size={18} />
          </div>
          <div>
            <h3 className="weather-card-title">Irrigation outlook</h3>
            <span className="weather-card-subtitle">Atmospheric water balance and scheduling guidance</span>
          </div>
        </div>

        <div className={`irrigation-risk-badge irrigation-risk-${outlook.risk_level}`}>
          <AlertCircle size={13} />
          <span>Demand risk: {outlook.risk_level}</span>
        </div>
      </div>

      <div className="irrigation-outlook-box">
        <div className="irrigation-advisory">
          <h4>{outlook.advisory_headline}</h4>
          <p>{outlook.advisory_body}</p>
        </div>

        {/* Atmospheric water balance */}
        <div className="water-balance-strip">
          <div className="balance-item">
            <span className="balance-label">48h rain forecast</span>
            <span className="balance-val" style={{ color: "var(--info)" }}>
              {outlook.forecast_rainfall_48h_mm} mm
            </span>
          </div>

          <div className="balance-item">
            <span className="balance-label">48h ET₀ demand</span>
            <span className="balance-val" style={{ color: "var(--brand)" }}>
              {outlook.forecast_et0_48h_mm} mm
            </span>
          </div>

          <div className="balance-item">
            <span className="balance-label">48h net deficit</span>
            <span className="balance-val" style={{ color: outlook.net_atmospheric_deficit_48h_mm > 6 ? "#c2410c" : "var(--text)" }}>
              {outlook.net_atmospheric_deficit_48h_mm > 0 ? `-${outlook.net_atmospheric_deficit_48h_mm}` : `+${Math.abs(outlook.net_atmospheric_deficit_48h_mm)}`} mm
            </span>
          </div>

          <div className="balance-item">
            <span className="balance-label">48h rain probability</span>
            <span className="balance-val">{outlook.rain_probability_max_48h}%</span>
          </div>

          <div className="balance-item">
            <span className="balance-label">7-day dry window</span>
            <span className="balance-val">{outlook.upcoming_dry_days_count} days</span>
          </div>
        </div>

        {/* Recommended field actions */}
        {outlook.field_actions.length > 0 && (
          <div>
            <span className="weather-label">Recommended actions</span>

            <div className="irrigation-action-list">
              {outlook.field_actions.map((act, i) => (
                <div key={i} className="irrigation-action-item">
                  <CheckCircle2 size={16} />
                  <span>{act}</span>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Disclaimer */}
        <div className="weather-disclaimer">
          <HelpCircle size={14} />
          <span>{outlook.scientific_disclaimer}</span>
        </div>
      </div>
    </div>
  );
};

export default IrrigationOutlookPanel;
