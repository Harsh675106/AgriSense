import React, { useCallback, useEffect, useState } from "react";
import { AlertTriangle, MapPin, RefreshCw } from "lucide-react";
import { useFieldContext } from "../layouts/DashboardLayout";
import ApiService from "../services/api";
import MoistureStress from "./DashboardSections/MoistureStress";
import {
  clearAnalysisCacheForField,
  farmVersion,
  getCachedAt,
  getCachedMoistureResult,
  setCachedMoistureResult,
  shareInflightRun,
} from "../utils/analysisCache";
import StagePageWrapper from "../components/StageNavigation/StagePageWrapper";
import { AnalysisProgressCard } from "../components/Dashboard/AnalysisProgressCard";
import "./Dashboard.css";

const MoistureAnalysisPage: React.FC = () => {
  const { activeFieldId, selectedFieldData } = useFieldContext();
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<any | null>(null);
  const [cachedAt, setCachedAt] = useState<string | null>(null);
  const [runToken, setRunToken] = useState(0);

  const version = selectedFieldData ? farmVersion("moisture", selectedFieldData) : null;

  useEffect(() => {
    if (!activeFieldId || !selectedFieldData) {
      setResult(null);
      return;
    }
    const fieldId = activeFieldId;
    const cached = getCachedMoistureResult(fieldId, version);
    if (cached) {
      setResult(cached);
      setCachedAt(getCachedAt("moisture", fieldId));
      setError(null);
      return;
    }

    let cancelled = false;
    setLoading(true);
    setError(null);
    shareInflightRun(`moisture:${fieldId}:${version}`, async () => {
      const res = await ApiService.analyzeMoistureStage(fieldId);
      setCachedMoistureResult(fieldId, res, version);
      return res;
    })
      .then((response) => {
        if (cancelled) return;
        setResult(response);
        setCachedAt(new Date().toISOString());
      })
      .catch((err: any) => {
        if (cancelled) return;
        setError(err?.message || "Moisture analysis failed.");
        setResult(null);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeFieldId, version, runToken]);

  const rerun = useCallback(() => {
    if (activeFieldId) clearAnalysisCacheForField(activeFieldId);
    setRunToken((t) => t + 1);
  }, [activeFieldId]);

  if (!activeFieldId || !selectedFieldData) {
    return (
      <StagePageWrapper stageId="moisture">
        <div className="analysis-empty-card">
          <MapPin size={32} className="analysis-empty-icon" />
          <div>
            <h4>No field selected</h4>
            <p>Select a registered field from History or complete Area Selection first.</p>
          </div>
        </div>
      </StagePageWrapper>
    );
  }

  if (loading) {
    return (
      <StagePageWrapper stageId="moisture">
        <AnalysisProgressCard type="moisture" fieldName={selectedFieldData?.field_name || activeFieldId} />
      </StagePageWrapper>
    );
  }

  if (error || !result) {
    return (
      <StagePageWrapper stageId="moisture">
        <div className="analysis-error-card">
          <AlertTriangle size={24} className="analysis-error-icon" />
          <div className="analysis-error-content">
            <h4>Water stress analysis could not be completed</h4>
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
    <StagePageWrapper stageId="moisture">
      <MoistureStress result={result} cachedAt={cachedAt} onRerun={rerun} />
    </StagePageWrapper>
  );
};

export default MoistureAnalysisPage;
