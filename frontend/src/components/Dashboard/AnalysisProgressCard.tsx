import React, { useEffect, useState } from "react";
import { CloudSun, Droplets, Layers, Map as MapIcon, Satellite, Sprout, Thermometer, Wheat } from "lucide-react";
import "./AnalysisProgressCard.css";

interface AnalysisProgressCardProps {
  type: "crop" | "moisture";
  fieldName?: string;
}

interface WorkItem {
  label: string;
  detail: string;
  icon: React.ReactNode;
}

// What the backend does for each request. The server does not report progress, so these are
// listed (not ticked off) and the card shows only the real elapsed time.
const CROP_WORK: WorkItem[] = [
  { label: "Sentinel-2 images of the last 8 months", detail: "Cloud and haze masking, at least 50% of the field clear, same-day tiles merged", icon: <Satellite size={16} /> },
  { label: "Crop cycles", detail: "Green-up, emergence, peak and harvest from the smoothed greenness curve", icon: <Sprout size={16} /> },
  { label: "Crop type", detail: "District crop statistics (DES/UPAg) combined with satellite signs, or your confirmed crop", icon: <Wheat size={16} /> },
  { label: "Growth stage", detail: "Days since sowing adjusted for this season's temperatures (growing degree days)", icon: <Thermometer size={16} /> },
  { label: "Canopy map", detail: "10 m pixels from the latest clear image", icon: <MapIcon size={16} /> },
];

const MOISTURE_WORK: WorkItem[] = [
  { label: "Crop cycle and stage", detail: "Same satellite and crop steps as the crop page", icon: <Sprout size={16} /> },
  { label: "Past years of this field", detail: "Sentinel-2 images from the same weeks since 2019, and Landsat surface temperature", icon: <Satellite size={16} /> },
  { label: "Weather and soil", detail: "Reference evapotranspiration and rain (Open-Meteo), soil water capacity (OpenLandMap)", icon: <CloudSun size={16} /> },
  { label: "Water balance", detail: "FAO-56 root-zone balance from your last irrigation, when entered", icon: <Droplets size={16} /> },
  { label: "Leaf-water map", detail: "Within-field differences on the latest clear image", icon: <Layers size={16} /> },
];

export const AnalysisProgressCard: React.FC<AnalysisProgressCardProps> = ({ type, fieldName }) => {
  const [elapsed, setElapsed] = useState(0);

  useEffect(() => {
    const started = Date.now();
    const timer = setInterval(() => setElapsed(Math.floor((Date.now() - started) / 1000)), 1000);
    return () => clearInterval(timer);
  }, []);

  const work = type === "crop" ? CROP_WORK : MOISTURE_WORK;
  const title = type === "crop" ? "Analysing the crop on your field" : "Analysing crop water stress and irrigation";
  const minutes = Math.floor(elapsed / 60);
  const seconds = elapsed % 60;

  return (
    <div className="analysis-progress-card" role="status" aria-live="polite">
      <div className="analysis-progress-header">
        <div className="analysis-radar-orb">
          {type === "crop" ? <Wheat className="analysis-orb-icon" size={20} /> : <Droplets className="analysis-orb-icon" size={20} />}
        </div>
        <div className="analysis-header-text">
          <div className="analysis-badge-row">
            <span className="analysis-live-badge">
              <span className="live-dot"></span> Working
            </span>
            {fieldName && <span className="analysis-field-badge">{fieldName}</span>}
          </div>
          <h3>{title}</h3>
          <p>
            This usually takes 20–60 seconds, longer when the satellite service is busy. You can leave this page;
            the analysis keeps running and the result is saved.
          </p>
        </div>
        <div className="analysis-percentage-badge" aria-label="Elapsed time">
          <span className="percentage-number">
            {minutes}:{seconds.toString().padStart(2, "0")}
          </span>
        </div>
      </div>

      <div className="analysis-bar-container analysis-bar-container--indeterminate">
        <div className="analysis-bar-fill analysis-bar-fill--indeterminate" />
      </div>

      <div className="analysis-steps-list">
        {work.map((item) => (
          <div key={item.label} className="analysis-step-item is-listed">
            <div className="step-icon-wrap">{item.icon}</div>
            <div className="step-info">
              <span className="step-label">{item.label}</span>
              <span className="step-detail">{item.detail}</span>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};
