/** Colours for the map overlays and stress levels. The class names match the backend exactly. */

export const NO_DATA_COLOR = "#9ca3af";

// Canopy map (latest clear Sentinel-2 image): backend property `class`
export const CANOPY_COLORS: Record<string, string> = {
  "Dense canopy": "#15803d",
  "Sparse canopy": "#a3e635",
  "Bare soil": "#a16207",
  Water: "#2563eb",
  "Other / unclassified": "#6d28d9",
};
// Pixels removed by the cloud masks: drawn on the map, never counted in the class shares.
export const MASKED_LABEL = "Not visible (cloud or shadow)";
export const MASKED_COLOR = "#e5e7eb";

// Within-field leaf water compared with the field's own median: backend property `relative_class`
export const RELATIVE_MOISTURE_COLORS: Record<string, string> = {
  "Drier than field average": "#ea580c",
  "Similar to field average": "#f5f5f4",
  "Wetter than field average": "#0284c7",
  "Little or no canopy": "#78716c",
};

// No stress in the theme green; Low to Severe on one warm hue that darkens with severity
// (validated as an ordinal ramp: monotone lightness, one hue). Always shown with the level name.
export const STRESS_LEVELS = ["No Stress", "Low Stress", "Moderate Stress", "High Stress", "Severe Stress"] as const;
export const STRESS_LEVEL_COLORS: Record<string, string> = {
  "No Stress": "#2f855a",
  "Low Stress": "#f08c4a",
  "Moderate Stress": "#d9602c",
  "High Stress": "#b23c1f",
  "Severe Stress": "#7e1f17",
};

export const canopyColor = (cls?: string | null) =>
  cls === MASKED_LABEL ? MASKED_COLOR : (cls && CANOPY_COLORS[cls]) || NO_DATA_COLOR;
export const relativeMoistureColor = (cls?: string | null) => (cls && RELATIVE_MOISTURE_COLORS[cls]) || NO_DATA_COLOR;

export type OverlayMode = "canopy" | "moisture";

export const featureColor = (mode: OverlayMode, properties: any) =>
  mode === "canopy" ? canopyColor(properties?.class) : relativeMoistureColor(properties?.relative_class);
