import React, { useState, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { Trash2, Calendar, MapPin, CheckCircle, AlertCircle, ArrowUpRight, Layers, Lock, Plus } from "lucide-react";
import ApiService from "../services/api";
import { useFieldContext } from "../layouts/DashboardLayout";
import StageNavigation, { canAccessAnalysisStage } from "../components/StageNavigation/StageNavigation";
import { ANALYSIS_STAGES } from "../constants/analysisStages";
import type { AnalysisStageId } from "../constants/analysisStages";
import { clearAnalysisCacheForField, hasCachedCropResult, hasCachedMoistureResult } from "../utils/analysisCache";

const History: React.FC = () => {
  const navigate = useNavigate();
  const { activeFieldId, setActiveFieldId, setSelectedFieldData, areaUnit } = useFieldContext();

  const [fields, setFields] = useState<any[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionLoading, setActionLoading] = useState<string | null>(null);
  const [previewStage, setPreviewStage] = useState<AnalysisStageId>("area");

  useEffect(() => {
    sessionStorage.removeItem("agrisense_from_history");
  }, []);

  const loadHistory = async () => {
    setIsLoading(true);
    setError(null);
    try {
      const data = await ApiService.listFields();
      setFields(data);
    } catch (err: any) {
      setError(err.message || "Failed to retrieve fields history.");
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    loadHistory();
  }, []);

  const handleSelectField = (field: any) => {
    setActiveFieldId(field.field_id);
    setSelectedFieldData(field);
  };

  const handleViewField = (field: any) => {
    handleSelectField(field);
    setPreviewStage("area");
    sessionStorage.setItem("agrisense_stage_direction", "forward");
    sessionStorage.setItem("agrisense_from_history", "true");
    navigate("/area-selection");
  };

  // "Open" goes to the field's crop results; "View on map" (handleViewField) shows the boundary
  const handleBrowseAnalysis = (field: any) => {
    handleSelectField(field);
    setPreviewStage("crop");
    sessionStorage.setItem("agrisense_stage_direction", "forward");
    sessionStorage.setItem("agrisense_from_history", "true");
    navigate("/crop-analysis");
  };

  const handleStageNavigate = (direction: "prev" | "next" | "jump", targetPath: string) => {
    const targetStage = ANALYSIS_STAGES.find((s) => s.path === targetPath);
    if (targetStage) {
      setPreviewStage(targetStage.id);
    }

    sessionStorage.setItem(
      "agrisense_stage_direction",
      direction === "prev" ? "back" : "forward",
    );
    sessionStorage.setItem("agrisense_from_history", "true");
    navigate(targetPath);
  };

  const handleQuickLink = (stageId: AnalysisStageId, path: string) => {
    if (!activeFieldId || !canAccessAnalysisStage(stageId, activeFieldId)) return;
    handleStageNavigate("jump", path);
  };

  const handleDeleteField = async (e: React.MouseEvent, fieldId: string) => {
    e.stopPropagation();
    if (!window.confirm(`Are you sure you want to delete Field ${fieldId}?`)) {
      return;
    }

    setActionLoading(fieldId);
    try {
      await ApiService.deleteField(fieldId);
      clearAnalysisCacheForField(fieldId);
      setFields((currentFields) => currentFields.filter((field) => field.field_id !== fieldId));
      setActiveFieldId((activeFieldId) => activeFieldId === fieldId ? null : activeFieldId);
      setSelectedFieldData((selectedField: any | null) => selectedField?.field_id === fieldId ? null : selectedField);
    } catch (err: any) {
      setError(err.message || "Could not delete field. Please try again.");
    } finally {
      setActionLoading(null);
    }
  };

  const formatArea = (hectares: number, acres: number) => {
    if (areaUnit === "acres") {
      return `${acres.toFixed(2)} ac`;
    }
    return `${hectares.toFixed(2)} ha`;
  };

  const formatDate = (dateStr: string) => {
    try {
      const d = new Date(dateStr);
      return d.toLocaleDateString("en-GB", {
        day: "2-digit",
        month: "short",
        year: "numeric"
      });
    } catch {
      return dateStr;
    }
  };

  const getStageResultBadge = (stageId: AnalysisStageId): string | null => {
    if (!activeFieldId) return null;
    if (stageId === "crop" && hasCachedCropResult(activeFieldId)) return "Results ready";
    if (stageId === "moisture" && hasCachedMoistureResult(activeFieldId)) return "Results ready";
    return null;
  };

  return (
    <div className="history-page">
      <div className="page-head">
        <div>
          <h1 className="page-title">Field history</h1>
          <p className="page-subtitle">
            Your registered fields. Select one to make it active, then open any analysis stage.
          </p>
        </div>
        <button type="button" className="btn" onClick={() => navigate("/area-selection")}>
          <Plus size={16} />
          New field
        </button>
      </div>

      <div className="stat-grid">
        <div className="stat-tile">
          <span className="icon-chip"><MapPin size={18} /></span>
          <div className="stat-tile-body">
            <div className="stat-tile-label">Registered fields</div>
            <div className="stat-tile-value">{isLoading ? "–" : fields.length}</div>
          </div>
        </div>
        <div className="stat-tile">
          <span className="icon-chip"><CheckCircle size={18} /></span>
          <div className="stat-tile-body">
            <div className="stat-tile-label">Active field</div>
            <div className={`stat-tile-value ${activeFieldId ? "mono" : ""}`}>{activeFieldId || "None"}</div>
          </div>
        </div>
        <div className="stat-tile">
          <span className="icon-chip"><Layers size={18} /></span>
          <div className="stat-tile-body">
            <div className="stat-tile-label">Total area</div>
            <div className="stat-tile-value">
              {isLoading
                ? "–"
                : formatArea(
                    fields.reduce((sum, f) => sum + (f.area_hectares || 0), 0),
                    fields.reduce((sum, f) => sum + (f.area_acres || 0), 0),
                  )}
            </div>
          </div>
        </div>
      </div>

      {error && (
        <div className="alert-container alert-danger" role="alert">
          <AlertCircle size={16} />
          <span>{error}</span>
        </div>
      )}

      {isLoading ? (
        <div className="page-stack" style={{ gap: 10 }}>
          {[1, 2, 3].map((n) => (
            <div key={n} className="loading-skeleton" />
          ))}
        </div>
      ) : fields.length === 0 ? (
        <div className="empty-state">
          <div className="empty-state-icon">
            <MapPin size={24} />
          </div>
          <div>
            <h4 className="empty-state-title">No fields yet</h4>
            <p className="empty-state-text">
              Draw a field boundary on the map and confirm it. It will show up here for future analysis.
            </p>
          </div>
          <button onClick={() => navigate("/area-selection")} className="btn">
            <Plus size={16} />
            Add your first field
          </button>
        </div>
      ) : (
        <div className="history-card">
          <div className="table-scroll">
            <table className="history-table">
              <thead>
                <tr>
                  <th>Field ID</th>
                  <th>Location</th>
                  <th>Area</th>
                  <th>Perimeter</th>
                  <th>Registered</th>
                  <th>Status</th>
                  <th style={{ textAlign: "right" }}>Actions</th>
                </tr>
              </thead>
              <tbody>
                {fields.map((field) => (
                  <tr
                    key={field.id}
                    onClick={() => handleSelectField(field)}
                    className={`history-row ${activeFieldId === field.field_id ? "history-row--selected" : ""}`}
                  >
                    <td className="cell-id">{field.field_id}</td>
                    <td>
                      <span className="cell-with-icon">
                        <MapPin size={14} />
                        <span>
                          {field.village ? `${field.village}, ` : ""}
                          {field.district ? `${field.district}, ` : ""}
                          {field.state || field.country || "Unknown location"}
                        </span>
                      </span>
                    </td>
                    <td className="cell-strong">{formatArea(field.area_hectares, field.area_acres)}</td>
                    <td>{(field.perimeter_m / 1000).toFixed(2)} km</td>
                    <td>
                      <span className="cell-with-icon">
                        <Calendar size={14} />
                        <span>{formatDate(field.created_at)}</span>
                      </span>
                    </td>
                    <td>
                      <span className="badge badge--green">
                        <CheckCircle size={12} />
                        Ready
                      </span>
                    </td>
                    <td onClick={(e) => e.stopPropagation()}>
                      <div className="cell-actions">
                        <button
                          onClick={() => handleBrowseAnalysis(field)}
                          className="btn btn-secondary btn-sm"
                          title="Open this field's analysis stages"
                        >
                          <Layers size={14} />
                          Open
                        </button>
                        <button
                          onClick={() => handleViewField(field)}
                          className="btn btn-secondary btn-icon"
                          title="View on map"
                          aria-label={`View ${field.field_id} on map`}
                        >
                          <ArrowUpRight size={15} />
                        </button>
                        <button
                          onClick={(e) => handleDeleteField(e, field.field_id)}
                          className="btn btn-danger-ghost btn-icon"
                          disabled={actionLoading === field.field_id}
                          title="Delete field"
                          aria-label={`Delete ${field.field_id}`}
                        >
                          <Trash2 size={15} />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {fields.length > 0 && (
        <div className="history-analysis-nav">
          <div className="history-analysis-nav-header">
            <Layers />
            <div>
              <h4>Analysis stages</h4>
              <p>
                {activeFieldId
                  ? `Browsing ${activeFieldId}. Jump to a stage or step through with Previous / Next.`
                  : "Select a field in the table to unlock its analysis stages."}
              </p>
            </div>
          </div>
          <StageNavigation
            variant="history"
            currentStage={previewStage}
            onNavigate={handleStageNavigate}
          />
          {activeFieldId && (
            <div className="history-stage-quick-links">
              {ANALYSIS_STAGES.map((stage) => {
                const accessible = canAccessAnalysisStage(stage.id, activeFieldId);
                const resultBadge = getStageResultBadge(stage.id);
                const isActive = previewStage === stage.id;

                return (
                  <button
                    key={stage.id}
                    type="button"
                    className={`history-stage-quick-link ${isActive ? "history-stage-quick-link--active" : ""} ${!accessible ? "history-stage-quick-link--locked" : ""}`}
                    disabled={!accessible}
                    onClick={() => handleQuickLink(stage.id, stage.path)}
                    title={
                      accessible
                        ? stage.description
                        : "Complete crop analysis first to unlock moisture stage"
                    }
                  >
                    {!accessible && <Lock size={12} />}
                    {stage.label}
                    {resultBadge && (
                      <span className="history-stage-quick-link-badge">{resultBadge}</span>
                    )}
                  </button>
                );
              })}
            </div>
          )}
        </div>
      )}
    </div>
  );
};

export default History;
