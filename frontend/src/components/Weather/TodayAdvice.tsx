import React from "react";
import { CloudRain, Droplets, Sun, TriangleAlert, Sprout } from "lucide-react";

interface Props {
  summary?: string;
  outlook?: {
    forecast_rainfall_48h_mm: number;
    forecast_et0_48h_mm: number;
    rain_probability_max_48h: number;
    upcoming_dry_days_count: number;
    risk_level: string;
    advisory_headline: string;
    field_actions?: string[];
  };
  alerts?: { id: string; severity: string; title: string; recommendation: string; time_window: string }[];
}

const riskTone = (risk = "") => {
  const r = risk.toLowerCase();
  if (r.includes("high") || r.includes("severe") || r.includes("critical")) return "bad";
  if (r.includes("moder") || r.includes("medium")) return "warn";
  return "ok";
};

/** One card that answers "what does today's weather mean for my field?" */
const TodayAdvice: React.FC<Props> = ({ summary, outlook, alerts = [] }) => {
  const tone = riskTone(outlook?.risk_level);
  const actions = (outlook?.field_actions || []).slice(0, 3);

  return (
    <section className="weather-card today-advice">
      <div className="weather-card-header">
        <div className="weather-card-title-group">
          <div className="weather-card-title-icon"><Sprout size={18} /></div>
          <div>
            <h3 className="weather-card-title">What this means for your field</h3>
            <span className="weather-card-subtitle">Irrigation and field work, next 48 hours</span>
          </div>
        </div>
        {outlook && (
          <span className={`advice-risk advice-risk--${tone}`}>
            Water demand: {outlook.risk_level.toLowerCase()}
          </span>
        )}
      </div>

      {outlook && <p className="advice-headline">{outlook.advisory_headline}</p>}

      {outlook && (
        <div className="advice-facts">
          <div>
            <CloudRain size={16} />
            <span>Rain expected</span>
            <strong>{outlook.forecast_rainfall_48h_mm} mm</strong>
            <small>{outlook.rain_probability_max_48h}% max chance</small>
          </div>
          <div>
            <Droplets size={16} />
            <span>Crop water use</span>
            <strong>{outlook.forecast_et0_48h_mm} mm</strong>
            <small>evapotranspiration</small>
          </div>
          <div>
            <Sun size={16} />
            <span>Dry days ahead</span>
            <strong>{outlook.upcoming_dry_days_count}</strong>
            <small>in the next 10 days</small>
          </div>
        </div>
      )}

      {(actions.length > 0 || alerts.length > 0) && (
        <ul className="advice-list">
          {alerts.map((a) => (
            <li key={a.id} className="advice-item advice-item--alert">
              <TriangleAlert size={15} />
              <div>
                <strong>{a.title}</strong>
                <span>{a.recommendation}</span>
              </div>
              <em>{a.time_window}</em>
            </li>
          ))}
          {actions.map((action) => (
            <li key={action} className="advice-item">
              <span className="advice-dot" />
              <div><span>{action}</span></div>
            </li>
          ))}
        </ul>
      )}

      {summary && <p className="advice-summary">{summary}</p>}
    </section>
  );
};

export default TodayAdvice;
