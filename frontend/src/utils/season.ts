/**
 * Approximate Punjab cropping calendar, used for the season progress cards.
 * Dates are typical windows, not field-specific predictions.
 */
export type SeasonType = "Rabi" | "Kharif" | "Zaid";

export interface SeasonPhase {
  label: string;
  months: string;
}

export interface SeasonWindow {
  type: SeasonType;
  start: Date;
  end: Date;
  crops: string[];
  phases: SeasonPhase[];
  progress: number; // 0..1
  currentPhase: SeasonPhase;
  startLabel: string;
  endLabel: string;
}

const CALENDAR: Record<SeasonType, { start: [number, number]; end: [number, number]; crops: string[]; phases: SeasonPhase[] }> = {
  // [monthIndex, day]
  Rabi: {
    start: [9, 15],
    end: [3, 30],
    crops: ["Wheat", "Mustard", "Barley", "Gram"],
    phases: [
      { label: "Sowing", months: "Oct – Dec" },
      { label: "Growing", months: "Jan – Feb" },
      { label: "Harvest", months: "Mar – Apr" },
    ],
  },
  Kharif: {
    start: [5, 1],
    end: [10, 15],
    crops: ["Paddy", "Cotton", "Maize", "Sugarcane"],
    phases: [
      { label: "Sowing", months: "Jun – Jul" },
      { label: "Growing", months: "Aug – Sep" },
      { label: "Harvest", months: "Oct – Nov" },
    ],
  },
  Zaid: {
    start: [2, 15],
    end: [5, 15],
    crops: ["Moong", "Maize", "Vegetables"],
    phases: [
      { label: "Sowing", months: "Mar" },
      { label: "Growing", months: "Apr – May" },
      { label: "Harvest", months: "Jun" },
    ],
  },
};

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

// Same calendar as the backend (season_service.py): Kharif Jun-Oct, Rabi Nov-Mar, Apr-May "Rabi harvest / Zaid".
function inferType(text: string | undefined, today: Date): SeasonType {
  const t = (text || "").toLowerCase();
  if (t.includes("zaid") || t.includes("zayed")) return "Zaid";
  if (t.includes("rabi")) return "Rabi";
  if (t.includes("kharif")) return "Kharif";
  const m = today.getMonth();
  if (m >= 5 && m <= 9) return "Kharif";
  if (m === 3 || m === 4) return "Zaid";
  return "Rabi";
}

export function getSeasonWindow(seasonText?: string, today: Date = new Date()): SeasonWindow {
  const type = inferType(seasonText, today);
  const cal = CALENDAR[type];
  const y = today.getFullYear();

  let start = new Date(y, cal.start[0], cal.start[1]);
  let end = new Date(y, cal.end[0], cal.end[1]);
  if (end < start) {
    // Season crosses the new year (Rabi)
    if (today.getMonth() <= cal.end[0]) start = new Date(y - 1, cal.start[0], cal.start[1]);
    else end = new Date(y + 1, cal.end[0], cal.end[1]);
  }

  const span = end.getTime() - start.getTime();
  const progress = Math.min(1, Math.max(0, (today.getTime() - start.getTime()) / span));
  const currentPhase = cal.phases[Math.min(cal.phases.length - 1, Math.floor(progress * cal.phases.length))];

  return {
    type,
    start,
    end,
    crops: cal.crops,
    phases: cal.phases,
    progress,
    currentPhase,
    startLabel: MONTHS[start.getMonth()],
    endLabel: MONTHS[end.getMonth()],
  };
}
