/** Show a forecast value, or "—" when the weather model did not provide it (never a made-up default). */
export const show = (value: unknown): string => {
  if (value === null || value === undefined || (typeof value === "number" && Number.isNaN(value))) return "—";
  return String(value);
};

export const isNum = (value: unknown): value is number => typeof value === "number" && !Number.isNaN(value);
