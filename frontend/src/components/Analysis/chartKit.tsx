import React from "react";

/**
 * Shared chart settings for the analysis pages.
 * Series colours are validated for colour-vision deficiency (green / blue pass every adjacent check);
 * text always uses the theme text colours, never a series colour.
 */
export const SERIES = {
  green: "#2f855a", // greenness, crop water use
  blue: "#2563eb", // leaf water, rain, soil water
  grey: "#9ca3af", // not used / context
} as const;

export const CHART = {
  grid: "#e3ece6",
  axis: "#c3d5ca",
  tick: "#6b827b",
  reference: "#36504a",
  surface: "#ffffff",
  font: 11,
} as const;

const DAY_MS = 86400000;

export const toTs = (iso: string) => Date.parse(`${iso.slice(0, 10)}T00:00:00Z`);
export const tsToIso = (ts: number) => new Date(ts).toISOString().slice(0, 10);
export const addDays = (iso: string, days: number) => tsToIso(toTs(iso) + days * DAY_MS);

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
export const fmtDayMonth = (ts: number) => {
  const d = new Date(ts);
  return `${d.getUTCDate()} ${MONTHS[d.getUTCMonth()]}`;
};
export const fmtMonth = (ts: number) => MONTHS[new Date(ts).getUTCMonth()];

/** Tick at the first of every month between two timestamps (a time axis, not one tick per image). */
export function monthTicks(min: number, max: number): number[] {
  const ticks: number[] = [];
  const d = new Date(min);
  let y = d.getUTCFullYear();
  let m = d.getUTCMonth() + 1;
  for (;;) {
    if (m > 11) { m = 0; y += 1; }
    const t = Date.UTC(y, m, 1);
    if (t > max) break;
    ticks.push(t);
    m += 1;
  }
  return ticks;
}

/** Weekly ticks for short windows (under ~10 weeks). */
export function weekTicks(min: number, max: number): number[] {
  const ticks: number[] = [];
  for (let t = min; t <= max; t += 7 * DAY_MS) ticks.push(t);
  return ticks;
}

export const axisProps = {
  fontSize: CHART.font,
  tickLine: false,
  tick: { fill: CHART.tick },
} as const;

interface TooltipRow {
  name?: string;
  value?: number | string | null;
  color?: string;
  dataKey?: string | number;
  payload?: any;
}

interface ChartTooltipProps {
  active?: boolean;
  payload?: TooltipRow[];
  label?: any;
  labelFormat?: (label: any) => string;
  valueFormat?: (value: number, row: TooltipRow) => string;
  /** Data keys left out of the tooltip; the time-axis key "ts" by default (scatter points report it). */
  hideKeys?: string[];
}

/** Values lead, names follow; series keyed by a short line in the series colour. */
export const ChartTooltip: React.FC<ChartTooltipProps> = ({ active, payload, label, labelFormat, valueFormat, hideKeys = ["ts"] }) => {
  if (!active || !payload?.length) return null;
  const rows = payload.filter(
    (r, i, all) => r.value !== null && r.value !== undefined && !hideKeys.includes(String(r.dataKey))
      && all.findIndex((o) => o.dataKey === r.dataKey) === i,
  );
  if (!rows.length) return null;
  return (
    <div className="viz-tooltip">
      <div className="viz-tooltip-label">{labelFormat ? labelFormat(label) : String(label ?? "")}</div>
      {rows.map((r) => (
        <div key={String(r.dataKey)} className="viz-tooltip-row">
          <i style={{ background: r.color }} />
          <strong>{typeof r.value === "number" ? (valueFormat ? valueFormat(r.value, r) : r.value.toFixed(2)) : r.value}</strong>
          <span>{r.name}</span>
        </div>
      ))}
    </div>
  );
};

/** Ring-marker for scatter points: the 2px surface ring keeps dots legible over lines. */
export const RingDot = (color: string, r = 4) => (props: any) => {
  const { cx, cy } = props;
  if (cx == null || cy == null || Number.isNaN(cx) || Number.isNaN(cy)) return <g />;
  return <circle cx={cx} cy={cy} r={r} fill={color} stroke={CHART.surface} strokeWidth={2} />;
};

interface LegendItem {
  label: string;
  color: string;
  kind?: "line" | "dot" | "bar" | "dash" | "band";
}

export const ChartLegend: React.FC<{ items: LegendItem[] }> = ({ items }) => (
  <div className="viz-legend">
    {items.map((item) => (
      <span key={item.label} className="viz-legend-item">
        <i className={`viz-legend-key viz-legend-key--${item.kind || "line"}`} style={{ ["--key" as any]: item.color }} />
        {item.label}
      </span>
    ))}
  </div>
);

interface Column<T> {
  key: string;
  label: string;
  render: (row: T) => React.ReactNode;
}

/** The table view behind a chart: every plotted value is readable without hovering. */
export function DataTableDetails<T>({ title = "Show data table", columns, rows }: { title?: string; columns: Column<T>[]; rows: T[] }) {
  if (!rows.length) return null;
  return (
    <details className="viz-table-details">
      <summary>{title}</summary>
      <div className="viz-table-scroll">
        <table className="analysis-table">
          <thead>
            <tr>{columns.map((c) => <th key={c.key}>{c.label}</th>)}</tr>
          </thead>
          <tbody>
            {rows.map((row, i) => (
              <tr key={i}>{columns.map((c) => <td key={c.key}>{c.render(row)}</td>)}</tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}
