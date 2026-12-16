import React from "react";
import { AlertTriangle, AlertCircle, Info, ShieldCheck } from "lucide-react";

interface WeatherAlert {
  id: string;
  severity: string;
  category: string;
  title: string;
  message: string;
  recommendation: string;
  time_window: string;
}

interface WeatherAlertsPanelProps {
  alerts: WeatherAlert[];
}

export const WeatherAlertsPanel: React.FC<WeatherAlertsPanelProps> = ({ alerts }) => {
  if (alerts.length === 0) {
    return (
      <div className="weather-card">
        <div className="weather-alerts-clear">
          <ShieldCheck size={22} />
          <div>
            <h4>No severe weather alerts</h4>
            <span>Current conditions are within safe agricultural ranges.</span>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="weather-card">
      <div className="weather-card-header">
        <div className="weather-card-title-group">
          <div className="weather-card-title-icon weather-card-title-icon--danger">
            <AlertTriangle size={18} />
          </div>
          <div>
            <h3 className="weather-card-title">Active alerts ({alerts.length})</h3>
            <span className="weather-card-subtitle">Thresholds applied to the next 24 hours of the forecast</span>
          </div>
        </div>
      </div>

      <div className="alert-card-list">
        {alerts.map((alert) => {
          let sevClass = "alert-sev-advisory";
          let Icon = Info;
          if (alert.severity === "warning" || alert.severity === "critical") {
            sevClass = "alert-sev-warning";
            Icon = AlertTriangle;
          } else if (alert.severity === "caution") {
            sevClass = "alert-sev-caution";
            Icon = AlertCircle;
          }

          return (
            <div key={alert.id} className={`alert-card-item ${sevClass}`}>
              <Icon size={18} />
              <div className="alert-card-body">
                <div className="alert-card-title-row">
                  <span className="alert-card-title">{alert.title}</span>
                  <span className="alert-card-window">{alert.time_window}</span>
                </div>
                <p className="alert-card-message">{alert.message}</p>
                <div className="alert-card-action">
                  <strong>Action:</strong>
                  <span>{alert.recommendation}</span>
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};

export default WeatherAlertsPanel;
