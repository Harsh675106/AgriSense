import React from "react";
import { AlertTriangle, CheckCircle2, Eye, History, Search } from "lucide-react";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import ApiService from "../../services/api";
import { cropDisplayName, fmtDate, fmtNum } from "../../utils/analysisMappers";
import { Chip, WhyDetails } from "./Visuals";
import type { Tone } from "./Visuals";
import { CHART, ChartLegend, ChartTooltip, DataTableDetails, SERIES, axisProps } from "./chartKit";

/* ------------------------------------------------------------------ certainty of a result */
/** One plain chip for how sure a result is: confirmed by the farmer, or a confidence level. */
export const CertaintyChip: React.FC<{ confirmed?: boolean; level?: string | null }> = ({ confirmed, level }) => {
  if (confirmed) return <Chip tone="info" icon={<CheckCircle2 size={12} />}>Confirmed by you</Chip>;
  if (level === "High") return <Chip tone="success">High confidence</Chip>;
  if (level === "Medium") return <Chip tone="brand">Medium confidence</Chip>;
  if (level === "Low") return <Chip tone="warning">Please confirm</Chip>;
  return null;
};

/* ------------------------------------------------------------------ field alerts */
const SEVERITY: Record<string, { tone: Tone; label: string }> = {
  high: { tone: "danger", label: "High" },
  medium: { tone: "warning", label: "Moderate" },
  moderate: { tone: "warning", label: "Moderate" },
  low: { tone: "neutral", label: "Low" },
};

export const AnomalyPanel: React.FC<{ data: any }> = ({ data }) => {
  if (!data || data.error) return null;
  const list: any[] = data.anomalies || [];
  return (
    <div className="info-card analysis-card">
      <div className="card-head">
        <span className="analysis-card-kicker"><Search size={13} /> Field alerts</span>
        {list.length > 0 && <Chip tone="warning">{list.length} alert{list.length === 1 ? "" : "s"}</Chip>}
      </div>
      {list.length === 0 ? (
        <div className="empty-visual empty-visual--compact">
          <CheckCircle2 size={20} />
          <div>
            <strong>No problems found</strong>
            <span>The crop is developing as expected{data.latest_image ? ` (field seen on ${fmtDate(data.latest_image)})` : ""}.</span>
          </div>
        </div>
      ) : (
        <ul className="anomaly-list">
          {list.map((a, i) => (
            <li key={i} className={`anomaly anomaly--${a.severity}`}>
              <div className="anomaly-head">
                <AlertTriangle size={15} />
                <strong>{a.title}</strong>
                <Chip tone={SEVERITY[a.severity]?.tone || "neutral"}>{SEVERITY[a.severity]?.label || a.severity}</Chip>
                {a.date && <span className="insight-sub">{fmtDate(a.date)}</span>}
              </div>
              <dl className="insight-facts">
                <div><dt>On your field</dt><dd>{a.observed}</dd></div>
                <div><dt>Normally</dt><dd>{a.expected}</dd></div>
                <div><dt>What to do</dt><dd>{a.next_action}</dd></div>
              </dl>
              {(a.possible_causes || []).length > 0 && (
                <WhyDetails title="Possible causes">
                  <ul>{a.possible_causes.map((c: string, j: number) => <li key={j}>{c}</li>)}</ul>
                </WhyDetails>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
};

/* ------------------------------------------------------------------ this season vs past years */
// This season in green; earlier seasons in grey with distinct dashes, named in the legend and the table.
const PAST_DASH = ["6 3", "2 3", "10 3 2 3", "1 4", "12 4"];

const greennessWords = (then?: number | null, now?: number | null) => {
  if (typeof then !== "number" || typeof now !== "number") return "";
  const d = then - now;
  if (d > 0.05) return "; at the same crop age it was greener than this season";
  if (d < -0.05) return "; at the same crop age it was less green than this season";
  return "; at the same crop age it was about as green as this season";
};

export const HistoryComparisonPanel: React.FC<{ fieldId?: string | null }> = ({ fieldId }) => {
  const [data, setData] = React.useState<any>(null);
  const [loading, setLoading] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  const load = async () => {
    if (!fieldId) return;
    setLoading(true);
    setError(null);
    try {
      setData(await ApiService.getHistoricalComparison(fieldId, 3));
    } catch (e: any) {
      setError(e?.message || "Could not load past seasons.");
    } finally {
      setLoading(false);
    }
  };

  const years: any[] = (data?.years || []).filter((y: any) => y.cycle?.curve?.length);
  const yearLabel = (y: any) => (y.cycle?.greenup_date ? `${y.cycle.greenup_date.slice(0, 4)} season` : `${y.years_back} year${y.years_back === 1 ? "" : "s"} ago`);
  const rows = React.useMemo(() => {
    if (!data?.current) return [];
    const byDay = new Map<number, any>();
    const put = (key: string, curve: any[]) =>
      curve.forEach((p) => {
        const r = byDay.get(p.days_since_greenup) || { day: p.days_since_greenup };
        r[key] = p.ndvi;
        byDay.set(p.days_since_greenup, r);
      });
    put("now", data.current.curve || []);
    years.forEach((y) => put(`y${y.years_back}`, y.cycle.curve));
    return Array.from(byDay.values()).sort((a, b) => a.day - b.day);
  }, [data]); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <div className="info-card analysis-card">
      <div className="card-head">
        <span className="analysis-card-kicker"><History size={13} /> This season vs past seasons</span>
      </div>
      {!data && (
        <>
          <p className="analysis-text">
            See how this crop is growing compared with the same season on this field in the last 3 years, at the same crop age.
            It takes about half a minute.
          </p>
          <button type="button" className="btn btn-secondary btn-sm" onClick={load} disabled={loading || !fieldId}>
            <Eye size={14} />
            <span>{loading ? "Loading past seasons..." : "Compare with past seasons"}</span>
          </button>
          {error && <p className="insight-warning"><AlertTriangle size={14} /> {error}</p>}
        </>
      )}
      {data && data.status !== "ok" && <p className="analysis-text">{data.text || "No past season to compare with."}</p>}
      {data?.status === "ok" && (
        <>
          <div style={{ width: "100%", height: 220 }}>
            <ResponsiveContainer>
              <LineChart data={rows} margin={{ top: 8, right: 12, bottom: 14, left: -12 }}>
                <CartesianGrid stroke={CHART.grid} vertical={false} />
                <XAxis dataKey="day" type="number" domain={["dataMin", "dataMax"]} {...axisProps}
                  label={{ value: "Days since the crop started", position: "insideBottom", offset: -8, fill: CHART.tick, fontSize: CHART.font }} />
                <YAxis domain={[0, 1]} {...axisProps} />
                <Tooltip content={<ChartTooltip labelFormat={(d: any) => `Day ${d} of the crop`} valueFormat={(v: any) => fmtNum(v, 2)} hideKeys={["day"]} />} />
                <Line dataKey="now" name="This season" stroke={SERIES.green} strokeWidth={2.5} dot={false} connectNulls isAnimationActive={false} />
                {years.map((y, i) => (
                  <Line key={y.years_back} dataKey={`y${y.years_back}`} name={yearLabel(y)} stroke={SERIES.grey} strokeWidth={2}
                    strokeDasharray={PAST_DASH[i % PAST_DASH.length]} dot={false} connectNulls isAnimationActive={false} />
                ))}
              </LineChart>
            </ResponsiveContainer>
          </div>
          <ChartLegend items={[{ label: "This season (crop greenness)", color: SERIES.green, kind: "line" },
            ...years.map((y) => ({ label: yearLabel(y), color: SERIES.grey, kind: "dash" as const }))]} />
          <ul className="insight-notes">
            {(data.comparisons || []).map((c: any) => (
              <li key={c.years_back}>
                {c.year_greenup?.slice(0, 4)} season: the crop started {c.greenup_shift_days === 0 ? "on the same date" : `${Math.abs(c.greenup_shift_days)} days ${c.greenup_shift_days > 0 ? "earlier" : "later"}`}
                {greennessWords(c.ndvi_same_age_then, c.ndvi_now)}
                {c.crop_then?.label ? ` · crop: ${cropDisplayName(c.crop_then.label)}` : ""}.
              </li>
            ))}
            {years.length === 0 && <li>No matching crop in the past seasons on this field.</li>}
          </ul>
          <DataTableDetails
            columns={[
              { key: "y", label: "Season", render: (y: any) => yearLabel(y) },
              { key: "g", label: "Crop started", render: (y: any) => fmtDate(y.cycle?.greenup_date) },
              { key: "p", label: "Peak greenness", render: (y: any) => fmtNum(y.cycle?.peak_ndvi, 2) },
              { key: "h", label: "Harvest", render: (y: any) => fmtDate(y.cycle?.harvest_date) },
            ]}
            rows={data.years || []}
          />
        </>
      )}
    </div>
  );
};
