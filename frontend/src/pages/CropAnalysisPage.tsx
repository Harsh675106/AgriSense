import React, { useCallback, useEffect, useState } from "react";
import { AlertTriangle, MapPin, RefreshCw } from "lucide-react";
import { useFieldContext } from "../layouts/DashboardLayout";
import ApiService from "../services/api";
import CropClassification from "./DashboardSections/CropClassification";
import {
  clearAnalysisCacheForField,
  farmVersion,
  getCachedAt,
  getCachedCropResult,
  setCachedCropResult,
  shareInflightRun,
} from "../utils/analysisCache";
import StagePageWrapper from "../components/StageNavigation/StagePageWrapper";
import { AnalysisProgressCard } from "../components/Dashboard/AnalysisProgressCard";
import "./Dashboard.css";

const CropAnalysisPage: React.FC = () => {
  const { activeFieldId, selectedFieldData } = useFieldContext();
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<any | null>(null);
  const [cachedAt, setCachedAt] = useState<string | null>(null);
  const [runToken, setRunToken] = useState(0);

  const version = selectedFieldData ? farmVersion("crop", selectedFieldData) : null;

  useEffect(() => {
    if (!activeFieldId || !selectedFieldData) {
      setResult(null);
      return;
    }
    const fieldId = activeFieldId;
    const cached = getCachedCropResult(fieldId, version);
    if (cached) {
      setResult(cached);
      setCachedAt(getCachedAt("crop", fieldId));
      setError(null);
      return;
    }

    // Set on unmount / field change so a finished run doesn't update a page that moved on.
    let cancelled = false;
    setLoading(true);
    setError(null);
    shareInflightRun(`crop:${fieldId}:${version}`, async () => {
      const res = await ApiService.analyzeCropStage(fieldId);
      setCachedCropResult(fieldId, res, version);
      return res;
    })
      .then((response) => {
        if (cancelled) return;
        setResult(response);
        setCachedAt(new Date().toISOString());
      })
      .catch((err: any) => {
        if (cancelled) return;
        setError(err?.message || "Crop analysis failed.");
        setResult(null);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
    // selectedFieldData is reflected in `version`; geometry changes give a new field id
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeFieldId, version, runToken]);

  const rerun = useCallback(() => {
    if (activeFieldId) clearAnalysisCacheForField(activeFieldId);
    setRunToken((t) => t + 1);
  }, [activeFieldId]);

  if (!activeFieldId || !selectedFieldData) {
    return (
      <StagePageWrapper stageId="crop">
        <div className="analysis-empty-card">
          <MapPin size={32} className="analysis-empty-icon" />
          <div>
            <h4>No field selected</h4>
            <p>Select a registered field from History or draw a boundary on the Area Selection page.</p>
          </div>
        </div>
      </StagePageWrapper>
    );
  }

  if (loading) {
    return (
      <StagePageWrapper stageId="crop">
        <AnalysisProgressCard type="crop" fieldName={selectedFieldData?.field_name || activeFieldId} />
      </StagePageWrapper>
    );
  }

  if (error || !result) {
    return (
      <StagePageWrapper stageId="crop">
        <div className="analysis-error-card">
          <AlertTriangle size={24} className="analysis-error-icon" />
          <div className="analysis-error-content">
            <h4>Crop analysis could not be completed</h4>
            <p>{error || "No result."}</p>
            <button type="button" className="btn btn-secondary btn-sm" onClick={rerun}>
              <RefreshCw size={14} />
              <span>Try again</span>
            </button>
          </div>
        </div>
      </StagePageWrapper>
    );
  }

  return (
    <StagePageWrapper stageId="crop">
      <CropClassification result={result} cachedAt={cachedAt} onRerun={rerun} />
    </StagePageWrapper>
  );
};

export default CropAnalysisPage;
