import React from "react";

export const WeatherSkeleton: React.FC = () => {
  return (
    <div className="weather-page-container" aria-busy="true" aria-label="Loading weather forecast">
      {/* Header */}
      <div className="weather-skeleton-header">
        <div className="weather-skeleton-box" style={{ width: 260, maxWidth: "100%", height: 52 }} />
        <div className="weather-skeleton-box" style={{ width: 320, maxWidth: "100%", height: 34 }} />
      </div>

      {/* Summary */}
      <div className="weather-skeleton-box" style={{ height: 58, borderRadius: "var(--radius-lg)" }} />

      {/* Hero grid */}
      <div className="weather-hero-grid">
        <div className="weather-skeleton-box" style={{ height: 250, borderRadius: "var(--radius-lg)" }} />
        <div className="weather-skeleton-box" style={{ height: 250, borderRadius: "var(--radius-lg)" }} />
      </div>

      {/* Hourly */}
      <div className="weather-skeleton-box" style={{ height: 300, borderRadius: "var(--radius-lg)" }} />

      {/* Daily */}
      <div className="weather-skeleton-box" style={{ height: 360, borderRadius: "var(--radius-lg)" }} />
    </div>
  );
};

export default WeatherSkeleton;
