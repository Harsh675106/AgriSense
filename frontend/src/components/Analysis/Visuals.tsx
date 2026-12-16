import React from "react";
import { ChevronDown, Droplet } from "lucide-react";
import { fmtProb } from "../../utils/analysisMappers";
import { STRESS_LEVEL_COLORS, STRESS_LEVELS } from "../../utils/mapClasses";
import "./Visuals.css";

const clamp01 = (v: number) => Math.max(0, Math.min(1, v));

export type Tone = "brand" | "info" | "warning" | "danger" | "neutral" | "success";

/* ------------------------------------------------------------------ stat tile */
interface StatTileProps {
  label: string;
  value: React.ReactNode;
  sub?: React.ReactNode;
  icon?: React.ReactNode;
  tone?: Tone;
  children?: React.ReactNode;
}

export const StatTile: React.FC<StatTileProps> = ({ label, value, sub, icon, tone = "brand", children }) => (
  <div className={`kpi-tile kpi-tile--${tone}`}>
    <div className="kpi-tile-head">
      {icon && <span className="kpi-tile-icon">{icon}</span>}
      <span className="kpi-tile-label">{label}</span>
    </div>
    <div className="kpi-tile-value">{value}</div>
    {children}
    {sub && <div className="kpi-tile-sub">{sub}</div>}
  </div>
);

/* ------------------------------------------------------------------ chip */
export const Chip: React.FC<{ tone?: Tone; icon?: React.ReactNode; children: React.ReactNode; title?: string }> = ({ tone = "neutral", icon, children, title }) => (
  <span className={`viz-chip viz-chip--${tone}`} title={title}>
    {icon}
    {children}
  </span>
);

/* ------------------------------------------------------------------ meter */
interface MeterProps {
  value: number | null | undefined;
  max?: number;
  color?: string;
  label: string;
  height?: number;
}

/** A single ratio against its whole; the track is a light step of the same green. */
export const Meter: React.FC<MeterProps> = ({ value, max = 1, color = "var(--viz-green)", label, height = 8 }) => {
  const known = typeof value === "number" && !Number.isNaN(value);
  const frac = known ? clamp01((value as number) / max) : 0;
  return (
    <div
      className={`viz-meter ${known ? "" : "is-empty"}`}
      style={{ height }}
      role="meter"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={max}
      aria-valuenow={known ? (value as number) : undefined}
    >
      {known && <span className="viz-meter-fill" style={{ width: `${frac * 100}%`, background: color }} />}
    </div>
  );
};

/* ------------------------------------------------------------------ probability list */
interface ProbItem {
  label: string;
  value: number;
}

/** Ranked horizontal bars, largest first: the estimate and its alternatives on one baseline. */
export const ProbabilityList: React.FC<{ items: ProbItem[]; caption?: string }> = ({ items, caption }) => {
  if (!items.length) return null;
  return (
    <div className="prob-list" role="list" aria-label={caption || "Crop probabilities"}>
      {items.map((item, i) => (
        <div key={item.label} className={`prob-row ${i === 0 ? "is-top" : ""}`} role="listitem">
          <span className="prob-name">{item.label}</span>
          <span className="prob-track">
            <span
              className="prob-fill"
              style={{ width: `${Math.max(item.value * 100, item.value > 0 ? 1.5 : 0)}%` }}
            />
          </span>
          <span className="prob-value">{fmtProb(item.value)}</span>
        </div>
      ))}
      {caption && <span className="viz-caption">{caption}</span>}
    </div>
  );
};

/* ------------------------------------------------------------------ stress level scale */
const SHORT_LEVEL: Record<string, string> = {
  "No Stress": "None",
  "Low Stress": "Low",
  "Moderate Stress": "Moderate",
  "High Stress": "High",
  "Severe Stress": "Severe",
};

/** The five stress levels in order, the current one raised and named. */
export const LevelScale: React.FC<{ level?: string | null; compact?: boolean }> = ({ level, compact }) => {
  const active = level ? STRESS_LEVELS.indexOf(level as any) : -1;
  return (
    <div className={`level-scale ${compact ? "is-compact" : ""}`} role="img" aria-label={active >= 0 ? `Water stress: ${level}` : "Water stress not assessed"}>
      <div className="level-scale-track">
        {STRESS_LEVELS.map((name, i) => (
          <span
            key={name}
            className={`level-scale-step ${i === active ? "is-active" : ""}`}
            style={{ ["--step" as any]: STRESS_LEVEL_COLORS[name] }}
            title={name}
          />
        ))}
      </div>
      {!compact && (
        <div className="level-scale-labels">
          {STRESS_LEVELS.map((name, i) => (
            <span key={name} className={i === active ? "is-active" : ""}>{SHORT_LEVEL[name]}</span>
          ))}
        </div>
      )}
    </div>
  );
};

/* ------------------------------------------------------------------ confidence */
const CONF_LEVELS = ["Low", "Medium", "High"];

export const ConfidenceSteps: React.FC<{ level?: string | null }> = ({ level }) => {
  const idx = level ? CONF_LEVELS.indexOf(level) : -1;
  if (idx < 0) return null;
  return (
    <div className={`confidence confidence--${level?.toLowerCase()}`} role="img" aria-label={`Confidence: ${level}`}>
      <span className="confidence-label">Confidence</span>
      <span className="confidence-steps">
        {CONF_LEVELS.map((name, i) => <i key={name} className={i <= idx ? "is-on" : ""} />)}
      </span>
      <strong>{level}</strong>
    </div>
  );
};

/* ------------------------------------------------------------------ stage timeline */
interface ScheduleStage {
  name: string;
  start_day: number;
  end_day: number;
  critical?: boolean;
}

interface Schedule {
  duration_days: number;
  stages: ScheduleStage[];
  fao_stages: ScheduleStage[];
  source?: string;
}

const FAO_SHORT: Record<string, string> = {
  Initial: "Initial",
  "Crop development": "Develop.",
  "Mid-season": "Mid-season",
  "Late season": "Late",
};

/**
 * Typical stage schedule from sowing to harvest. The marker sits at the crop's temperature-adjusted day
 * (`day`); its pill shows the calendar day (`dayLabel`) so it matches the other day counts on the page.
 */
export const StageTimeline: React.FC<{ schedule?: Schedule | null; day?: number | null; dayLabel?: number | null; startLabel?: string }> = ({ schedule, day, dayLabel, startLabel = "Sowing" }) => {
  if (!schedule?.stages?.length || !schedule.duration_days) return null;
  const total = schedule.duration_days;
  const today = typeof day === "number" ? day : null;
  const pos = today !== null ? clamp01(today / total) * 100 : null;
  const hasCritical = schedule.stages.some((s) => s.critical);
  return (
    <div className="stage-timeline">
      <div className="stage-timeline-bar" role="img" aria-label={`Typical crop schedule of ${total} days${today !== null ? `; today is about day ${Math.round(today)}` : ""}`}>
        {pos !== null && (
          <span className="stage-timeline-today" style={{ left: `${pos}%` }}>
            <span className="stage-timeline-today-pill">Day {Math.round(typeof dayLabel === "number" ? dayLabel : (today as number))}</span>
          </span>
        )}
        <div className="stage-timeline-track">
          {schedule.stages.map((s) => {
            const width = ((s.end_day - s.start_day) / total) * 100;
            const state = today === null ? "future" : today >= s.end_day ? "past" : today >= s.start_day ? "current" : "future";
            return (
              <span
                key={s.name}
                className={`stage-seg is-${state} ${s.critical ? "is-critical" : ""}`}
                style={{ width: `${width}%` }}
                title={`${s.name}: day ${s.start_day}–${s.end_day}${s.critical ? " · critical for water" : ""}`}
                tabIndex={0}
                aria-label={`${s.name}, day ${s.start_day} to ${s.end_day}${s.critical ? ", critical for water" : ""}`}
              >
                {s.critical && <Droplet size={9} className="stage-seg-drop" aria-hidden />}
              </span>
            );
          })}
        </div>
        <div className="stage-timeline-fao">
          {schedule.fao_stages.map((s) => {
            const width = ((s.end_day - s.start_day) / total) * 100;
            const active = today !== null && today >= s.start_day && (today < s.end_day || s === schedule.fao_stages[schedule.fao_stages.length - 1]);
            return (
              <span key={s.name} className={`fao-seg ${active ? "is-active" : ""}`} style={{ width: `${width}%` }} title={`FAO-56 ${s.name}: day ${s.start_day}–${s.end_day}`}>
                {width >= 14 ? FAO_SHORT[s.name] || s.name : ""}
              </span>
            );
          })}
        </div>
        <div className="stage-timeline-ends">
          <span>{startLabel}</span>
          <span>~{total} days</span>
        </div>
      </div>
      <div className="viz-legend">
        <span className="viz-legend-item"><i className="viz-legend-key viz-legend-key--bar" style={{ ["--key" as any]: "var(--viz-green-soft)" }} />Done</span>
        <span className="viz-legend-item"><i className="viz-legend-key viz-legend-key--bar" style={{ ["--key" as any]: "var(--viz-green)" }} />Now</span>
        <span className="viz-legend-item"><i className="viz-legend-key viz-legend-key--bar" style={{ ["--key" as any]: "var(--viz-track)" }} />Ahead</span>
        {hasCritical && <span className="viz-legend-item"><Droplet size={11} className="viz-legend-drop" />Critical for water</span>}
      </div>
    </div>
  );
};

/* ------------------------------------------------------------------ milestones */
interface Milestone {
  label: string;
  date?: string | null;
  state: "done" | "current" | "upcoming";
}

export const Milestones: React.FC<{ items: Milestone[] }> = ({ items }) => (
  <ol className="milestones">
    {items.map((m) => (
      <li key={m.label} className={`is-${m.state}`}>
        <span className="milestone-dot" />
        <span className="milestone-label">{m.label}</span>
        {m.date !== undefined && <span className="milestone-date">{m.date || "—"}</span>}
      </li>
    ))}
  </ol>
);

/* ------------------------------------------------------------------ segmented bar */
interface Part {
  label: string;
  value: number;
  color: string;
  ink?: string;
}

/** One whole split into parts (shares printed where they fit); a legend names the parts. */
export const SegmentedBar: React.FC<{ parts: Part[]; label: string }> = ({ parts, label }) => {
  const total = parts.reduce((s, p) => s + p.value, 0);
  if (!total) return null;
  const shown = parts.filter((p) => p.value > 0);
  return (
    <div className="seg-bar-wrap">
      <div className="seg-bar" role="img" aria-label={`${label}: ${shown.map((p) => `${p.label} ${Math.round((p.value / total) * 100)}%`).join(", ")}`}>
        {shown.map((p) => {
          const pct = (p.value / total) * 100;
          return (
            <span key={p.label} className="seg-bar-part" style={{ width: `${pct}%`, background: p.color, color: p.ink || "#ffffff" }} title={`${p.label}: ${Math.round(pct)}%`}>
              {pct >= 12 ? `${Math.round(pct)}%` : ""}
            </span>
          );
        })}
      </div>
      <div className="viz-legend">
        {parts.map((p) => {
          const pct = total ? (p.value / total) * 100 : 0;
          return (
            <span key={p.label} className={`viz-legend-item ${p.value ? "" : "is-zero"}`}>
              <i className="viz-legend-key viz-legend-key--bar" style={{ ["--key" as any]: p.color }} />
              {p.label}
              {p.value > 0 && pct < 12 ? ` ${Math.round(pct)}%` : ""}
            </span>
          );
        })}
      </div>
    </div>
  );
};

/* ------------------------------------------------------------------ indicator bullet */
interface Band {
  from: number;
  to: number;
  level: string;
}

interface IndicatorBarProps {
  value: number | null | undefined;
  min?: number;
  max?: number;
  bands: Band[];
  markerLabel?: string;
  leftLabel?: string;
  rightLabel?: string;
}

/** Value on its scale over light tints of the stress classes: where it sits, and how far from the next class. */
export const IndicatorBar: React.FC<IndicatorBarProps> = ({ value, min = 0, max = 100, bands, markerLabel, leftLabel, rightLabel }) => {
  const known = typeof value === "number" && !Number.isNaN(value);
  const span = max - min;
  const pos = known ? clamp01(((value as number) - min) / span) * 100 : null;
  const markerBand = known ? bands.find((b) => (value as number) >= b.from && (value as number) <= b.to) : undefined;
  return (
    <div className="ind-bar">
      <div className="ind-bar-track">
        {bands.map((b) => (
          <span
            key={`${b.from}-${b.to}`}
            className="ind-bar-band"
            style={{ left: `${((b.from - min) / span) * 100}%`, width: `${((b.to - b.from) / span) * 100}%`, ["--band" as any]: STRESS_LEVEL_COLORS[b.level] }}
            title={`${b.level}: ${b.from}–${b.to}`}
          />
        ))}
        {pos !== null && (
          <span className="ind-bar-marker" style={{ left: `${pos}%`, ["--marker" as any]: STRESS_LEVEL_COLORS[markerBand?.level || ""] || "var(--text)" }}>
            {markerLabel && <span className="ind-bar-marker-label">{markerLabel}</span>}
          </span>
        )}
      </div>
      {(leftLabel || rightLabel) && (
        <div className="ind-bar-ends">
          <span>{leftLabel}</span>
          <span>{rightLabel}</span>
        </div>
      )}
    </div>
  );
};

/* ------------------------------------------------------------------ soil water gauge */
interface SoilWaterGaugeProps {
  tawMm: number;
  rawMm: number;
  depletionMm: number;
}

/** Root zone as a tank: water left (blue) from wilting point to field capacity, with the refill point marked. */
export const SoilWaterGauge: React.FC<SoilWaterGaugeProps> = ({ tawMm, rawMm, depletionMm }) => {
  if (!tawMm) return null;
  const left = Math.max(0, tawMm - depletionMm);
  const fillPct = clamp01(left / tawMm) * 100;
  const refillPct = clamp01((tawMm - rawMm) / tawMm) * 100;
  const belowRefill = left < tawMm - rawMm;
  return (
    <div className="soil-gauge">
      <div className="soil-gauge-head">
        <strong>{Math.round(left)} mm</strong>
        <span>of {Math.round(tawMm)} mm the roots can reach</span>
      </div>
      <div className="soil-gauge-track" role="meter" aria-label="Water left in the root zone" aria-valuemin={0} aria-valuemax={tawMm} aria-valuenow={left}>
        <span className={`soil-gauge-fill ${belowRefill ? "is-low" : ""}`} style={{ width: `${fillPct}%` }} />
        <span className="soil-gauge-refill" style={{ left: `${refillPct}%` }}>
          <span>Refill point</span>
        </span>
      </div>
      <div className="ind-bar-ends">
        <span>Wilting point</span>
        <span>Field capacity</span>
      </div>
    </div>
  );
};

/* ------------------------------------------------------------------ compare bars */
interface CompareRow {
  label: string;
  value: number | null | undefined;
  display: string;
  color: string;
}

/** Two or three magnitudes on one shared scale from zero (e.g. this season vs the normal). */
export const CompareBars: React.FC<{ rows: CompareRow[]; label: string }> = ({ rows, label }) => {
  const max = Math.max(...rows.map((r) => (typeof r.value === "number" ? r.value : 0)), 0);
  if (!max) return null;
  return (
    <div className="compare-bars" role="list" aria-label={label}>
      {rows.map((r) => (
        <div key={r.label} className="compare-row" role="listitem">
          <span className="compare-name">{r.label}</span>
          <span className="compare-track">
            {typeof r.value === "number" && (
              <span className="compare-fill" style={{ width: `${(r.value / max) * 100}%`, background: r.color }} />
            )}
          </span>
          <span className="compare-value">{r.display}</span>
        </div>
      ))}
    </div>
  );
};

/* ------------------------------------------------------------------ index scale */
/** A normalised index (−1 to +1) with zero marked, so negative and positive read correctly. */
export const IndexScale: React.FC<{ value: number | null | undefined; label: string }> = ({ value, label }) => {
  const known = typeof value === "number" && !Number.isNaN(value);
  const pos = known ? clamp01(((value as number) + 1) / 2) * 100 : null;
  return (
    <div className="index-scale-wrap">
      <div className="index-scale" role="img" aria-label={known ? `${label} ${(value as number).toFixed(2)} on a scale from −1 to +1` : `${label} not available`}>
        <span className="index-scale-zero" />
        {pos !== null && <span className="index-scale-marker" style={{ left: `${pos}%` }} />}
      </div>
      <div className="index-scale-ends">
        <span>−1</span>
        <span>0</span>
        <span>+1</span>
      </div>
    </div>
  );
};

/* ------------------------------------------------------------------ why / details */
/* ------------------------------------------------------------------ first irrigation by sowing date (mini Gantt) */
export interface SowingWindowRow {
  sown_from: string;
  sown_to: string;
  first_irrigation_from: string;
  first_irrigation_to: string;
  state: "due_now" | "upcoming" | "passed";
}

const dayTs = (iso: string) => Date.parse(`${iso.slice(0, 10)}T00:00:00Z`);
const shortDate = (iso: string) => {
  const d = new Date(dayTs(iso));
  return `${d.getUTCDate()} ${d.toLocaleDateString("en-GB", { month: "short", timeZone: "UTC" })}`;
};
const dateRange = (from: string, to: string) => {
  const a = new Date(dayTs(from));
  const b = new Date(dayTs(to));
  return a.getUTCMonth() === b.getUTCMonth() && from !== to
    ? `${a.getUTCDate()}–${shortDate(to)}`
    : from === to ? shortDate(from) : `${shortDate(from)} – ${shortDate(to)}`;
};
const PLAN_STATE: Record<SowingWindowRow["state"], { label: string; tone: Tone }> = {
  due_now: { label: "Due now", tone: "warning" },
  upcoming: { label: "Upcoming", tone: "info" },
  passed: { label: "Window passed", tone: "neutral" },
};

/** For each week of possible sowing dates, the window for the first irrigation on one date axis, with today marked. */
export const SowingWindowPlan: React.FC<{ rows: SowingWindowRow[]; today: string; sowWord?: string }> = ({ rows, today, sowWord = "Sown" }) => {
  if (!rows.length) return null;
  const lo = Math.min(...rows.map((r) => dayTs(r.first_irrigation_from)), dayTs(today));
  const hi = Math.max(...rows.map((r) => dayTs(r.first_irrigation_to)), dayTs(today));
  const span = Math.max(1, hi - lo);
  const pos = (iso: string) => ((dayTs(iso) - lo) / span) * 100;
  const todayPos = pos(today);
  return (
    <div className="sow-plan" role="table" aria-label="First irrigation window for each sowing week">
      <div className="sow-plan-row sow-plan-row--axis" role="row" aria-hidden="true">
        <span className="sow-plan-label" />
        <div className="sow-plan-track sow-plan-track--axis">
          <span style={{ left: 0 }}>{shortDate(new Date(lo).toISOString())}</span>
          <span className="sow-plan-axis-today" style={{ left: `${todayPos}%` }}>Today</span>
          <span style={{ right: 0 }}>{shortDate(new Date(hi).toISOString())}</span>
        </div>
        <span className="sow-plan-when" />
      </div>
      {rows.map((r) => {
        const st = PLAN_STATE[r.state];
        const left = pos(r.first_irrigation_from);
        const width = Math.max(2, pos(r.first_irrigation_to) - left);
        return (
          <div key={r.sown_from} className={`sow-plan-row is-${r.state}`} role="row">
            <span className="sow-plan-label" role="rowheader">{sowWord} {dateRange(r.sown_from, r.sown_to)}</span>
            <div className="sow-plan-track" role="cell" aria-label={`First irrigation ${dateRange(r.first_irrigation_from, r.first_irrigation_to)}`}>
              <span className="sow-plan-today" style={{ left: `${todayPos}%` }} />
              <span
                className="sow-plan-bar"
                style={{ left: `${left}%`, width: `${width}%` }}
                title={`${sowWord} ${dateRange(r.sown_from, r.sown_to)}: first irrigation ${dateRange(r.first_irrigation_from, r.first_irrigation_to)}`}
              />
            </div>
            <span className="sow-plan-when" role="cell">
              <strong>{dateRange(r.first_irrigation_from, r.first_irrigation_to)}</strong>
              <Chip tone={st.tone} icon={r.state === "due_now" ? <Droplet size={11} /> : undefined}>{st.label}</Chip>
            </span>
          </div>
        );
      })}
    </div>
  );
};

export const WhyDetails: React.FC<{ title?: string; children: React.ReactNode; defaultOpen?: boolean }> = ({ title = "How we know", children, defaultOpen }) => (
  <details className="why-details" open={defaultOpen}>
    <summary>
      <span>{title}</span>
      <ChevronDown size={14} />
    </summary>
    <div className="why-details-body">{children}</div>
  </details>
);
