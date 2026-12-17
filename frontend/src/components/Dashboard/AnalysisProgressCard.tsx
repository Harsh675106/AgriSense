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
  { label: "Field images of the last 8 months", detail: "Only clear, cloud-free views of your field are used", icon: <Satellite size={16} /> },
  { label: "Crop seasons", detail: "When each crop started, grew, ripened and was harvested", icon: <Sprout size={16} /> },
  { label: "Crop", detail: "Which crop is on your field", icon: <Wheat size={16} /> },
  { label: "Growth stage", detail: "Where the crop is in its season, adjusted for this season's weather", icon: <Thermometer size={16} /> },
  { label: "Green cover map", detail: "How evenly the crop covers your field", icon: <MapIcon size={16} /> },
];

const MOISTURE_WORK: WorkItem[] = [
  { label: "Crop and stage", detail: "The same crop check as the crop page", icon: <Sprout size={16} /> },
  { label: "Earlier years of this field", detail: "How this crop compares with the same weeks in earlier years", icon: <Satellite size={16} /> },
  { label: "Weather and soil", detail: "Rain, heat and how much water your soil holds", icon: <CloudSun size={16} /> },
  { label: "Irrigation", detail: "Water left in the root zone since your last irrigation", icon: <Droplets size={16} /> },
  { label: "Leaf water map", detail: "Drier and wetter parts of your field", icon: <Layers size={16} /> },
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
