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
  ImageIcon,
  Info,
  Layers,
  Leaf,
  RefreshCw,
  Sprout,
} from "lucide-react";
import { useFieldContext } from "../../layouts/DashboardLayout";
import ResultMap from "../../components/Dashboard/ResultMap";
import FarmInfoForm from "../../components/Dashboard/FarmInfoForm";
import { Chip, IndexScale, Meter, Milestones, StageTimeline, StatTile } from "../../components/Analysis/Visuals";
import type { Tone } from "../../components/Analysis/Visuals";
import { AnomalyPanel, CertaintyChip, HistoryComparisonPanel } from "../../components/Analysis/Insights";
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
import { DASH, cropDisplayName, fmtDate, fmtDateTime, fmtNum, fmtPct } from "../../utils/analysisMappers";
import "../Dashboard.css";
import "../Analysis.css";

interface CropClassificationProps {
  result: any;
  cachedAt?: string | null;
  onRerun: () => void;
}

const CYCLE_STATUS: Record<string, { label: string; tone: Tone }> = {
  emerging: { label: "New crop coming up", tone: "success" },
  growing: { label: "Growing", tone: "success" },
  peak: { label: "Full growth", tone: "success" },
  past_peak: { label: "Maturing", tone: "brand" },
  declining: { label: "Ripening", tone: "warning" },
  possibly_harvested: { label: "Harvest time", tone: "neutral" },
  harvested: { label: "Harvested", tone: "neutral" },
  no_crop: { label: "Field bare", tone: "neutral" },
  water: { label: "Water on the field", tone: "info" },
  continuous_canopy: { label: "Long-duration crop", tone: "brand" },
  insufficient_data: { label: "Waiting for clear images", tone: "neutral" },
};

/** Phases of a crop season, used when the crop's own stage table is not available. */
const CYCLE_PHASES = ["Emerge", "Grow", "Full growth", "Ripen", "Harvest"];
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
}

/** Crop seasons on the field, oldest first: the backend timeline when present, otherwise current and previous. */
function cycleBands(cycle: any, currentCrop: string | null): CycleBand[] {
  const fromCycle = (c: any, role: CycleBand["role"], crop: string | null): CycleBand => ({
    role,
    start: c.start ?? c.greenup_start_date ?? c.first_green_date ?? null,
    end: c.end ?? c.harvest_date ?? null,
    ongoing: Boolean(c.ongoing),
    beganBeforeWindow: Boolean(c.began_before_window),
    season: c.season ?? null,
    crop: crop ?? c.crop?.label ?? (typeof c.crop === "string" ? c.crop : null),
  });
  if (Array.isArray(cycle?.timeline) && cycle.timeline.length) {
    return cycle.timeline.map((c: any) => fromCycle(c, c.role || "earlier", c.role === "current" ? currentCrop : null));
  }
  const out: CycleBand[] = [];
  if (cycle?.previous) out.push(fromCycle(cycle.previous, "previous", null));
  if (cycle?.current) out.push(fromCycle(cycle.current, "current", currentCrop));
  return out;
}

const bandTitle = (b: CycleBand) => {
  const crop = b.crop ? cropDisplayName(b.crop) : b.role === "earlier" ? "Earlier crop" : "Crop";
  return b.season ? `${crop} · ${b.season}` : crop;
};

const daysBetween = (a: string, b: string) => Math.round((toTs(b) - toTs(a)) / 86400000);

const CropClassification: React.FC<CropClassificationProps> = ({ result, cachedAt, onRerun }) => {
  const { selectedFieldData, setMoistureGrid, setCropGrid, setMapOverlayMode } = useFieldContext();
  const crop = result?.cropPrediction || {};
  const cycle = result?.cropCycle || {};
  const stage = result?.growthStage || {};
  const outlook = result?.stageOutlook && !result.stageOutlook.error ? result.stageOutlook : null;
  const indices = result?.indices || {};
  const cover = result?.canopyCover || {};
  const map = result?.classificationMap;
  const current = cycle.current || null;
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

  /* ---------------- the crop: one answer */
  const ident = result?.cropIdentification && !result.cropIdentification.error ? result.cropIdentification : null;
  const overall = ident?.overall || null;
  const awaiting = cycle.awaiting || null;
  const expected = crop.expected || awaiting?.expected_crop || null;
  const answerLabel: string | null = overall?.label || crop.label || expected?.label || null;
  const answerStatus: string = overall?.status || (crop.label ? "estimated" : expected?.label ? "expected" : "unknown");
  const confirmed = answerStatus === "confirmed" || crop.basis === "farmer_confirmed";
  const certainty: string | null = confirmed ? null : overall?.confidence || (crop.label ? "Low" : expected ? "Low" : null);
  const sowingTime = answerStatus === "expected" && Boolean(awaiting?.in_sowing_period);
  const harvested = answerStatus === "harvested";
  const season = overall?.status === "expected" ? expected?.season || awaiting?.season : crop.season || current?.season || ident?.season;
  const cropName = answerLabel
    ? cropDisplayName(answerLabel)
    : cycle.status === "water" ? "Water on the field" : "Not identified yet";
  const isPaddy = answerLabel === "Paddy";
  const sowWord = isPaddy ? "Transplanting" : "Sowing";
  const sownWord = isPaddy ? "transplanted" : "sown";
  const lastHarvest: string | undefined = cycle.previous?.harvest_date;

  const cropStatusLine = (() => {
    if (confirmed) {
      const sown = crop.confirmation?.sowing_date || stage.sowing_date;
      return `Confirmed by you${sown ? ` · ${sownWord} ${fmtDate(sown)}` : ""}`;
    }
    if (sowingTime) {
      return `${awaiting?.season || season || ""} sowing time. A newly ${sownWord} crop shows on the field about 2-3 weeks after ${sowWord.toLowerCase()}.`.trim();
    }
    if (harvested) {
      const next = expected?.label ? ` Next expected crop: ${cropDisplayName(expected.label).toLowerCase()}.` : "";
      return `Harvested around ${fmtDate(lastHarvest)}; the field is bare now.${next}`;
    }
    if (answerStatus === "expected") {
      return awaiting?.next_sowing_period?.in_days != null
        ? `Field bare now. Next sowing season (${awaiting.next_sowing_period.season}) starts in about ${awaiting.next_sowing_period.in_days} days.`
        : "Field bare now.";
    }
    if (current?.greenup_start_date) return `Growing on your field since about ${fmtDate(current.greenup_start_date)}.`;
    return cycle.status_text || "";
  })();

  /* ---------------- stage */
  const schedule = stage.schedule || null;
  const stageDay: number | null = typeof stage.adjusted_days === "number" ? stage.adjusted_days : typeof stage.days_since_sowing === "number" ? stage.days_since_sowing : null;
  const phaseAt = sowingTime ? -1 : phaseIndex(cycle.status, current?.age_days);
  const stageName = sowingTime ? "Sowing time" : harvested && !current ? "Harvested" : stage.stage || DASH;
  const sowingApprox = stage.sowing_date_basis && stage.sowing_date_basis !== "farmer";
  const cycleStatus = sowingTime
    ? { label: `${awaiting?.season || ""} sowing time`.trim(), tone: "info" as Tone }
    : CYCLE_STATUS[cycle.status] || { label: cycle.status ? String(cycle.status) : DASH, tone: "neutral" as Tone };
  const gdd = stage.thermal_time;
  // Within 3% of a normal season's warmth counts as on schedule
  const nearNormal = typeof gdd?.ratio === "number" ? Math.abs(gdd.ratio - 1) < 0.03 : true;
  const aheadDays = typeof stage.adjusted_days === "number" && typeof stage.days_since_sowing === "number"
    ? (nearNormal ? 0 : Math.round(stage.adjusted_days - stage.days_since_sowing))
    : null;
  const nextStage = outlook?.next_stage || (stage.next_stage ? { name: stage.next_stage.name, in_days: stage.next_stage.in_days } : null);
  const stageWarnings: string[] = (stage.warnings || []).filter((w: string) => w && !/unavailable|calendar days/i.test(w));

  /* ---------------- greenness chart on a real time axis */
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
  const bands = cycleBands(cycle, current && answerLabel && !harvested && !sowingTime ? answerLabel : null);
  const [chartWidth, setChartWidth] = React.useState(640);

  /* ---------------- milestones of the crop on the field now (or the last one) */
  const focus = current || cycle.previous || null;
  const milestones = focus
    ? [
        { label: "Crop started", date: fmtDate(focus.greenup_start_date), state: "done" as const },
        { label: "Came up", date: fmtDate(focus.emergence_date), state: "done" as const },
        { label: focus.harvest_date ? "Full growth" : "Greenest so far", date: fmtDate(focus.peak_date), state: "done" as const },
        focus.harvest_date
          ? { label: "Harvest", date: fmtDate(focus.harvest_date), state: "current" as const }
          : { label: "Latest image", date: fmtDate(latestDate), state: "current" as const },
      ]
    : [];

  const qualityTone: Tone = result?.dataQuality === "Good" ? "success" : result?.dataQuality === "Poor" ? "danger" : "warning";

  return (
    <div className="crop-classification-section">
      <div className="dashboard-section-header">
        <h2 className="dashboard-section-title">
          <Sprout size={36} />
          <span>Crop and growth stage</span>
        </h2>
        <p className="dashboard-section-subtitle">Your field's crop, its growth stage and what comes next this season.</p>
      </div>

      <div className="analysis-meta-bar">
        <span>
          <CalendarClock size={14} /> Field last seen <strong>{fmtDate(latestDate)}</strong>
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
          label={harvested ? "Last crop" : sowingTime ? "Crop this season" : "Crop"}
          icon={<Leaf size={16} />}
          tone={confirmed ? "info" : answerLabel ? "brand" : "neutral"}
          value={cropName}
          sub={
            <>
              <CertaintyChip confirmed={confirmed} level={certainty} />
              {harvested && lastHarvest && <span>Harvested {fmtDate(lastHarvest)}</span>}
              {sowingTime && <span>Expected this season</span>}
            </>
          }
        />

        <StatTile
          label="Growth stage"
          icon={<Sprout size={16} />}
          tone={stage.critical_stage ? "warning" : "brand"}
          value={stageName}
          sub={
            <>
              {stage.critical_stage && !sowingTime && <Chip tone="warning">Critical for water</Chip>}
              {nextStage?.name && !sowingTime && (
                <span>Next: {nextStage.name}{typeof nextStage.in_days === "number" ? ` in ~${nextStage.in_days} days` : ""}</span>
              )}
              {sowingTime && <span>Crop shows 2-3 weeks after {sowWord.toLowerCase()}</span>}
            </>
          }
        >
          {schedule && stageDay !== null && !sowingTime && (
            <div className="kpi-meter">
              <Meter value={stageDay} max={schedule.duration_days} label="Progress through the crop season" />
              <span>Day {stage.days_since_sowing ?? Math.round(stageDay)} of ~{schedule.duration_days}</span>
            </div>
          )}
        </StatTile>

        <StatTile
          label="Season progress"
          icon={<Activity size={16} />}
          tone={cycleStatus.tone}
          value={cycleStatus.label}
          sub={
            current ? (
              <>
                {current.season && <Chip tone="brand">{current.season}</Chip>}
                <span>Started {fmtDate(current.greenup_start_date)}</span>
              </>
            ) : lastHarvest ? (
              <span>Last harvest around {fmtDate(lastHarvest)}</span>
            ) : null
          }
        >
          {current && typeof current.age_days === "number" && (
            <span className="kpi-inline-note">{current.age_days} days since the crop started</span>
          )}
        </StatTile>

        <StatTile
          label="Green cover"
          icon={<Layers size={16} />}
          tone={cover.status === "ok" ? "brand" : "neutral"}
          value={cover.status === "ok" ? fmtPct(cover.value) : cover.status === "insufficient_coverage" ? "Field hidden by cloud" : fmtPct(cover.value)}
          sub={
            cover.status === "ok" ? (
              <span>Dense {cover.dense_pct}% · thin {cover.sparse_pct}% · {fmtDate(cover.image_date || cover.date)}</span>
            ) : (
              <span>Waiting for a clear image</span>
            )
          }
        >
          <div className="kpi-meter">
            <Meter value={cover.status === "ok" ? cover.value : null} label="Green cover" />
          </div>
        </StatTile>
      </div>

      <div className="dashboard-grid-container-3col">
        {/* ---------------- the crop */}
        <div className="info-card analysis-card">
          <div className="card-head">
            <span className="analysis-card-kicker">{harvested ? "Last crop" : "Your crop"}</span>
            {season && <Chip tone="neutral">{season} season</Chip>}
          </div>

          <div className={confirmed ? "confirmed-crop" : "crop-answer"}>
            {confirmed ? <CheckCircle2 size={22} /> : <Leaf size={22} />}
            <div>
              <strong>{cropName}</strong>
              <span>{cropStatusLine}</span>
            </div>
          </div>
          {!confirmed && <div className="crop-answer-chips"><CertaintyChip level={certainty} /></div>}

          {!confirmed && answerLabel && (
            <div className="analysis-callout">
              <Info size={15} />
              <span>
                {sowingTime ? "Already sown? " : "Is this right? "}
                Confirm your crop and {sowWord.toLowerCase()} date for exact stage and irrigation advice.
              </span>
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
            suggestedCrop={!confirmed ? answerLabel : null}
            suggestedSowingDate={stage.sowing_date_basis === "satellite_estimate" ? stage.sowing_date : current?.greenup_start_date}
            initiallyOpen={!confirmed && Boolean(crop.needs_confirmation || sowingTime) && !selectedFieldData?.confirmed_crop}
            title={sowingTime ? "Already sown? Tell us the crop and date" : undefined}
          />
        </div>

        {/* ---------------- growth stage */}
        <div className="info-card analysis-card">
          <div className="card-head">
            <span className="analysis-card-kicker">Growth stage</span>
            {aheadDays !== null && !sowingTime && (
              <Chip tone={aheadDays === 0 ? "success" : "neutral"}>
                {aheadDays === 0 ? "On schedule" : aheadDays > 0 ? `${aheadDays} day${aheadDays === 1 ? "" : "s"} ahead` : `${-aheadDays} day${aheadDays === -1 ? "" : "s"} behind`}
              </Chip>
            )}
          </div>
          <h3 className="analysis-headline">{stageName}</h3>

          {schedule && !sowingTime ? (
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
              <strong>{sowingTime ? "Not entered" : fmtDate(stage.sowing_date)}</strong>
              {!sowingTime && stage.sowing_date && sowingApprox && <small>approximate</small>}
            </div>
            <div>
              <span>This stage</span>
              <strong>
                {outlook?.current_stage?.expected_start && !sowingTime
                  ? `${fmtDate(outlook.current_stage.expected_start)} – ${fmtDate(outlook.current_stage.expected_end)}`
                  : DASH}
              </strong>
            </div>
            <div>
              <span>Next stage</span>
              <strong>{sowingTime ? "Emergence" : nextStage?.name || DASH}</strong>
              {sowingTime ? (
                <small>2-3 weeks after {sowWord.toLowerCase()}</small>
              ) : nextStage?.expected_start ? (
                <small>from {fmtDate(nextStage.expected_start)}{typeof nextStage.in_days === "number" ? ` (in ${nextStage.in_days} days)` : ""}</small>
              ) : typeof nextStage?.in_days === "number" ? (
                <small>in about {nextStage.in_days} days</small>
              ) : null}
            </div>
            <div>
              <span>Expected harvest</span>
              <strong>{outlook?.expected_harvest?.expected && !sowingTime ? fmtDate(outlook.expected_harvest.expected) : DASH}</strong>
            </div>
          </div>

          {stageWarnings.map((w, i) => (
            <div key={i} className="analysis-callout analysis-callout--warning">
              <AlertTriangle size={15} />
              <span>{w}</span>
            </div>
          ))}
        </div>

        <ResultMap geometry={selectedFieldData?.geometry} overlay={map} mode="canopy" />
      </div>

      <div className="dashboard-grid-container-2col">
        <AnomalyPanel data={result?.anomalies} />
        <HistoryComparisonPanel fieldId={result?.field_id} />
      </div>

      <div className="dashboard-grid-container-2col">
        {/* ---------------- greenness over time */}
        <div className="chart-container">
          <div className="chart-head">
            <div>
              <h3 className="chart-title">Crop growth over time</h3>
              <p className="chart-subtitle">Greenness of your field through the seasons. Shaded spans are crop seasons.</p>
            </div>
            {outlierCount > 0 && <Chip tone="neutral">{outlierCount} cloudy image{outlierCount === 1 ? "" : "s"} skipped</Chip>}
          </div>
          <ChartLegend
            items={[
              { label: "Greenness", color: SERIES.green, kind: "line" },
              { label: "Clear image", color: SERIES.green, kind: "dot" },
              ...(outlierCount ? [{ label: "Cloudy, skipped", color: SERIES.grey, kind: "dot" as const }] : []),
              { label: "Crop season", color: SERIES.green, kind: "band" },
              { label: "Crop present above this line", color: CHART.reference, kind: "dash" },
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
                    const short = b.crop ? cropDisplayName(b.crop) : b.season || "";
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
                  <ReferenceLine y={0.3} stroke={CHART.reference} strokeDasharray="5 4" strokeWidth={1.5} />
                  <Tooltip
                    cursor={{ stroke: CHART.axis, strokeWidth: 1 }}
                    content={<ChartTooltip labelFormat={(ts) => fmtDate(tsToIso(Number(ts)))} valueFormat={(v) => v.toFixed(2)} />}
                  />
                  <Area
                    type="monotone"
                    dataKey="smoothed"
                    name="Greenness"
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
                  <Scatter dataKey="outlier" name="Cloudy, skipped" fill={SERIES.grey} shape={RingDot(SERIES.grey, 3.5)} isAnimationActive={false} />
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
              { key: "ndvi", label: "Greenness", render: (r: any) => fmtNum(r.ndvi ?? r.outlier, 2) },
              { key: "used", label: "Used", render: (r: any) => (r.outlier !== null ? "No (cloudy)" : "Yes") },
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
                // A season that began before the period shown has an unknown length: show none rather than a partial count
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
                    </div>
                  </li>
                );
              })}
            </ol>
          ) : (
            <p className="analysis-text">No crop season on this field in this period.</p>
          )}
        </div>
      </div>

      {/* ---------------- latest field condition */}
      <div className="analysis-index-row">
        {[
          ["Greenness", indices.NDVI, "How green the crop is", "NDVI"],
          ["Crop vigour", indices.EVI, "Growth of dense crops", "EVI"],
          ["Leaf water", indices.NDMI, "Water held in the leaves", "NDMI"],
          ["Surface water", indices.NDWI, "Below zero over a crop", "NDWI"],
        ].map(([label, value, hint, key]) => (
          <div key={key as string} className="spectral-index-card index-tile">
            <div className="index-tile-head">
              <span className="spectral-index-label">{label as string}</span>
              <small>{hint as string}</small>
            </div>
            <span className="spectral-index-value">{fmtNum(value, 2)}</span>
            <IndexScale value={value as number | null} label={key as string} />
          </div>
        ))}
      </div>

      {/* ---------------- image quality */}
      <div className="analysis-quality">
        <div className="card-head">
          <h3 className="chart-title"><ImageIcon size={15} /> Image quality</h3>
          <Chip tone={qualityTone}>{result?.dataQuality || DASH}</Chip>
        </div>
        <div className="quality-chips">
          {typeof result?.availability?.s2_observation_count === "number" && (
            <Chip tone="neutral">{result.availability.s2_observation_count} clear images</Chip>
          )}
          {typeof latestAge === "number" && <Chip tone={latestAge > 15 ? "warning" : "neutral"}>Latest image {latestAge} day{latestAge === 1 ? "" : "s"} old</Chip>}
          {outlierCount > 0 && <Chip tone="neutral">{outlierCount} cloudy image{outlierCount === 1 ? "" : "s"} skipped</Chip>}
        </div>
      </div>
    </div>
  );
};

export default CropClassification;
