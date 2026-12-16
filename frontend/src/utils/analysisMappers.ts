/**
 * Display helpers for the crop and moisture analysis responses.
 * Missing values are shown as "—" or "Not available", never replaced with a made-up number.
 */

export const DASH = "—";

export function fmtNum(value: unknown, digits = 2, unit = ""): string {
  if (value === null || value === undefined || typeof value !== "number" || Number.isNaN(value)) return DASH;
  return `${value.toFixed(digits)}${unit}`;
}

export function fmtPct(fraction: unknown, digits = 0): string {
  if (typeof fraction !== "number" || Number.isNaN(fraction)) return DASH;
  return `${(fraction * 100).toFixed(digits)}%`;
}

/** An estimated probability: never shown as a certain 100% or an impossible 0%. */
export function fmtProb(p: unknown): string {
  if (typeof p !== "number" || Number.isNaN(p)) return DASH;
  if (p > 0.99 && p < 1) return ">99%";
  if (p > 0 && p < 0.01) return "<1%";
  return `${Math.round(p * 100)}%`;
}

export function fmtDate(iso?: string | null): string {
  if (!iso) return DASH;
  const d = new Date(`${iso.slice(0, 10)}T00:00:00`);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}

export function fmtDateTime(iso?: string | null): string {
  if (!iso) return DASH;
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}

export function cropDisplayName(crop?: string | null): string {
  if (!crop) return DASH;
  if (crop === "Paddy") return "Paddy (rice)";
  return crop;
}

export const CROP_BASIS_LABELS: Record<string, string> = {
  farmer_confirmed: "Confirmed by you",
  satellite_and_statistics: "Satellite signs + district statistics",
  district_statistics: "District statistics only",
};

export const SOWING_BASIS_LABELS: Record<string, string> = {
  farmer: "your date",
  satellite_estimate: "estimated from satellite green-up, about ±10 days",
};

export const DECIDED_BY_LABELS: Record<string, string> = {
  root_zone: "Soil water balance since your last irrigation (FAO-56)",
  satellite: "Satellite comparison with this field's past years",
};

export const IRRIGATION_METHOD_LABELS: Record<string, string> = {
  flood: "Flood / basin",
  sprinkler: "Sprinkler",
  drip: "Drip",
};

/** Crops the farmer can confirm (must match backend CONFIRMABLE_CROPS). */
export const CONFIRMABLE_CROPS = ["Wheat", "Paddy", "Cotton", "Maize", "Sugarcane", "Mustard", "Potato", "Other"];

export interface FarmInfo {
  confirmed_crop?: string | null;
  sowing_date?: string | null;
  irrigation_method?: string | null;
  last_irrigation_date?: string | null;
  farm_info_updated_at?: string | null;
}

/** NDVI chart rows: clean points, outliers (shown grey, not used) and the smoothed curve. */
export function ndviChartRows(timeSeries: any[] = []) {
  return timeSeries.map((row) => ({
    date: row.date,
    ndvi: row.outlier ? null : row.NDVI ?? null,
    outlier: row.outlier ? row.NDVI ?? null : null,
    smoothed: row.smoothed_ndvi ?? null,
    outlierReason: row.outlier_reason ?? null,
  }));
}
