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

export const IRRIGATION_METHOD_LABELS: Record<string, string> = {
  flood: "Flood / basin",
  sprinkler: "Sprinkler",
  drip: "Drip",
};

/** Crops the farmer can confirm (must match backend CONFIRMABLE_CROPS). */
export const CONFIRMABLE_CROPS = ["Wheat", "Paddy", "Cotton", "Maize", "Sugarcane", "Mustard", "Potato", "Other"];

