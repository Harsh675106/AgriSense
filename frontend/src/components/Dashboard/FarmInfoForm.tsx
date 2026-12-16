import React, { useEffect, useState } from "react";
import { Check, Loader2, Pencil } from "lucide-react";
import ApiService from "../../services/api";
import { useFieldContext } from "../../layouts/DashboardLayout";
import {
  CONFIRMABLE_CROPS,
  IRRIGATION_METHOD_LABELS,
  cropDisplayName,
} from "../../utils/analysisMappers";

interface FarmInfoFormProps {
  /** Which details to ask for. */
  section: "crop" | "irrigation";
  /** Satellite / statistics suggestion, offered as the starting value. */
  suggestedCrop?: string | null;
  suggestedSowingDate?: string | null;
  /** Start open (e.g. when the crop still needs confirming). */
  initiallyOpen?: boolean;
  title?: string;
}

const isoToday = () => {
  const d = new Date();
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
};
const isoDaysAgo = (days: number) => {
  const d = new Date(Date.now() - days * 86400000);
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
};

/**
 * Lets the farmer confirm the crop and sowing date, or enter the irrigation method and last
 * irrigation date. Saving updates the field; the analysis pages then re-run with the new details.
 */
const FarmInfoForm: React.FC<FarmInfoFormProps> = ({ section, suggestedCrop, suggestedSowingDate, initiallyOpen, title }) => {
  const { selectedFieldData, setSelectedFieldData } = useFieldContext();
  const field = selectedFieldData || {};
  const [open, setOpen] = useState(Boolean(initiallyOpen));
  const [crop, setCrop] = useState<string>("");
  const [sowing, setSowing] = useState<string>("");
  const [method, setMethod] = useState<string>("");
  const [lastIrrigation, setLastIrrigation] = useState<string>("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    // Start from the suggestion when nothing is confirmed yet, so confirming takes one date and one tap
    setCrop(field.confirmed_crop || (suggestedCrop && CONFIRMABLE_CROPS.includes(suggestedCrop) ? suggestedCrop : ""));
    setSowing(field.sowing_date || "");
    setMethod(field.irrigation_method || "");
    setLastIrrigation(field.last_irrigation_date || "");
  }, [field.confirmed_crop, field.sowing_date, field.irrigation_method, field.last_irrigation_date, suggestedCrop]);

  if (!field.field_id) return null;

  const isPaddy = (crop || suggestedCrop) === "Paddy";
  const saved =
    section === "crop"
      ? field.confirmed_crop
        ? `${cropDisplayName(field.confirmed_crop)}${field.sowing_date ? `, ${isPaddy ? "transplanted" : "sown"} ${field.sowing_date}` : ""}`
        : null
      : field.last_irrigation_date || field.irrigation_method
        ? `${field.irrigation_method ? IRRIGATION_METHOD_LABELS[field.irrigation_method] : "Method not set"}${field.last_irrigation_date ? `, last irrigated ${field.last_irrigation_date}` : ""}`
        : null;

  const handleSave = async (event: React.FormEvent) => {
    event.preventDefault();
    setSaving(true);
    setError(null);
    try {
      const payload =
        section === "crop"
          ? { confirmed_crop: crop || null, sowing_date: sowing || null }
          : { irrigation_method: (method || null) as any, last_irrigation_date: lastIrrigation || null };
      const updated = await ApiService.updateFarmInfo(field.field_id, payload);
      setSelectedFieldData({ ...field, ...updated });
      setOpen(false);
    } catch (err: any) {
      setError(err?.message || "Could not save the details.");
    } finally {
      setSaving(false);
    }
  };

  if (!open) {
    return (
      <div className="farm-info-summary">
        <div>
          <span className="farm-info-label">{title || (section === "crop" ? "Your crop" : "Your irrigation")}</span>
          <strong>{saved || "Not entered"}</strong>
        </div>
        <button type="button" className="btn btn-secondary btn-sm" onClick={() => setOpen(true)}>
          <Pencil size={14} />
          <span>{saved ? "Change" : section === "crop" ? "Confirm crop" : "Enter irrigation"}</span>
        </button>
      </div>
    );
  }

  return (
    <form className="farm-info-form" onSubmit={handleSave}>
      <span className="farm-info-label">{title || (section === "crop" ? "Confirm your crop" : "Your irrigation")}</span>
      {section === "crop" ? (
        <>
          <label>
            <span>Crop</span>
            <select value={crop} onChange={(e) => setCrop(e.target.value)}>
              <option value="">Not confirmed</option>
              {CONFIRMABLE_CROPS.map((c) => (
                <option key={c} value={c}>
                  {cropDisplayName(c)}
                  {c === suggestedCrop ? " (suggested)" : ""}
                </option>
              ))}
            </select>
          </label>
          <label>
            <span>{isPaddy ? "Transplanting date" : "Sowing date"}</span>
            <input type="date" value={sowing} min={isoDaysAgo(400)} max={isoToday()} onChange={(e) => setSowing(e.target.value)} />
            {!sowing && suggestedSowingDate && (
              <button type="button" className="farm-info-hint" onClick={() => setSowing(suggestedSowingDate)}>
                Use satellite estimate ({suggestedSowingDate})
              </button>
            )}
          </label>
        </>
      ) : (
        <>
          <label>
            <span>Irrigation method</span>
            <select value={method} onChange={(e) => setMethod(e.target.value)}>
              <option value="">Not set</option>
              {Object.entries(IRRIGATION_METHOD_LABELS).map(([key, label]) => (
                <option key={key} value={key}>{label}</option>
              ))}
            </select>
          </label>
          <label>
            <span>Last irrigation date</span>
            <input type="date" value={lastIrrigation} min={isoDaysAgo(400)} max={isoToday()} onChange={(e) => setLastIrrigation(e.target.value)} />
          </label>
        </>
      )}
      {error && <p className="farm-info-error">{error}</p>}
      <div className="farm-info-actions">
        <button type="submit" className="btn btn-primary btn-sm" disabled={saving}>
          {saving ? <Loader2 size={14} className="analysis-loading-spinner" /> : <Check size={14} />}
          <span>Save and update</span>
        </button>
        <button type="button" className="btn btn-secondary btn-sm" onClick={() => setOpen(false)} disabled={saving}>
          Cancel
        </button>
      </div>
    </form>
  );
};

export default FarmInfoForm;
