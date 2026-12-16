import React from "react";
import {
  Area,
  Bar,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceArea,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  AlertTriangle,
  CalendarClock,
  CalendarDays,
  CheckCircle2,
  CloudRain,
  Droplet,
  Droplets,
  Gauge,
  Info,
  RefreshCw,
  Satellite,
  Sprout,
  Waves,
} from "lucide-react";
import { useFieldContext } from "../../layouts/DashboardLayout";
import ResultMap from "../../components/Dashboard/ResultMap";
import FarmInfoForm from "../../components/Dashboard/FarmInfoForm";
import {
  Chip,
  CompareBars,
  ConfidenceSteps,
  IndexScale,
  IndicatorBar,
  LevelScale,
  Meter,
  SoilWaterGauge,
  SowingWindowPlan,
  StatTile,
  WhyDetails,
} from "../../components/Analysis/Visuals";
import type { Tone } from "../../components/Analysis/Visuals";
import {
  CHART,
  ChartLegend,
  ChartTooltip,
  DataTableDetails,
  SERIES,
  addDays,
  axisProps,
  fmtDayMonth,
  fmtMonth,
  monthTicks,
  toTs,
  tsToIso,
  weekTicks,
} from "../../components/Analysis/chartKit";
import {
  CROP_BASIS_LABELS,
  DASH,
  DECIDED_BY_LABELS,
  cropDisplayName,
  fmtDate,
  fmtDateTime,
  fmtNum,
  fmtProb,
} from "../../utils/analysisMappers";
import { STRESS_LEVEL_COLORS, STRESS_LEVELS } from "../../utils/mapClasses";
import "../Dashboard.css";
import "../Analysis.css";

interface MoistureStressProps {
  result: any;
  cachedAt?: string | null;
  onRerun: () => void;
}

const STATUS_VIEW: Record<string, { label: string; tone: Tone }> = {
  irrigate_now: { label: "Irrigate now", tone: "danger" },
  irrigate_soon: { label: "Irrigation due soon", tone: "warning" },
  not_needed: { label: "Not needed this week", tone: "success" },
  water_use_only: { label: "Water use only", tone: "info" },
  paddy_ponding: { label: "Paddy water management", tone: "info" },
  sowing_period: { label: "Sowing time", tone: "info" },
  no_crop: { label: "No crop", tone: "neutral" },
  not_available: { label: "Not available", tone: "neutral" },
};

const LEVEL_TONE: Tone[] = ["success", "warning", "warning", "danger", "danger"];

/* Class boundaries of each indicator, as used by the backend (US Drought Monitor percentiles; Kogan indices). */
const PERCENTILE_BANDS = [
  { from: 0, to: 5, level: "Severe Stress" },
  { from: 5, to: 10, level: "High Stress" },
  { from: 10, to: 20, level: "Moderate Stress" },
  { from: 20, to: 30, level: "Low Stress" },
  { from: 30, to: 100, level: "No Stress" },
];
const KOGAN_BANDS = [
  { from: 0, to: 10, level: "Severe Stress" },
  { from: 10, to: 20, level: "High Stress" },
  { from: 20, to: 30, level: "Moderate Stress" },
  { from: 30, to: 40, level: "Low Stress" },
  { from: 40, to: 100, level: "No Stress" },
];
/** Root zone: % of available water used; classes follow the stress coefficient Ks (1, 0.75, 0.5, 0.25). */
function rootZoneBands(rawMm?: number, tawMm?: number) {
  if (!rawMm || !tawMm) return null;
  const raw = Math.min(100, (rawMm / tawMm) * 100);
  const at = (ks: number) => 100 - ks * (100 - raw);
  return [
    { from: 0, to: raw, level: "No Stress" },
    { from: raw, to: at(0.75), level: "Low Stress" },
    { from: at(0.75), to: at(0.5), level: "Moderate Stress" },
    { from: at(0.5), to: at(0.25), level: "High Stress" },
    { from: at(0.25), to: 100, level: "Severe Stress" },
  ];
}

const shortDay = (iso: string) => {
  const d = new Date(`${iso}T00:00:00Z`);
  return `${d.toLocaleDateString("en-GB", { weekday: "short", timeZone: "UTC" })} ${d.getUTCDate()}`;
};

/* ------------------------------------------------------------------ irrigation */
const IrrigationSection: React.FC<{ irrigation: any }> = ({ irrigation }) => {
  if (!irrigation) return null;
  const rec = irrigation.recommendation;
  const water = irrigation.water_use || {};
  const soil = irrigation.soil;
  const balance = irrigation.water_balance;
  const daily: any[] = irrigation.daily || [];
  const next7 = daily.filter((d) => d.forecast).slice(0, 7);
  const missing: string[] = irrigation.inputs_missing || [];
  const sowingTime = irrigation.status === "sowing_period";
  const needsCrop = missing.some((m) => m.includes("crop")) && !sowingTime;
  const plan: any[] = irrigation.first_irrigation_by_sowing_date || [];
  const firstIrr = irrigation.first_irrigation;
  // Without the last irrigation date the advice is "water use only", unless the young crop's first irrigation is the news
  const view =
    firstIrr && irrigation.status === "water_use_only"
      ? firstIrr.state === "due_now"
        ? { label: "First irrigation due", tone: "warning" as Tone }
        : { label: "First irrigation coming", tone: "info" as Tone }
      : STATUS_VIEW[irrigation.status] || { label: irrigation.status, tone: "neutral" as Tone };
  const preSowing = irrigation.pre_sowing;
  const todayIso = next7[0]?.date || new Date().toISOString().slice(0, 10);
  const balanceRows = balance
    ? daily
        .filter((d) => typeof d.depletion_mm === "number" && typeof d.taw_mm === "number")
        .map((d) => ({
          date: d.date,
          label: shortDay(d.date),
          left: Math.max(0, d.taw_mm - d.depletion_mm),
          refill: d.taw_mm - d.raw_mm,
          forecast: Boolean(d.forecast),
        }))
    : [];
  const firstForecast = balanceRows.find((r) => r.forecast);
  const tawRows = daily.filter((d) => typeof d.taw_mm === "number");
  const rootsGrew = tawRows.length > 1 && tawRows[tawRows.length - 1].taw_mm > tawRows[0].taw_mm * 1.2;
  const lastRow = balanceRows[balanceRows.length - 1];
  const useRows = next7.map((d) => ({
    date: d.date,
    label: shortDay(d.date),
    use: d.etc_mm,
    rain: d.rain_mm,
    chance: d.rain_probability_pct,
  }));
  const recInView = rec && useRows.some((r) => r.date === rec.date) ? shortDay(rec.date) : null;

  const BannerIcon = view.tone === "success" ? CheckCircle2 : view.tone === "danger" || view.tone === "warning" ? AlertTriangle : Info;

  return (
    <section className="irrigation-section">
      <div className="irrigation-head">
        <h3 className="chart-title">
          <Droplets size={18} /> Irrigation advice
        </h3>
        <div className="irrigation-head-chips">
          {irrigation.crop && (
            <Chip tone={irrigation.crop_basis === "farmer_confirmed" ? "info" : "warning"} icon={<Sprout size={12} />}>
              {sowingTime ? "Expected: " : ""}{cropDisplayName(irrigation.crop)}
              {sowingTime && typeof irrigation.crop_probability === "number" ? ` ${fmtProb(irrigation.crop_probability)}` : ""}
              {" · "}{CROP_BASIS_LABELS[irrigation.crop_basis] || irrigation.crop_basis || "basis unknown"}
            </Chip>
          )}
          {irrigation.irrigation_method && <Chip tone="neutral">{irrigation.irrigation_method}</Chip>}
        </div>
      </div>

      <div className={`action-banner action-banner--${view.tone}`}>
        <span className="action-banner-icon"><BannerIcon size={20} /></span>
        <div>
          <span className="action-banner-kicker">{view.label}</span>
          <p className="action-banner-text">{irrigation.headline}</p>
        </div>
      </div>

      {irrigation.assumption && (
        <div className="analysis-callout">
          <Info size={15} />
          <span>{irrigation.assumption}</span>
        </div>
      )}

      {rec && (
        <div className="rec-tiles">
          <div className="rec-tile">
            <span><CalendarDays size={14} /> When</span>
            <strong>{rec.in_days === 0 ? "Today" : `In ${rec.in_days} day${rec.in_days === 1 ? "" : "s"}`}</strong>
            <small>{fmtDate(rec.date)}</small>
          </div>
          <div className="rec-tile">
            <span><Droplet size={14} /> Soil needs (net)</span>
            <strong>{rec.net_mm != null ? `${rec.net_mm} mm` : DASH}</strong>
            <small>to refill the root zone</small>
          </div>
          {rec.gross_mm != null ? (
            <div className="rec-tile rec-tile--accent">
              <span><Waves size={14} /> Apply ({rec.method?.toLowerCase()})</span>
              <strong>{rec.gross_mm} mm</strong>
              <small>
                {Math.round(rec.efficiency * 100)}% efficient
                {rec.litres != null ? ` · ≈ ${Math.round(rec.litres).toLocaleString("en-IN")} litres` : ""}
              </small>
            </div>
          ) : rec.by_method?.length ? (
            <div className="rec-tile rec-tile--wide">
              <span><Waves size={14} /> Apply, by method</span>
              <CompareBars
                label="Water to apply by irrigation method"
                rows={rec.by_method.map((m: any) => ({ label: m.method, value: m.gross_mm, display: `${m.gross_mm} mm`, color: SERIES.blue }))}
              />
              <small>Enter your method below for one number.</small>
            </div>
          ) : null}
        </div>
      )}

      {firstIrr && !rec && (
        <div className="rec-tiles">
          <div className={`rec-tile${firstIrr.state === "due_now" ? " rec-tile--accent" : ""}`}>
            <span><CalendarDays size={14} /> First irrigation</span>
            <strong>{firstIrr.state === "due_now" ? "Due now" : `From ${fmtDate(firstIrr.from)}`}</strong>
            <small>{fmtDate(firstIrr.from)} – {fmtDate(firstIrr.to)} · crown root initiation</small>
          </div>
        </div>
      )}

      {plan.length > 0 && (
        <div className="irrigation-panel irrigation-panel--plan">
          <div className="card-head">
            <span className="mini-heading"><CalendarDays size={13} /> If you have sown {cropDisplayName(irrigation.crop).toLowerCase()}: first irrigation by sowing date</span>
            {plan.some((r) => r.state === "due_now") && <Chip tone="warning">Some sowing dates: due now</Chip>}
          </div>
          <SowingWindowPlan rows={plan} today={todayIso} />
          <p className="viz-caption">Crown root initiation, 18–25 days after sowing (PAU). Find your sowing week; cool weather can delay it by a few days.</p>
        </div>
      )}

      {sowingTime && (
        <div className="sowing-actions">
          <FarmInfoForm
            section="crop"
            suggestedCrop={irrigation.crop}
            initiallyOpen
            title="Already sown? Tell us the crop and date for an exact schedule"
          />
          {preSowing && (
            <div className="rec-tile rec-tile--wide">
              <span><Waves size={14} /> Not sown yet? Pre-sowing irrigation (rauni)</span>
              <strong>up to {preSowing.net_mm} mm net</strong>
              {preSowing.gross_mm != null ? (
                <small>
                  {preSowing.gross_mm} mm by {String(preSowing.method || "").toLowerCase()}
                  {preSowing.litres != null ? ` · ≈ ${Math.round(preSowing.litres).toLocaleString("en-IN")} litres` : ""}
                </small>
              ) : preSowing.by_method?.length ? (
                <CompareBars
                  label="Pre-sowing irrigation to apply by method"
                  rows={preSowing.by_method.map((m: any) => ({ label: m.method, value: m.gross_mm, display: `${m.gross_mm} mm`, color: SERIES.blue }))}
                />
              ) : null}
              <small>Only if the topsoil is too dry to sow · refills the top {Math.round(preSowing.depth_m * 100)} cm of this {String(preSowing.texture || "soil").toLowerCase()}</small>
            </div>
          )}
        </div>
      )}

      {needsCrop && (
        <div className="analysis-callout">
          <Info size={15} />
          <span>Confirm the crop and sowing date on the Crop page to get a soil water balance and an irrigation date.</span>
        </div>
      )}

      <div className="irrigation-visuals">
        {balance && soil && (
          <div className="irrigation-panel">
            <span className="mini-heading"><Gauge size={13} /> Root-zone water now</span>
            <SoilWaterGauge tawMm={balance.taw_mm} rawMm={balance.raw_mm} depletionMm={balance.depletion_mm} />
            <p className="viz-caption">
              {soil.texture || "Soil"}, roots to {fmtNum(soil.root_depth_m, 2, " m")} · as of {fmtDate(balance.as_of)}
            </p>
          </div>
        )}

        {balanceRows.length > 1 && (
          <div className="irrigation-panel irrigation-panel--chart">
            <span className="mini-heading"><Droplets size={13} /> Water left in the root zone</span>
            <ChartLegend
              items={[
                { label: "Water left (mm)", color: SERIES.blue, kind: "line" },
                { label: "Refill point", color: CHART.reference, kind: "dash" },
                ...(firstForecast ? [{ label: "Forecast", color: SERIES.grey, kind: "band" as const }] : []),
              ]}
            />
            <div className="chart-wrapper chart-wrapper--short">
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart data={balanceRows} margin={{ top: 16, right: 8, bottom: 0, left: -12 }}>
                  <CartesianGrid stroke={CHART.grid} vertical={false} />
                  {firstForecast && lastRow && (
                    <ReferenceArea x1={firstForecast.label} x2={lastRow.label} fill={SERIES.grey} fillOpacity={0.1} stroke="none" />
                  )}
                  <XAxis dataKey="label" axisLine={{ stroke: CHART.axis }} interval="preserveStartEnd" minTickGap={18} {...axisProps} />
                  <YAxis axisLine={false} width={40} domain={[0, "auto"]} tickFormatter={(v: number) => v.toFixed(0)} {...axisProps} />
                  <Tooltip
                    cursor={{ stroke: CHART.axis }}
                    content={<ChartTooltip labelFormat={(l) => String(l)} valueFormat={(v) => `${v.toFixed(0)} mm`} />}
                  />
                  <Area type="monotone" dataKey="left" name="Water left" stroke={SERIES.blue} strokeWidth={2} fill={SERIES.blue} fillOpacity={0.1} dot={false} isAnimationActive={false} />
                  <Line type="stepAfter" dataKey="refill" name="Refill point" stroke={CHART.reference} strokeWidth={1.5} strokeDasharray="5 4" dot={false} isAnimationActive={false} />
                  {firstForecast && <ReferenceLine x={firstForecast.label} stroke={CHART.reference} strokeWidth={1} label={{ value: "Today", position: "top", fontSize: 10.5, fill: CHART.reference }} />}
                </ComposedChart>
              </ResponsiveContainer>
            </div>
            {rootsGrew && <p className="viz-caption">Water left rises as the roots grow into deeper, moist soil; the refill point rises with it.</p>}
          </div>
        )}

        {useRows.length > 0 && (
          <div className="irrigation-panel irrigation-panel--chart">
            <div className="card-head">
              <span className="mini-heading"><CloudRain size={13} /> Next 7 days: crop water use and rain</span>
              {useRows.every((r) => !r.rain) && <Chip tone="neutral">No rain forecast</Chip>}
            </div>
            <ChartLegend
              items={[
                { label: sowingTime ? "Just-sown crop water use (mm)" : "Crop water use (mm)", color: SERIES.green, kind: "bar" },
                { label: "Rain forecast (mm)", color: SERIES.blue, kind: "bar" },
              ]}
            />
            <div className="chart-wrapper chart-wrapper--short">
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart data={useRows} margin={{ top: 16, right: 8, bottom: 0, left: -12 }} barGap={2} barCategoryGap="28%">
                  <CartesianGrid stroke={CHART.grid} vertical={false} />
                  <XAxis dataKey="label" axisLine={{ stroke: CHART.axis }} interval="preserveStartEnd" minTickGap={6} {...axisProps} />
                  <YAxis axisLine={false} width={40} tickFormatter={(v: number) => (Number.isInteger(v) ? String(v) : v.toFixed(1))} {...axisProps} />
                  <Tooltip
                    cursor={{ fill: "rgba(35, 83, 71, 0.05)" }}
                    content={<ChartTooltip labelFormat={(l) => String(l)} valueFormat={(v, row) => `${v.toFixed(1)} mm${row.dataKey === "rain" && row.payload?.chance != null ? ` (${row.payload.chance}% chance)` : ""}`} />}
                  />
                  {recInView && (
                    <ReferenceLine x={recInView} stroke={CHART.reference} strokeDasharray="5 4" strokeWidth={1.5} label={{ value: "Irrigate", position: "top", fontSize: 10.5, fill: CHART.reference }} />
                  )}
                  <Bar dataKey="use" name="Crop water use" fill={SERIES.green} barSize={12} radius={[4, 4, 0, 0]} isAnimationActive={false} />
                  <Bar dataKey="rain" name="Rain forecast" fill={SERIES.blue} barSize={12} radius={[4, 4, 0, 0]} isAnimationActive={false} />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
          </div>
        )}
      </div>

      {irrigation.status !== "no_crop" && !sowingTime && (
        <FarmInfoForm section="irrigation" initiallyOpen={missing.includes("last irrigation date") && !needsCrop} />
      )}

      <div className="quality-chips">
        {typeof water.kc_today === "number" && <Chip tone="neutral" title={water.kc_basis}>Kc {fmtNum(water.kc_today, 2)}</Chip>}
        {soil && <Chip tone="neutral" title={soil.note}>Usable soil water {soil.taw_mm} mm · stress after {soil.raw_mm} mm</Chip>}
        {typeof water.refill_interval_days === "number" && !balance && (
          <Chip tone="neutral">Full root zone lasts ~{water.refill_interval_days} days at today's use</Chip>
        )}
        {irrigation.weather_model && <Chip tone="neutral">Weather: {irrigation.weather_model}</Chip>}
      </div>

      {((irrigation.reasons || []).length > 0 || irrigation.method_text || soil) && (
        <WhyDetails title="Why this advice">
          {(irrigation.reasons || []).length > 0 && (
            <ul>{irrigation.reasons.map((r: string, i: number) => <li key={i}>{r}</li>)}</ul>
          )}
          {irrigation.method_text && <p>{irrigation.method_text}</p>}
          {water.kc_basis && <p>Crop coefficient: {water.kc_basis}.</p>}
          {soil && <p>Soil: {soil.source}. {soil.note}</p>}
        </WhyDetails>
      )}

      <DataTableDetails
        title="Show daily water table"
        rows={daily.slice(-14)}
        columns={[
          { key: "date", label: "Day", render: (d: any) => `${fmtDate(d.date)}${d.forecast ? " (forecast)" : ""}` },
          { key: "et0", label: "ET₀ mm", render: (d: any) => fmtNum(d.et0_mm, 1) },
          { key: "kc", label: "Kc", render: (d: any) => fmtNum(d.kc, 2) },
          { key: "etc", label: "Crop use mm", render: (d: any) => fmtNum(d.etc_mm, 1) },
          { key: "rain", label: "Rain mm", render: (d: any) => `${fmtNum(d.rain_mm, 1)}${d.forecast && d.rain_probability_pct != null && d.rain_mm > 0 ? ` (${d.rain_probability_pct}%)` : ""}` },
          ...(balance ? [{ key: "dep", label: "Soil water used / refill at", render: (d: any) => (d.depletion_mm != null ? `${fmtNum(d.depletion_mm, 0)} / ${fmtNum(d.raw_mm, 0)} mm` : DASH) }] : []),
        ]}
      />
    </section>
  );
};

/* ------------------------------------------------------------------ page */
const MoistureStress: React.FC<MoistureStressProps> = ({ result, cachedAt, onRerun }) => {
  const { selectedFieldData, setMoistureGrid, setCropGrid, setMapOverlayMode } = useFieldContext();
  const applicable = Boolean(result?.applicable);
  const level: string | null = applicable ? result?.stressLevel || null : null;
  const levelIndex = level ? STRESS_LEVELS.indexOf(level as any) : -1;
  const components: any[] = result?.components || [];
  const indicators = result?.indicators || {};
  const band = result?.baselineBand;
  const map = result?.stressMap;
  const quality: string[] = (result?.processing?.quality_checks || []).filter(Boolean);
  const irrigation = result?.irrigation;
  const water = irrigation?.water_use || {};
  const balance = irrigation?.water_balance;
  const irrView = STATUS_VIEW[irrigation?.status] || null;
  const confidence = result?.confidence?.level;

  React.useEffect(() => {
    if (map?.features?.length) {
      setMoistureGrid(map);
      setCropGrid(null);
      setMapOverlayMode("moisture");
    }
  }, [map, setMoistureGrid, setCropGrid, setMapOverlayMode]);

  /* ---------------- greenness / leaf water series on a time axis */
  const series = React.useMemo(
    () => (result?.stressTimeSeries || []).filter((r: any) => r?.date).map((r: any) => ({ ts: toTs(r.date), date: r.date, ndvi: r.NDVI ?? null, ndmi: r.NDMI ?? null })),
    [result?.stressTimeSeries],
  );
  const latest = result?.latestObservation as string | undefined;
  const minTs = series.length ? series[0].ts : 0;
  const maxTs = series.length ? Math.max(series[series.length - 1].ts, latest ? toTs(latest) : 0) : 0;
  const spanDays = (maxTs - minTs) / 86400000;
  const ticks = series.length ? (spanDays > 70 ? monthTicks(minTs, maxTs) : weekTicks(minTs, maxTs)) : [];
  const values = series.flatMap((r: any) => [r.ndvi, r.ndmi]).concat(band ? [band.ndmi_p25, band.ndmi_p75] : []).filter((v: any) => typeof v === "number") as number[];
  const yMin = values.length ? Math.floor((Math.min(...values) - 0.05) * 10) / 10 : -0.2;
  const yMax = values.length ? Math.min(1, Math.ceil((Math.max(...values) + 0.05) * 10) / 10) : 1;
  const bandFrom = band && latest ? Math.max(minTs, toTs(addDays(latest, -band.window_days))) : null;
  const bandTo = band && latest ? toTs(latest) : null;

  const irrValue = (() => {
    if (!irrigation) return DASH;
    const rec = irrigation.recommendation;
    if (irrigation.status === "irrigate_soon" && rec) return `In ${rec.in_days} day${rec.in_days === 1 ? "" : "s"}`;
    if (irrigation.status === "not_needed") return "Not needed";
    if (irrigation.first_irrigation && !rec) return irrigation.first_irrigation.state === "due_now" ? "First irrigation now" : "First irrigation soon";
    return irrView?.label || DASH;
  })();
  const cropTooYoung = result?.cycleStatus === "emerging";
  const sowingTime = irrigation?.status === "sowing_period";

  return (
    <div className="moisture-stress-section">
      <div className="dashboard-section-header">
        <h2 className="dashboard-section-title">
          <Droplet size={36} />
          <span>Crop water stress and irrigation</span>
        </h2>
        <p className="dashboard-section-subtitle">
          This field compared with its own past years, plus an FAO-56 soil water balance from your last irrigation.
        </p>
      </div>

      <div className="analysis-meta-bar">
        <span>
          <CalendarClock size={14} /> Latest clear image <strong>{fmtDate(latest)}</strong>
        </span>
        <span>Analysed {fmtDateTime(cachedAt || result?.analysisDate)}</span>
        <button type="button" className="btn btn-secondary btn-sm" onClick={onRerun}>
          <RefreshCw size={14} />
          <span>Re-run</span>
        </button>
      </div>

      {/* ---------------- headline numbers */}
      <div className="kpi-row">
        <StatTile
          label="Water stress"
          icon={<Droplet size={16} />}
          tone={levelIndex >= 0 ? LEVEL_TONE[levelIndex] : "neutral"}
          value={level || "Not applicable"}
          sub={
            applicable ? (
              confidence ? <Chip tone={confidence === "Low" ? "warning" : "success"}>Confidence {confidence}</Chip> : null
            ) : (
              <span>{cropTooYoung ? "Crop too young to read from space" : sowingTime ? "Starts once the crop shows" : "No crop canopy to assess"}</span>
            )
          }
        >
          {applicable && <LevelScale level={level} compact />}
        </StatTile>

        <StatTile
          label="Irrigation"
          icon={<Droplets size={16} />}
          tone={irrigation?.first_irrigation?.state === "due_now" && !irrigation?.recommendation ? "warning" : irrView?.tone || "neutral"}
          value={irrValue}
          sub={
            irrigation?.recommendation?.date ? (
              <span>{fmtDate(irrigation.recommendation.date)}{irrigation.recommendation.net_mm != null ? ` · ${irrigation.recommendation.net_mm} mm net` : ""}</span>
            ) : irrigation?.first_irrigation ? (
              <span>{fmtDate(irrigation.first_irrigation.from)} – {fmtDate(irrigation.first_irrigation.to)} · crown root initiation</span>
            ) : sowingTime ? (
              <span>If sown: first irrigation 18–25 days after sowing</span>
            ) : irrigation?.inputs_missing?.some((m: string) => m.includes("crop")) ? (
              <span>Confirm the crop and sowing date for a schedule</span>
            ) : irrigation?.inputs_missing?.includes("last irrigation date") ? (
              <span>Add your last irrigation date for a schedule</span>
            ) : irrigation?.status === "not_needed" ? (
              <span>Next 7 days</span>
            ) : null
          }
        />

        <StatTile
          label="Root-zone water left"
          icon={<Gauge size={16} />}
          tone={balance ? (balance.ks < 1 ? "warning" : "info") : "neutral"}
          value={balance ? <>{Math.max(0, Math.round(balance.taw_mm - balance.depletion_mm))} mm<small>of {balance.taw_mm}</small></> : DASH}
          sub={
            balance ? (
              <span>Refill point at {Math.round(balance.taw_mm - balance.raw_mm)} mm left</span>
            ) : irrigation?.status === "no_crop" ? (
              <span>No crop</span>
            ) : sowingTime ? (
              <span>Needs your sowing date</span>
            ) : irrigation?.inputs_missing?.some((m: string) => m.includes("crop")) ? (
              <span>Needs the crop, sowing and last irrigation dates</span>
            ) : (
              <span>Needs your last irrigation date</span>
            )
          }
        >
          {balance && (
            <div className="kpi-meter">
              <Meter value={Math.max(0, balance.taw_mm - balance.depletion_mm)} max={balance.taw_mm} color="var(--viz-blue)" label="Water left in the root zone" />
            </div>
          )}
        </StatTile>

        <StatTile
          label="Crop water use"
          icon={<Waves size={16} />}
          tone="brand"
          value={typeof water.etc_today_mm === "number" ? <>{fmtNum(water.etc_today_mm, 1)} mm<small>/ day</small></> : DASH}
          sub={
            typeof water.etc_7day_mm === "number" ? (
              <span>Next 7 days {fmtNum(water.etc_7day_mm, 0)} mm · rain {fmtNum(water.rain_7day_mm, 0)} mm</span>
            ) : (
              <span>{irrigation?.status === "no_crop" ? "No crop" : "Not available"}</span>
            )
          }
        />
      </div>

      {!applicable && (
        <div className="empty-visual empty-visual--banner">
          <Sprout size={24} />
          <div>
            <strong>{cropTooYoung ? "New crop coming up" : sowingTime ? "Sowing time: no crop visible yet" : "Water stress applies only while a crop is growing"}</strong>
            <span>{result?.status_text || "Bare or harvested fields are not reported as stressed."}</span>
          </div>
        </div>
      )}

      {applicable && (
        <div className="dashboard-grid-container-3col">
          {/* ---------------- stress level */}
          <div className="info-card analysis-card">
            <div className="card-head">
              <span className="analysis-card-kicker">Crop water stress</span>
              {result?.crop && (
                <Chip tone="neutral">{cropDisplayName(result.crop)}{result.growthStage ? ` · ${result.growthStage}` : ""}</Chip>
              )}
            </div>
            <h3 className="analysis-headline">{level || DASH}</h3>
            <LevelScale level={level} />
            <div className="stress-meta">
              <ConfidenceSteps level={confidence} />
              {result?.decidedBy && (
                <Chip tone={result.decidedBy === "root_zone" ? "info" : "brand"} icon={result.decidedBy === "root_zone" ? <Gauge size={12} /> : <Satellite size={12} />}>
                  {result.decidedBy === "root_zone" ? "Soil water balance" : "Satellite vs past years"}
                </Chip>
              )}
            </div>
            {(result?.notes || []).slice(0, 1).map((n: string, i: number) => (
              <div key={i} className="analysis-callout">
                <Info size={15} />
                <span>{n}</span>
              </div>
            ))}
            <WhyDetails>
              {result?.decidedBy && <p>Decided by: {DECIDED_BY_LABELS[result.decidedBy] || result.decidedBy}.</p>}
              <ul>
                {(result?.confidence?.reasons || []).map((r: string, i: number) => <li key={`c${i}`}>{r}</li>)}
                {(result?.notes || []).slice(1).map((n: string, i: number) => <li key={`n${i}`}>{n}</li>)}
                {result?.crop && <li>Crop used: {cropDisplayName(result.crop)} ({CROP_BASIS_LABELS[result.cropBasis] || result.cropBasis || "basis unknown"}).</li>}
              </ul>
            </WhyDetails>
          </div>

          {/* ---------------- indicators */}
          <div className="info-card analysis-card">
            <div className="card-head">
              <span className="analysis-card-kicker">Indicators</span>
              <span className="viz-caption">marker = this field now</span>
            </div>
            <ul className="indicator-list">
              {components.map((c) => {
                const bands = c.key === "ndmi_percentile" ? PERCENTILE_BANDS : c.key === "root_zone" ? rootZoneBands(c.raw_mm, c.taw_mm) : KOGAN_BANDS;
                const pos = c.key === "ndmi_percentile" ? c.percentile : c.value;
                const marker = c.key === "ndmi_percentile"
                  ? `${Math.round(c.percentile)}th pct`
                  : c.key === "root_zone"
                    ? `${Math.round(c.value)}% used`
                    : `${Math.round(c.value)}`;
                return (
                  <li key={c.key} className={c.available ? "" : "is-unavailable"}>
                    <div className="component-row">
                      <span className="component-name">{c.name}</span>
                      {c.available ? (
                        <Chip tone={LEVEL_TONE[Math.max(0, STRESS_LEVELS.indexOf(c.class))] || "neutral"}>{c.class}</Chip>
                      ) : (
                        <Chip tone="neutral">Not available</Chip>
                      )}
                    </div>
                    {c.available && bands && typeof pos === "number" ? (
                      <IndicatorBar
                        value={pos}
                        bands={bands}
                        markerLabel={marker}
                        leftLabel={c.key === "root_zone" ? "Full" : c.key === "ndmi_percentile" ? "Driest past" : "Worst year"}
                        rightLabel={c.key === "root_zone" ? "Empty" : c.key === "ndmi_percentile" ? "Wettest past" : "Best year"}
                      />
                    ) : null}
                    <small>{c.available ? c.text : c.reason}</small>
                  </li>
                );
              })}
              {components.length === 0 && <li><small>No indicators available.</small></li>}
            </ul>
            <div className="viz-legend">
              {STRESS_LEVELS.map((name) => (
                <span key={name} className="viz-legend-item">
                  <i className="viz-legend-key viz-legend-key--bar" style={{ ["--key" as any]: `color-mix(in srgb, ${STRESS_LEVEL_COLORS[name]} 30%, white)` }} />
                  {name.replace(" Stress", "")}
                </span>
              ))}
            </div>
          </div>

          <ResultMap geometry={selectedFieldData?.geometry} overlay={map} mode="moisture" />
        </div>
      )}

      {applicable && (
        <div className="dashboard-grid-container-2col">
          {/* ---------------- current crop vs past years */}
          <div className="chart-container">
            <div className="chart-head">
              <div>
                <h3 className="chart-title">Leaf water and greenness this crop</h3>
                <p className="chart-subtitle">
                  {band ? `Shaded: middle half of this field's leaf water in the same weeks of ${band.years.length} past years.` : "Clear Sentinel-2 images since the current crop started."}
                </p>
              </div>
              {result?.trend?.direction && result.trend.direction !== "undetermined" && (
                <Chip tone="neutral">Trend: {result.trend.direction}</Chip>
              )}
            </div>
            <ChartLegend
              items={[
                { label: "Leaf water (NDMI)", color: SERIES.blue, kind: "line" },
                { label: "Greenness (NDVI)", color: SERIES.green, kind: "line" },
                ...(band ? [
                  { label: "Past years, middle half", color: SERIES.blue, kind: "band" as const },
                  { label: "Past-years median", color: CHART.reference, kind: "dash" as const },
                ] : []),
              ]}
            />
            <div className="chart-wrapper chart-wrapper--tall">
              {series.length ? (
                <ResponsiveContainer width="100%" height="100%">
                  <ComposedChart data={series} margin={{ top: 18, right: 12, bottom: 0, left: -8 }}>
                    <CartesianGrid stroke={CHART.grid} vertical={false} />
                    {band && bandFrom !== null && bandTo !== null && bandTo > bandFrom && (
                      <ReferenceArea x1={bandFrom} x2={bandTo} y1={band.ndmi_p25} y2={band.ndmi_p75} fill={SERIES.blue} fillOpacity={0.12} stroke="none" />
                    )}
                    {band && bandFrom !== null && bandTo !== null && bandTo > bandFrom && (
                      <ReferenceLine
                        segment={[{ x: bandFrom, y: band.ndmi_median }, { x: bandTo, y: band.ndmi_median }]}
                        stroke={CHART.reference}
                        strokeDasharray="5 4"
                        strokeWidth={1.5}
                        label={{ value: `Median ${fmtNum(band.ndmi_median, 2)}`, position: "insideBottomLeft", fontSize: 10.5, fill: CHART.reference }}
                      />
                    )}
                    <ReferenceLine y={0} stroke={CHART.axis} />
                    <XAxis
                      dataKey="ts"
                      type="number"
                      scale="time"
                      domain={[minTs, maxTs]}
                      ticks={ticks}
                      tickFormatter={spanDays > 70 ? fmtMonth : fmtDayMonth}
                      axisLine={{ stroke: CHART.axis }}
                      {...axisProps}
                    />
                    <YAxis domain={[yMin, yMax]} axisLine={false} width={40} tickFormatter={(v: number) => v.toFixed(1)} {...axisProps} />
                    <Tooltip
                      cursor={{ stroke: CHART.axis }}
                      content={<ChartTooltip labelFormat={(ts) => fmtDate(tsToIso(Number(ts)))} valueFormat={(v) => v.toFixed(2)} />}
                    />
                    <Line type="monotone" dataKey="ndvi" name="Greenness (NDVI)" stroke={SERIES.green} strokeWidth={2} dot={{ r: 4, fill: SERIES.green, stroke: CHART.surface, strokeWidth: 2 }} activeDot={{ r: 5, stroke: CHART.surface, strokeWidth: 2 }} connectNulls isAnimationActive={false} />
                    <Line type="monotone" dataKey="ndmi" name="Leaf water (NDMI)" stroke={SERIES.blue} strokeWidth={2} dot={{ r: 4, fill: SERIES.blue, stroke: CHART.surface, strokeWidth: 2 }} activeDot={{ r: 5, stroke: CHART.surface, strokeWidth: 2 }} connectNulls isAnimationActive={false} />
                  </ComposedChart>
                </ResponsiveContainer>
              ) : (
                <div className="chart-empty">No clear images since the crop started.</div>
              )}
            </div>
            {result?.trend?.text && <p className="viz-caption">{result.trend.text}</p>}
            <DataTableDetails
              rows={series}
              columns={[
                { key: "date", label: "Date", render: (r: any) => fmtDate(r.date) },
                { key: "ndmi", label: "Leaf water (NDMI)", render: (r: any) => fmtNum(r.ndmi, 3) },
                { key: "ndvi", label: "Greenness (NDVI)", render: (r: any) => fmtNum(r.ndvi, 3) },
              ]}
            />
          </div>

          {/* ---------------- latest measurements */}
          <div className="info-card analysis-card">
            <span className="analysis-card-kicker">Latest measurements</span>
            <div className="measure-grid">
              <div className="measure">
                <span>Greenness (NDVI)</span>
                <strong>{fmtNum(indicators.ndvi, 2)}</strong>
                <IndexScale value={indicators.ndvi} label="NDVI" />
              </div>
              <div className="measure">
                <span>Leaf water (NDMI)</span>
                <strong>{fmtNum(indicators.ndmi, 2)}</strong>
                <IndexScale value={indicators.ndmi} label="NDMI" />
              </div>
              <div className="measure">
                <span>Vegetation condition (VCI)</span>
                <strong>{fmtNum(indicators.vci, 0)}<small> / 100</small></strong>
                <Meter value={indicators.vci} max={100} label="Vegetation Condition Index" />
              </div>
              <div className="measure">
                <span>Surface temperature</span>
                <strong>{indicators.lst != null ? `${fmtNum(indicators.lst, 1)} °C` : DASH}</strong>
                <small>{indicators.lst != null ? "Landsat" : "No clear Landsat image in 16 days"}</small>
              </div>
            </div>
            <div className="analysis-subsection">
              <span className="mini-heading"><Satellite size={13} /> Radar (Sentinel-1), for reference only</span>
              <span className="analysis-text">
                {indicators.sar_vv != null ? `VV ${fmtNum(indicators.sar_vv, 1)} dB · VH ${fmtNum(indicators.sar_vh, 1)} dB · ${fmtDate(indicators.sar_date)}` : "Not available"}
              </span>
            </div>
          </div>
        </div>
      )}

      <IrrigationSection irrigation={irrigation} />

      {quality.length > 0 && (
        <div className="analysis-quality">
          <div className="card-head">
            <h3 className="chart-title"><Satellite size={15} /> Data quality</h3>
            {result?.dataQuality && <Chip tone={result.dataQuality === "Good" ? "success" : result.dataQuality === "Poor" ? "danger" : "warning"}>{result.dataQuality}</Chip>}
          </div>
          <WhyDetails title="All quality checks">
            <ul>{quality.map((q, i) => <li key={i}>{q}</li>)}</ul>
          </WhyDetails>
        </div>
      )}
    </div>
  );
};

export default MoistureStress;
