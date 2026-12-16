import React from "react";
import {
  Area,
  CartesianGrid,
  ComposedChart,
  ReferenceArea,
  ReferenceLine,
  ResponsiveContainer,
  Scatter,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  Activity,
  AlertTriangle,
  CalendarClock,
  CheckCircle2,
  History,
  Info,
  Layers,
  Leaf,
  RefreshCw,
  Satellite,
  Sprout,
  Thermometer,
} from "lucide-react";
import { useFieldContext } from "../../layouts/DashboardLayout";
import ResultMap from "../../components/Dashboard/ResultMap";
import FarmInfoForm from "../../components/Dashboard/FarmInfoForm";
import {
  Chip,
  CompareBars,
  IndexScale,
  Meter,
  Milestones,
  ProbabilityList,
  StageTimeline,
  StatTile,
  WhyDetails,
} from "../../components/Analysis/Visuals";
import type { Tone } from "../../components/Analysis/Visuals";
import {
  CHART,
  ChartLegend,
  ChartTooltip,
  DataTableDetails,
  RingDot,
  SERIES,
  axisProps,
  fmtMonth,
  monthTicks,
  toTs,
  tsToIso,
} from "../../components/Analysis/chartKit";
import {
  CROP_BASIS_LABELS,
  DASH,
  cropDisplayName,
  fmtDate,
  fmtDateTime,
  fmtNum,
  fmtPct,
  fmtProb,
} from "../../utils/analysisMappers";
import "../Dashboard.css";
import "../Analysis.css";

interface CropClassificationProps {
  result: any;
  cachedAt?: string | null;
  onRerun: () => void;
}

const NO_CROP_TITLES: Record<string, string> = {
  harvested: "No crop now",
  possibly_harvested: "Possibly harvested",
  no_crop: "No crop canopy",
  water: "Water on the field",
  continuous_canopy: "Long-duration canopy",
  insufficient_data: "Not enough images",
};

const CYCLE_STATUS: Record<string, { label: string; tone: Tone }> = {
  emerging: { label: "New crop emerging", tone: "success" },
  growing: { label: "Growing", tone: "success" },
  peak: { label: "At peak canopy", tone: "success" },
  past_peak: { label: "Past peak", tone: "brand" },
  declining: { label: "Ripening / drying", tone: "warning" },
  possibly_harvested: { label: "Possibly harvested", tone: "neutral" },
  harvested: { label: "Harvested", tone: "neutral" },
  no_crop: { label: "No crop", tone: "neutral" },
  water: { label: "Open water", tone: "info" },
  continuous_canopy: { label: "Long-duration canopy", tone: "brand" },
  insufficient_data: { label: "Not determinable", tone: "neutral" },
};

const BASIS_TONE: Record<string, Tone> = {
  farmer_confirmed: "info",
  satellite_and_statistics: "brand",
  district_statistics: "warning",
};

const SOWING_SHORT: Record<string, string> = {
  farmer: "your date",
  satellite_estimate: "satellite estimate, ±10 days",
};

/** Phases of a crop-agnostic NDVI cycle, used when the crop or its sowing date is not known. */
const CYCLE_PHASES = ["Emerge", "Grow", "Peak", "Ripen", "Harvest"];
const phaseIndex = (status?: string, ageDays?: number | null) => {
  switch (status) {
    case "emerging": return 0;
    case "growing": return typeof ageDays === "number" && ageDays <= 30 ? 0 : 1;
    case "peak": return 2;
    case "past_peak":
    case "declining": return 3;
    case "possibly_harvested":
    case "harvested": return 4;
    default: return -1;
  }
};

interface CycleBand {
  role: "current" | "previous" | "earlier";
  start: string | null;
  end: string | null;
  ongoing: boolean;
  beganBeforeWindow: boolean;
  season: string | null;
  crop: string | null;
  probability: number | null;
  basis: string | null;
  peakNdvi: number | null;
}

/** Crop cycles, oldest first: the backend timeline when present, otherwise current and previous. */
function cycleBands(cycle: any, currentCrop: any): CycleBand[] {
  const fromCycle = (c: any, role: CycleBand["role"], crop: any): CycleBand => ({
    role,
    start: c.start ?? c.greenup_start_date ?? c.first_green_date ?? null,
    end: c.end ?? c.harvest_date ?? null,
    ongoing: Boolean(c.ongoing),
    beganBeforeWindow: Boolean(c.began_before_window),
    season: c.season ?? null,
    crop: crop?.label ?? c.crop?.label ?? (typeof c.crop === "string" ? c.crop : null),
    probability: crop?.probability ?? c.probability ?? c.crop?.probability ?? null,
    basis: crop?.basis ?? c.basis ?? c.crop?.basis ?? null,
    peakNdvi: c.peak_ndvi ?? c.max_observed_ndvi ?? null,
  });
  if (Array.isArray(cycle?.timeline) && cycle.timeline.length) {
    return cycle.timeline.map((c: any) => fromCycle(c, c.role || "earlier", null));
  }
  const out: CycleBand[] = [];
  if (cycle?.previous) out.push(fromCycle(cycle.previous, "previous", null));
  if (cycle?.current) out.push(fromCycle(cycle.current, "current", currentCrop?.label ? currentCrop : null));
  return out;
}

const bandTitle = (b: CycleBand) => {
  const crop = b.crop ? cropDisplayName(b.crop) : b.role === "earlier" ? "Earlier green cover" : "Crop not determined";
  return b.season ? `${crop} · ${b.season}` : crop;
};

const daysBetween = (a: string, b: string) => Math.round((toTs(b) - toTs(a)) / 86400000);

const CropClassification: React.FC<CropClassificationProps> = ({ result, cachedAt, onRerun }) => {
  const { selectedFieldData, setMoistureGrid, setCropGrid, setMapOverlayMode } = useFieldContext();
  const crop = result?.cropPrediction || {};
  const cycle = result?.cropCycle || {};
  const stage = result?.growthStage || {};
  const indices = result?.indices || {};
  const cover = result?.canopyCover || {};
  const map = result?.classificationMap;
  const current = cycle.current || null;
  const quality: string[] = (result?.processing?.quality_checks || []).filter(Boolean);
  const latestAge = result?.availability?.latest_image_age_days;
  const windowStart: string | undefined = result?.processing?.requested_window?.start_date;
  const latestDate: string | undefined = result?.latestObservation;

  React.useEffect(() => {
    if (map?.features?.length) {
      setCropGrid(map);
      setMoistureGrid(null);
      setMapOverlayMode("crop");
    }
  }, [map, setCropGrid, setMoistureGrid, setMapOverlayMode]);

  const isPaddy = (crop.label || stage.crop) === "Paddy";
  const sowWord = isPaddy ? "Transplanting" : "Sowing";
  const satelliteSowing = stage.sowing_date_basis === "satellite_estimate" ? stage.sowing_date : current?.greenup_start_date;
  const awaiting = cycle.awaiting || null;
  const sowingTime = Boolean(awaiting?.in_sowing_period) && !crop.label;
  // In sowing time the new crop is not visible yet, so no phase of the harvested last cycle is current
  const phaseAt = sowingTime ? -1 : phaseIndex(cycle.status, current?.age_days);
  const expected = !crop.label ? crop.expected || awaiting?.expected_crop || null : null;
  const cropTitle = crop.label ? cropDisplayName(crop.label) : sowingTime ? "Not visible yet" : NO_CROP_TITLES[cycle.status] || "Not determined";
  const cycleStatus = sowingTime
    ? { label: `${awaiting.season} sowing time`, tone: "info" as Tone }
    : CYCLE_STATUS[cycle.status] || { label: cycle.status ? String(cycle.status) : DASH, tone: "neutral" as Tone };
  const confirmed = crop.basis === "farmer_confirmed";
  const schedule = stage.schedule || null;
  const stageDay: number | null = typeof stage.adjusted_days === "number" ? stage.adjusted_days : typeof stage.days_since_sowing === "number" ? stage.days_since_sowing : null;

  /* ---------------- NDVI chart data on a real time axis */
  const series = React.useMemo(
    () =>
      (result?.timeSeries || [])
        .filter((row: any) => row?.date)
        .map((row: any) => ({
          ts: toTs(row.date),
          date: row.date,
          ndvi: row.outlier ? null : row.NDVI ?? null,
          outlier: row.outlier ? row.NDVI ?? null : null,
          smoothed: row.smoothed_ndvi ?? null,
        })),
    [result?.timeSeries],
  );
  const outlierCount = series.filter((r: any) => r.outlier !== null).length;
  const minTs = series.length ? series[0].ts : 0;
  const maxTs = series.length ? series[series.length - 1].ts : 0;
  const ticks = series.length ? monthTicks(minTs, maxTs) : [];
  const bands = cycleBands(cycle, crop);
  const [chartWidth, setChartWidth] = React.useState(640);

  /* ---------------- milestones of the cycle on the field now (or the last one) */
  const focus = current || cycle.previous || null;
  const milestones = focus
    ? [
        { label: "Green-up", date: fmtDate(focus.greenup_start_date), state: "done" as const },
        { label: "Emerged", date: fmtDate(focus.emergence_date), state: "done" as const },
        { label: focus.harvest_date ? "Peak" : "Peak so far", date: fmtDate(focus.peak_date), state: "done" as const },
        focus.harvest_date
          ? { label: "Harvest", date: fmtDate(focus.harvest_date), state: "current" as const }
          : { label: "Latest image", date: fmtDate(latestDate), state: "current" as const },
      ]
    : [];

  /* ---------------- stage KPI */
  const gdd = stage.thermal_time;
  // Same rule as the backend's evidence text: within 3% of the normal warmth counts as on schedule
  const nearNormal = typeof gdd?.ratio === "number" ? Math.abs(gdd.ratio - 1) < 0.03 : true;
  const aheadDays = typeof stage.adjusted_days === "number" && typeof stage.days_since_sowing === "number"
    ? (nearNormal ? 0 : Math.round(stage.adjusted_days - stage.days_since_sowing))
    : null;

  const probabilityItems = crop.label && typeof crop.probability === "number"
    ? [
        { label: cropDisplayName(crop.label), value: crop.probability },
        ...(crop.alternatives || []).map((a: any) => ({ label: cropDisplayName(a.label), value: a.probability })),
      ]
    : [];
  const expectedItems = expected && typeof expected.probability === "number"
    ? [
        { label: cropDisplayName(expected.label), value: expected.probability },
        ...(expected.alternatives || []).map((a: any) => ({ label: cropDisplayName(a.label), value: a.probability })),
      ]
    : [];
  const satEstimate = current?.crop?.label ? current.crop : null;
  const probabilityCaption =
    crop.basis === "district_statistics"
      ? `Share of ${crop.district || "the district"}'s ${crop.season || ""} crop area (official statistics). Satellite signs cannot tell young crops apart yet.`
      : crop.basis === "satellite_and_statistics"
        ? `District statistics updated with what the satellite saw on this field.`
        : undefined;

  const qualityTone: Tone = result?.dataQuality === "Good" ? "success" : result?.dataQuality === "Poor" ? "danger" : "warning";

  return (
    <div className="crop-classification-section">
      <div className="dashboard-section-header">
        <h2 className="dashboard-section-title">
          <Sprout size={36} />
          <span>Crop and growth stage</span>
        </h2>
        <p className="dashboard-section-subtitle">
          Sentinel-2 images since {fmtDate(windowStart)}, Punjab district crop statistics and the details you confirm.
        </p>
      </div>

      <div className="analysis-meta-bar">
        <span>
          <CalendarClock size={14} /> Latest clear image <strong>{fmtDate(latestDate)}</strong>
          {typeof latestAge === "number" ? ` · ${latestAge} day${latestAge === 1 ? "" : "s"} ago` : ""}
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
          label="Crop"
          icon={<Leaf size={16} />}
          tone={crop.label ? BASIS_TONE[crop.basis] || "brand" : "neutral"}
          value={cropTitle}
          sub={
            crop.basis ? (
              <Chip tone={BASIS_TONE[crop.basis] || "neutral"} icon={confirmed ? <CheckCircle2 size={12} /> : undefined}>
                {CROP_BASIS_LABELS[crop.basis] || crop.basis}
              </Chip>
            ) : expected ? (
              <Chip tone="warning">Expected: {cropDisplayName(expected.label)} · district statistics</Chip>
            ) : (
              <span>{cycle.status === "harvested" ? "Last crop harvested" : "Nothing to identify"}</span>
            )
          }
        >
          {typeof crop.probability === "number" && (
            <div className="kpi-meter">
              <Meter value={crop.probability} label="Crop probability" />
              <span>{fmtProb(crop.probability)} likely</span>
            </div>
          )}
          {!crop.label && expected && typeof expected.probability === "number" && (
            <div className="kpi-meter">
              <Meter value={expected.probability} label="Expected crop share of the district" />
              <span>{cropDisplayName(expected.label)} on {fmtProb(expected.probability)} of district area</span>
            </div>
          )}
        </StatTile>

        <StatTile
          label="Growth stage"
          icon={<Sprout size={16} />}
          tone={stage.critical_stage ? "warning" : "brand"}
          value={stage.stage || DASH}
          sub={
            <>
              {stage.fao_stage && <Chip tone="neutral">FAO-56: {stage.fao_stage}</Chip>}
              {stage.critical_stage && <Chip tone="warning">Critical for water</Chip>}
              {!schedule && stage.method === "satellite_crop_cycle" && <span>From satellite greenness</span>}
            </>
          }
        >
          {schedule && stageDay !== null && (
            <div className="kpi-meter">
              <Meter value={stageDay} max={schedule.duration_days} label="Progress through the crop season" />
              <span>Day {stage.days_since_sowing ?? Math.round(stageDay)} of ~{schedule.duration_days}</span>
            </div>
          )}
        </StatTile>

        <StatTile
          label="Crop cycle"
          icon={<Activity size={16} />}
          tone={cycleStatus.tone}
          value={cycleStatus.label}
          sub={
            current ? (
              <>
                {current.season && <Chip tone="brand">{current.season}</Chip>}
                <span>Green-up {fmtDate(current.greenup_start_date)}</span>
              </>
            ) : cycle.previous?.harvest_date ? (
              <span>Last crop harvested around {fmtDate(cycle.previous.harvest_date)}</span>
            ) : (
              <span>{cycle.status_text || DASH}</span>
            )
          }
        >
          {current && typeof current.age_days === "number" && (
            <span className="kpi-inline-note">{current.age_days} days since green-up</span>
          )}
        </StatTile>

        <StatTile
          label="Green canopy cover"
          icon={<Layers size={16} />}
          tone="brand"
          value={fmtPct(cover.value)}
          sub={<span>Estimated{cover.date ? ` · ${fmtDate(cover.date)}` : ""}</span>}
        >
          <div className="kpi-meter">
            <Meter value={cover.value} label="Green canopy cover" />
          </div>
        </StatTile>
      </div>

      <div className="dashboard-grid-container-3col">
        {/* ---------------- which crop */}
        <div className="info-card analysis-card">
          <div className="card-head">
            <span className="analysis-card-kicker">Which crop is it?</span>
            {crop.season && <Chip tone="neutral">{crop.season} season</Chip>}
          </div>

          {confirmed ? (
            <div className="confirmed-crop">
              <CheckCircle2 size={22} />
              <div>
                <strong>{cropTitle}</strong>
                <span>Confirmed by you{crop.confirmation?.sowing_date ? ` · ${isPaddy ? "transplanted" : "sown"} ${fmtDate(crop.confirmation.sowing_date)}` : ""}</span>
              </div>
            </div>
          ) : probabilityItems.length ? (
            <ProbabilityList items={probabilityItems} caption={probabilityCaption} />
          ) : expectedItems.length ? (
            <>
              <div className="empty-visual empty-visual--compact">
                <Sprout size={20} />
                <div>
                  <strong>{sowingTime ? `${awaiting.season} sowing time: no crop visible yet` : "No crop on the field now"}</strong>
                  <span>{sowingTime ? awaiting.visibility_text || "A new crop shows from space about 2-3 weeks after sowing." : awaiting?.headline}</span>
                </div>
              </div>
              <span className="mini-heading">Expected {expected.season ? `${expected.season} ` : ""}crop in {crop.district || "this district"}</span>
              <ProbabilityList
                items={expectedItems}
                caption={`Share of ${crop.district || "the district"}'s ${expected.season || ""} crop area (official statistics). Not yet seen on your field.`}
              />
            </>
          ) : (
            <div className="empty-visual">
              <Sprout size={22} />
              <div>
                <strong>{cropTitle}</strong>
                <span>{crop.basis_text || cycle.status_text || "Crop not determined."}</span>
              </div>
            </div>
          )}

          {confirmed && satEstimate && (
            <p className="viz-caption">
              Satellite estimate for comparison: {cropDisplayName(satEstimate.label)} {fmtProb(satEstimate.probability)}
            </p>
          )}

          {crop.needs_confirmation && crop.label && (
            <div className="analysis-callout">
              <Info size={15} />
              <span>Confirm the crop and {sowWord.toLowerCase()} date for exact stage and irrigation advice.</span>
            </div>
          )}
          {crop.confirmation?.status === "stale" && crop.confirmation?.reason && (
            <div className="analysis-callout analysis-callout--warning">
              <AlertTriangle size={15} />
              <span>{crop.confirmation.reason}</span>
            </div>
          )}

          <FarmInfoForm
            section="crop"
            suggestedCrop={!confirmed ? crop.label || expected?.label : null}
            suggestedSowingDate={satelliteSowing}
            initiallyOpen={Boolean(crop.needs_confirmation) && !selectedFieldData?.confirmed_crop}
            title={sowingTime ? "Already sown? Tell us the crop and date" : undefined}
          />

          {(crop.basis_text && crop.label) || crop.notes?.length || crop.confirmation?.note || crop.season_basis ? (
            <WhyDetails>
              {crop.label && crop.basis_text && <p>{crop.basis_text}</p>}
              <ul>
                {crop.season_basis && <li>Season: {crop.season_basis}.</li>}
                {(crop.notes || []).map((note: string, i: number) => <li key={i}>{note}</li>)}
                {crop.confirmation?.note && <li>{crop.confirmation.note}</li>}
              </ul>
            </WhyDetails>
          ) : null}
        </div>

        {/* ---------------- growth stage */}
        <div className="info-card analysis-card">
          <div className="card-head">
            <span className="analysis-card-kicker">Growth stage</span>
            {typeof stage.kc === "number" && <Chip tone="neutral" title="FAO-56 crop coefficient used for water use">Kc {fmtNum(stage.kc, 2)}</Chip>}
          </div>
          <h3 className="analysis-headline">{stage.stage || DASH}</h3>

          {schedule ? (
            <StageTimeline schedule={schedule} day={stageDay} dayLabel={stage.days_since_sowing} startLabel={sowWord} />
          ) : sowingTime || phaseAt >= 0 ? (
            <Milestones
              items={CYCLE_PHASES.map((name, i) => ({
                label: name,
                state: i < phaseAt ? "done" : i === phaseAt ? "current" : "upcoming",
              }))}
            />
          ) : null}

          <div className="mini-facts">
            <div>
              <span>{sowWord} date</span>
              <strong>{fmtDate(stage.sowing_date)}</strong>
              {stage.sowing_date_basis && <small>{SOWING_SHORT[stage.sowing_date_basis] || stage.sowing_date_basis}</small>}
            </div>
            <div>
              <span>Next stage</span>
              <strong>{stage.next_stage?.name || (sowingTime ? "Emergence" : DASH)}</strong>
              {typeof stage.next_stage?.in_days === "number" ? (
                <small>in about {stage.next_stage.in_days} days</small>
              ) : (
                sowingTime && <small>2-3 weeks after sowing</small>
              )}
            </div>
          </div>

          {gdd && typeof gdd.gdd === "number" && typeof gdd.gdd_normal === "number" && (
            <div className="analysis-subsection">
              <div className="card-head">
                <span className="mini-heading"><Thermometer size={13} /> Warmth since {sowWord.toLowerCase()}</span>
                {aheadDays !== null && (
                  <Chip tone={aheadDays === 0 ? "success" : "neutral"}>
                    {aheadDays === 0 ? "On schedule" : aheadDays > 0 ? `${aheadDays} day${aheadDays === 1 ? "" : "s"} ahead` : `${-aheadDays} day${aheadDays === -1 ? "" : "s"} behind`}
                  </Chip>
                )}
              </div>
              <CompareBars
                label="Growing degree days this season compared with the 10-year normal"
                rows={[
                  { label: "This season", value: gdd.gdd, display: `${Math.round(gdd.gdd)} °C·d`, color: SERIES.green },
                  { label: "10-year normal", value: gdd.gdd_normal, display: `${Math.round(gdd.gdd_normal)} °C·d`, color: SERIES.grey },
                ]}
              />
            </div>
          )}

          {(stage.warnings || []).map((w: string, i: number) => (
            <div key={i} className="analysis-callout analysis-callout--warning">
              <AlertTriangle size={15} />
              <span>{w}</span>
            </div>
          ))}

          {(stage.method_text || stage.evidence?.length) && (
            <WhyDetails>
              {stage.method_text && <p>{stage.method_text}</p>}
              {stage.evidence?.length > 0 && (
                <ul>{stage.evidence.map((e: string, i: number) => <li key={i}>{e}</li>)}</ul>
              )}
              {schedule?.source && <p>Timeline: {schedule.source}.</p>}
            </WhyDetails>
          )}
        </div>

        <ResultMap geometry={selectedFieldData?.geometry} overlay={map} mode="canopy" />
      </div>

      <div className="dashboard-grid-container-2col">
        {/* ---------------- NDVI over time */}
        <div className="chart-container">
          <div className="chart-head">
            <div>
              <h3 className="chart-title">Crop greenness over time (NDVI)</h3>
              <p className="chart-subtitle">Each dot is a clear Sentinel-2 image; shaded spans are detected crop cycles.</p>
            </div>
            {outlierCount > 0 && <Chip tone="neutral">{outlierCount} hazy image{outlierCount === 1 ? "" : "s"} not used</Chip>}
          </div>
          <ChartLegend
            items={[
              { label: "Smoothed NDVI", color: SERIES.green, kind: "line" },
              { label: "Clear image", color: SERIES.green, kind: "dot" },
              ...(outlierCount ? [{ label: "Hazy, not used", color: SERIES.grey, kind: "dot" as const }] : []),
              { label: "Crop cycle", color: SERIES.green, kind: "band" },
              { label: "Crop threshold", color: CHART.reference, kind: "dash" },
            ]}
          />
          <div className="chart-wrapper chart-wrapper--tall">
            {series.length ? (
              <ResponsiveContainer width="100%" height="100%" onResize={(w: number) => setChartWidth(w)}>
                <ComposedChart data={series} margin={{ top: 18, right: 12, bottom: 0, left: -8 }}>
                  <CartesianGrid stroke={CHART.grid} vertical={false} />
                  {bands.map((b, i) => {
                    const x1 = b.start ? Math.max(toTs(b.start), minTs) : minTs;
                    const x2 = b.end ? Math.min(toTs(b.end), maxTs) : maxTs;
                    if (x2 <= x1) return null;
                    // Label only what fits in the span: full name, else the crop alone (right-aligned), else nothing
                    const spanPx = ((x2 - x1) / (maxTs - minTs || 1)) * Math.max(0, chartWidth - 60);
                    const fits = (text: string) => text.length * 5.8 + 10 <= spanPx;
                    const full = bandTitle(b);
                    const short = b.crop || b.season || "";
                    const narrow = !fits(full);
                    const name = !narrow ? full : fits(short) ? short : "";
                    return (
                      <ReferenceArea
                        key={i}
                        x1={x1}
                        x2={x2}
                        y1={0}
                        y2={1}
                        fill={SERIES.green}
                        fillOpacity={b.role === "current" ? 0.1 : 0.05}
                        stroke="none"
                        label={{ value: name, position: narrow ? "insideTopRight" : "insideTop", fontSize: 10.5, fill: CHART.reference, offset: 6 }}
                      />
                    );
                  })}
                  <XAxis
                    dataKey="ts"
                    type="number"
                    scale="time"
                    domain={[minTs, maxTs]}
                    ticks={ticks}
                    tickFormatter={fmtMonth}
                    axisLine={{ stroke: CHART.axis }}
                    {...axisProps}
                  />
                  <YAxis domain={[0, 1]} ticks={[0, 0.25, 0.5, 0.75, 1]} axisLine={false} width={40} {...axisProps} />
                  <ReferenceLine
                    y={0.3}
                    stroke={CHART.reference}
                    strokeDasharray="5 4"
                    strokeWidth={1.5}
                    label={{ value: "Crop threshold 0.30", position: "insideTopLeft", fontSize: 10.5, fill: CHART.reference }}
                  />
                  <Tooltip
                    cursor={{ stroke: CHART.axis, strokeWidth: 1 }}
                    content={<ChartTooltip labelFormat={(ts) => fmtDate(tsToIso(Number(ts)))} valueFormat={(v) => v.toFixed(2)} />}
                  />
                  <Area
                    type="monotone"
                    dataKey="smoothed"
                    name="Smoothed NDVI"
                    stroke={SERIES.green}
                    strokeWidth={2}
                    fill={SERIES.green}
                    fillOpacity={0.1}
                    connectNulls
                    dot={false}
                    activeDot={{ r: 4, stroke: CHART.surface, strokeWidth: 2 }}
                    isAnimationActive={false}
                  />
                  <Scatter dataKey="ndvi" name="Clear image" fill={SERIES.green} shape={RingDot(SERIES.green, 3.5)} isAnimationActive={false} />
                  <Scatter dataKey="outlier" name="Hazy, not used" fill={SERIES.grey} shape={RingDot(SERIES.grey, 3.5)} isAnimationActive={false} />
                </ComposedChart>
              </ResponsiveContainer>
            ) : (
              <div className="chart-empty">No clear images in this period.</div>
            )}
          </div>
          <DataTableDetails
            rows={series}
            columns={[
              { key: "date", label: "Date", render: (r: any) => fmtDate(r.date) },
              { key: "ndvi", label: "NDVI", render: (r: any) => fmtNum(r.ndvi ?? r.outlier, 3) },
              { key: "smoothed", label: "Smoothed", render: (r: any) => fmtNum(r.smoothed, 3) },
              { key: "used", label: "Used", render: (r: any) => (r.outlier !== null ? "No (haze)" : "Yes") },
            ]}
          />
        </div>

        {/* ---------------- crop history */}
        <div className="info-card analysis-card">
          <div className="card-head">
            <span className="analysis-card-kicker"><History size={13} /> Crop history on this field</span>
          </div>
          {milestones.length > 0 && <Milestones items={milestones} />}
          {bands.length > 0 ? (
            <ol className="cycle-list">
              {[...bands].reverse().map((b, i) => {
                const start = b.start;
                const end = b.end;
                // A cycle that began before the analysis window has an unknown length: show none rather than a partial count
                const length = b.beganBeforeWindow
                  ? null
                  : start && end ? daysBetween(start, end) : start && b.ongoing && latestDate ? daysBetween(start, latestDate) : null;
                return (
                  <li key={i} className={`cycle-item is-${b.role}`}>
                    <span className="cycle-dot" />
                    <div className="cycle-body">
                      <div className="cycle-title">
                        <strong>{bandTitle(b)}</strong>
                        {b.role === "current" && <Chip tone="success">Now</Chip>}
                      </div>
                      <span className="cycle-dates">
                        {b.beganBeforeWindow || !start ? "Before " + fmtDate(windowStart) : fmtDate(start)}
                        {" → "}
                        {end ? fmtDate(end) : b.ongoing ? "growing" : DASH}
                        {length !== null && length > 0 ? ` · ${length} days` : ""}
                      </span>
                      <div className="cycle-chips">
                        {b.basis && (
                          <Chip tone={BASIS_TONE[b.basis] || "neutral"}>
                            {CROP_BASIS_LABELS[b.basis] || b.basis}
                            {typeof b.probability === "number" ? ` · ${fmtProb(b.probability)}` : ""}
                          </Chip>
                        )}
                        {typeof b.peakNdvi === "number" && <Chip tone="neutral">Peak NDVI {fmtNum(b.peakNdvi, 2)}</Chip>}
                      </div>
                    </div>
                  </li>
                );
              })}
            </ol>
          ) : (
            <p className="analysis-text">{cycle.status_text || "No crop cycle detected in this period."}</p>
          )}
        </div>
      </div>

      {/* ---------------- latest index values */}
      <div className="analysis-index-row">
        {[
          ["NDVI", indices.NDVI, "Greenness"],
          ["EVI", indices.EVI, "Greenness, dense crops"],
          ["NDMI", indices.NDMI, "Leaf water"],
          ["NDWI", indices.NDWI, "Open water (negative over crops)"],
        ].map(([label, value, hint]) => (
          <div key={label as string} className="spectral-index-card index-tile">
            <div className="index-tile-head">
              <span className="spectral-index-label">{label as string}</span>
              <small>{hint as string}</small>
            </div>
            <span className="spectral-index-value">{fmtNum(value, 2)}</span>
            <IndexScale value={value as number | null} label={label as string} />
          </div>
        ))}
      </div>

      {/* ---------------- data quality */}
      <div className="analysis-quality">
        <div className="card-head">
          <h3 className="chart-title"><Satellite size={15} /> Data quality</h3>
          <Chip tone={qualityTone}>{result?.dataQuality || DASH}</Chip>
        </div>
        <div className="quality-chips">
          {typeof result?.availability?.s2_observation_count === "number" && (
            <Chip tone="neutral">{result.availability.s2_observation_count} clear Sentinel-2 dates</Chip>
          )}
          {typeof latestAge === "number" && <Chip tone={latestAge > 15 ? "warning" : "neutral"}>Latest image {latestAge} day{latestAge === 1 ? "" : "s"} old</Chip>}
          {outlierCount > 0 && <Chip tone="neutral">{outlierCount} hazy date{outlierCount === 1 ? "" : "s"} left out</Chip>}
          {result?.processing?.analysis_geometry?.edge_buffer_m && (
            <Chip tone="neutral">{Math.round(result.processing.analysis_geometry.edge_buffer_m)} m edge excluded</Chip>
          )}
        </div>
        {quality.length > 0 && (
          <WhyDetails title="All quality checks">
            <ul>{quality.map((q, i) => <li key={i}>{q}</li>)}</ul>
          </WhyDetails>
        )}
      </div>
    </div>
  );
};

export default CropClassification;
