import React from "react";
import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { BarChart3, CalendarRange, CloudSun, Layers, MapPin, RefreshCw, Wheat } from "lucide-react";
import ApiService from "../services/api";
import { useFieldContext } from "../layouts/DashboardLayout";
import { SegmentedBar, StageTimeline } from "../components/Analysis/Visuals";
import { CHART, ChartLegend, ChartTooltip, DataTableDetails, SERIES, axisProps } from "../components/Analysis/chartKit";
import { DASH, fmtDate, fmtNum } from "../utils/analysisMappers";
import "./Dashboard.css";
import "./Analysis.css";

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
// Soil texture groups are ordered (sandy -> clayey): one sequential brown ramp, light to dark.
const TEXTURE_COLORS: Record<string, string> = {
  "Light (coarse-textured)": "#e7d3ac",
  "Medium": "#b98a57",
  "Heavy (fine-textured)": "#7a4b22",
};
const fmtInt = (v: any) => (typeof v === "number" ? Math.round(v).toLocaleString("en-IN") : DASH);
const mmdd = (v?: string | null) => {
  if (!v) return DASH;
  const [m, d] = v.split("-").map(Number);
  return `${d} ${MONTHS[m - 1]}`;
};
/** Variety name for the picker; an unnamed variety is described by its sowing method (e.g. intercrop in sugarcane). */
const varietyName = (w: any): string => {
  const v: string = w.variety || "";
  if (!v || /not named/i.test(v)) {
    const how = String(w.variety_category || "").split(";").pop()?.trim() || "";
    return how ? how[0].toUpperCase() + how.slice(1) : "Recommended varieties";
  }
  return v.length > 48 ? `${v.slice(0, v.lastIndexOf(" ", 46))}…` : v;
};

const SeasonCard: React.FC<{ season: any; name: string }> = ({ season, name }) => {
  const crops: any[] = season?.crops || [];
  const series: any[] = season?.series || [];
  const top: string[] = season?.series_crops || [];
  return (
    <div className="info-card analysis-card">
      <div className="card-head">
        <span className="analysis-card-kicker"><BarChart3 size={13} /> {name} crops</span>
      </div>
      {crops.length === 0 ? (
        <p className="analysis-text">No {name} statistics for this district.</p>
      ) : (
        <>
          <p className="insight-sub">
            Share of the district's {name} crop area, average of {season.years?.[0]} to {season.years?.[season.years.length - 1]}
            {" "}({fmtInt(season.reported_area_ha)} ha a year).
          </p>
          <div className="viz-table-scroll">
            <table className="analysis-table">
              <thead>
                <tr><th>Crop</th><th>Share</th><th>Area {crops[0]?.latest_year} (ha)</th><th>Production (t)</th><th>Yield (kg/ha)</th></tr>
              </thead>
              <tbody>
                {crops.slice(0, 6).map((c) => (
                  <tr key={c.crop}>
                    <td>{c.crop}</td>
                    <td>{fmtNum(c.share_pct, 1)}%</td>
                    <td>{fmtInt(c.latest_area_ha)}</td>
                    <td>{fmtInt(c.latest_production_tonnes)}</td>
                    <td>{fmtInt(c.latest_yield_kg_per_ha)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {series.length > 1 && (
            <>
              <span className="mini-heading">Area by year (ha), {series[0].year} to {series[series.length - 1].year}</span>
              <div className="trend-multiples">
                {top.map((crop) => {
                  const vals = series.map((r) => r[crop]).filter((v) => typeof v === "number") as number[];
                  const last = [...series].reverse().find((r) => typeof r[crop] === "number");
                  if (vals.length < 3) {
                    return (
                      <div key={crop} className="trend-multiple">
                        <span className="insight-sub">{crop}</span>
                        <span className="insight-sub">Reported in {vals.length} of {series.length} years: too few for a trend.</span>
                      </div>
                    );
                  }
                  return (
                  <div key={crop} className="trend-multiple">
                    <span className="insight-sub">
                      <strong>{crop}</strong> · {fmtInt(last?.[crop])} ha in {last?.year}
                    </span>
                    <div style={{ width: "100%", height: 70 }}>
                      <ResponsiveContainer>
                        <LineChart data={series} margin={{ top: 4, right: 4, bottom: 0, left: 0 }}>
                          <YAxis hide domain={[0, "dataMax"]} />
                          <XAxis dataKey="year" hide />
                          <Tooltip content={<ChartTooltip valueFormat={(v: any) => `${fmtInt(v)} ha`} />} />
                          <Line dataKey={crop} name={crop} stroke={SERIES.green} strokeWidth={2} dot={false} connectNulls={false} isAnimationActive={false} />
                        </LineChart>
                      </ResponsiveContainer>
                    </div>
                    <span className="insight-sub">Range {fmtInt(Math.min(...vals))} to {fmtInt(Math.max(...vals))} ha</span>
                  </div>
                  );
                })}
              </div>
              <DataTableDetails
                columns={[{ key: "year", label: "Year", render: (r: any) => r.year },
                  ...top.map((c) => ({ key: c, label: c, render: (r: any) => fmtInt(r[c]) }))]}
                rows={series}
              />
            </>
          )}
        </>
      )}
    </div>
  );
};

const PunjabIntelligence: React.FC = () => {
  const { selectedFieldData } = useFieldContext();
  const [districts, setDistricts] = React.useState<any[]>([]);
  const [district, setDistrict] = React.useState<string>("");
  const [overview, setOverview] = React.useState<any>(null);
  const [calendar, setCalendar] = React.useState<any>(null);
  const [windowIdx, setWindowIdx] = React.useState(0);
  const [calendarCrop, setCalendarCrop] = React.useState<string>("");
  const [forecast, setForecast] = React.useState<any>(null);
  const [error, setError] = React.useState<string | null>(null);
  const [loading, setLoading] = React.useState(false);

  React.useEffect(() => {
    ApiService.getPunjabDistricts()
      .then((d) => {
        const list = d.districts || [];
        setDistricts(list);
        const own = list.find((x: any) => x.name.toLowerCase() === String(selectedFieldData?.district || "").toLowerCase());
        setDistrict(own ? own.name : list.find((x: any) => x.name === "Ludhiana")?.name || list[0]?.name || "");
      })
      .catch((e) => setError(e.message));
  }, [selectedFieldData?.district]);

  React.useEffect(() => {
    if (!district) return;
    setLoading(true);
    setForecast(null);
    ApiService.getDistrictOverview(district)
      .then((o) => {
        setOverview(o);
        setError(null);
        const first = o.sowing_windows?.find((w: any) => w.season === "Rabi") || o.sowing_windows?.[0];
        setCalendarCrop(first?.crop || "");
      })
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, [district]);

  React.useEffect(() => {
    if (!calendarCrop) return;
    setWindowIdx(0);
    ApiService.getCropCalendar(calendarCrop).then(setCalendar).catch(() => setCalendar(null));
  }, [calendarCrop]);

  const info = districts.find((d) => d.name === district);
  const soil = overview?.soil;
  const climate = overview?.weather_climatology;
  const climateRows = (climate?.months || []).map((m: any) => ({ ...m, name: MONTHS[m.month - 1] }));
  // Order sowing windows within their season: a Rabi window in January comes after one in October.
  const seasonDay = (w: any) => {
    const start: string | undefined = w?.sowing_window?.start;
    if (!start) return 999;
    const [m, d] = start.split("-").map(Number);
    return ((w.season === "Rabi" && m < 7) ? m + 12 : m) * 31 + d;
  };
  // Windows with a duration (so a stage timeline can be drawn) first, then by sowing date.
  const hasDuration = (w: any) => (w?.maturity_days?.max ? 0 : 1);
  const windows: any[] = [...(calendar?.windows || [])].sort(
    (a, b) => hasDuration(a) - hasDuration(b) || seasonDay(a) - seasonDay(b)
  );
  const win = windows[windowIdx];
  const stageSchedule = win && win.maturity_days?.max
    ? {
        duration_days: win.maturity_days.max,
        stages: win.stages
          .filter((s: any) => typeof s.start_das === "number" && typeof s.end_das === "number")
          .map((s: any) => ({ name: s.name, start_day: s.start_das, end_day: Math.max(s.end_das, s.start_das + 1) })),
        fao_stages: [],
      }
    : null;

  const loadForecast = async () => {
    if (!info?.point) return;
    try {
      setForecast(await ApiService.getWeatherForecast(info.point.lat, info.point.lon));
    } catch (e: any) {
      setForecast({ error: e.message });
    }
  };

  return (
    <div className="crop-classification-section">
      <div className="dashboard-section-header">
        <h2 className="dashboard-section-title">
          <Wheat size={36} />
          <span>Punjab agricultural intelligence</span>
        </h2>
        <p className="dashboard-section-subtitle">
          The main crops, sowing times, soil and climate of each Punjab district.
        </p>
      </div>

      <div className="analysis-meta-bar">
        <label className="pi-select">
          <MapPin size={14} /> District{" "}
          <select value={district} onChange={(e) => setDistrict(e.target.value)} aria-label="District">
            {districts.map((d) => <option key={d.name} value={d.name}>{d.name}</option>)}
          </select>
        </label>
        {info && (
          <span>
            {info.code}{info.lgd_code ? ` · LGD ${info.lgd_code}` : ""}{info.headquarters ? ` · HQ ${info.headquarters}` : ""}
            {info.formed_on ? ` · formed ${info.formed_on}` : ""}
          </span>
        )}
        {loading && <span><RefreshCw size={14} /> Loading...</span>}
      </div>
      {error && <div className="analysis-callout"><span>{error}</span></div>}

      {overview && (
        <>
          <div className="dashboard-grid-container-2col">
            <SeasonCard season={overview.seasons?.Rabi} name="Rabi" />
            <SeasonCard season={overview.seasons?.Kharif} name="Kharif" />
          </div>

          {/* ---------------- sowing windows and crop calendar */}
          <div className="dashboard-grid-container-2col">
            <div className="info-card analysis-card">
              <div className="card-head">
                <span className="analysis-card-kicker"><CalendarRange size={13} /> Sowing windows of the main crops</span>
              </div>
              <div className="viz-table-scroll">
                <table className="analysis-table">
                  <thead>
                    <tr><th>Crop</th><th>Season</th><th>Sowing</th><th>Days to maturity</th><th>Harvest</th></tr>
                  </thead>
                  <tbody>
                    {(overview.sowing_windows || []).map((w: any) => (
                      <tr key={`${w.crop}-${w.season}`}>
                        <td>
                          <button type="button" className="link-button" onClick={() => setCalendarCrop(w.crop)}>{w.crop}</button>
                        </td>
                        <td>{w.season}</td>
                        <td>{mmdd(w.sowing_from)} to {mmdd(w.sowing_to)}</td>
                        <td>{w.maturity_days ? `${w.maturity_days.min}-${w.maturity_days.max}` : DASH}</td>
                        <td>{w.harvest_from ? `${mmdd(w.harvest_from)} to ${mmdd(w.harvest_to)}` : DASH}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="insight-sub">Pick a crop to see its growth stages.</p>
            </div>

            <div className="info-card analysis-card">
              <div className="card-head">
                <span className="analysis-card-kicker"><CalendarRange size={13} /> Crop calendar: {calendarCrop || DASH}</span>
              </div>
              {windows.length > 0 ? (
                <>
                  <label className="pi-select pi-select--block">
                    Variety and sowing window
                    <select value={windowIdx} onChange={(e) => setWindowIdx(Number(e.target.value))} aria-label="Variety and sowing window">
                      {windows.map((w, i) => (
                        <option key={i} value={i}>
                          {varietyName(w)} · sow {mmdd(w.sowing_window.start)}-{mmdd(w.sowing_window.end)}
                        </option>
                      ))}
                    </select>
                  </label>
                  {win && (
                    <dl className="insight-facts">
                      <div><dt>Sowing window</dt><dd>{mmdd(win.sowing_window.start)} to {mmdd(win.sowing_window.end)}{win.sowing_window.label ? ` · ${win.sowing_window.label}` : ""}</dd></div>
                      <div><dt>Maturity</dt><dd>{win.maturity_days?.min ? `${win.maturity_days.min}${win.maturity_days.max !== win.maturity_days.min ? `-${win.maturity_days.max}` : ""} days` : DASH}</dd></div>
                      <div><dt>Expected harvest</dt><dd>{win.expected_harvest?.start ? `${mmdd(win.expected_harvest.start)} to ${mmdd(win.expected_harvest.end)}` : DASH}</dd></div>
                    </dl>
                  )}
                  {stageSchedule && <StageTimeline schedule={stageSchedule} />}
                  {win?.stages?.length > 0 && (
                    <DataTableDetails
                      title="Show stage table"
                      columns={[
                        { key: "n", label: "Stage", render: (s: any) => s.name },
                        { key: "d", label: "Days after sowing", render: (s: any) => (typeof s.start_das === "number" ? `${s.start_das}-${s.end_das}` : DASH) },
                      ]}
                      rows={win.stages}
                    />
                  )}
                </>
              ) : (
                <p className="analysis-text">No PAU calendar for this crop.</p>
              )}
            </div>
          </div>

          {/* ---------------- soil and weather */}
          <div className="dashboard-grid-container-2col">
            <div className="info-card analysis-card">
              <div className="card-head">
                <span className="analysis-card-kicker"><Layers size={13} /> Soil</span>
              </div>
              {soil?.points ? (
                <>
                  <SegmentedBar
                    label="Soil texture groups"
                    showAllShares
                    parts={(soil.texture_groups || []).map((g: any) => ({ label: g.group, value: g.share_pct, color: TEXTURE_COLORS[g.group] || SERIES.grey }))}
                  />
                  <div className="viz-table-scroll">
                    <table className="analysis-table">
                      <thead><tr><th>Property</th><th>Median</th><th>Middle half</th></tr></thead>
                      <tbody>
                        {[
                          ["Sand (%)", soil.properties?.sand_pct], ["Clay (%)", soil.properties?.clay_pct],
                          ["Organic carbon (%)", soil.properties?.organic_carbon_pct], ["pH", soil.properties?.ph],
                          ["Available water (mm per m)", soil.properties?.available_water_mm_per_m],
                          ["Infiltration, Ksat (mm/h)", soil.properties?.ksat_mm_per_h],
                        ].map(([label, q]: any) => (
                          <tr key={label}>
                            <td>{label}</td>
                            <td>{q ? fmtNum(q.median, 2) : DASH}</td>
                            <td>{q ? `${fmtNum(q.p25, 2)} to ${fmtNum(q.p75, 2)}` : DASH}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </>
              ) : (
                <p className="analysis-text">No soil information for this district yet.</p>
              )}
            </div>

            <div className="info-card analysis-card">
              <div className="card-head">
                <span className="analysis-card-kicker"><CloudSun size={13} /> Climate by month (recent years)</span>
              </div>
              {climateRows.length ? (
                <>
                  <div style={{ width: "100%", height: 220 }}>
                    <ResponsiveContainer>
                      <ComposedChart data={climateRows} margin={{ top: 8, right: 8, bottom: 0, left: -10 }}>
                        <CartesianGrid stroke={CHART.grid} vertical={false} />
                        <XAxis dataKey="name" {...axisProps} />
                        <YAxis {...axisProps} unit=" mm" width={56} />
                        <Tooltip content={<ChartTooltip valueFormat={(v: any) => `${fmtNum(v, 0)} mm`} hideKeys={["month", "tmax_c", "tmin_c"]} />} />
                        <Bar dataKey="rain_mm" name="Rain" fill={SERIES.blue} radius={[4, 4, 0, 0]} maxBarSize={18} isAnimationActive={false} />
                        <Line dataKey="et0_mm" name="Water loss" stroke={SERIES.green} strokeWidth={2} dot={{ r: 3 }} isAnimationActive={false} />
                      </ComposedChart>
                    </ResponsiveContainer>
                  </div>
                  <ChartLegend items={[{ label: "Rain (mm per month)", color: SERIES.blue, kind: "bar" }, { label: "Water a crop loses to the air (mm per month)", color: SERIES.green, kind: "line" }]} />
                  <DataTableDetails
                    columns={[
                      { key: "m", label: "Month", render: (r: any) => r.name },
                      { key: "x", label: "Max temp (°C)", render: (r: any) => fmtNum(r.tmax_c, 1) },
                      { key: "n", label: "Min temp (°C)", render: (r: any) => fmtNum(r.tmin_c, 1) },
                      { key: "r", label: "Rain (mm)", render: (r: any) => fmtNum(r.rain_mm, 0) },
                      { key: "e", label: "Water loss (mm)", render: (r: any) => fmtNum(r.et0_mm, 0) },
                    ]}
                    rows={climateRows}
                  />
                </>
              ) : (
                <p className="analysis-text">No climate information for this district yet.</p>
              )}

              <div className="card-head" style={{ marginTop: 12 }}>
                <span className="mini-heading">Next 7 days (forecast)</span>
              </div>
              {!forecast && (
                <button type="button" className="btn btn-secondary btn-sm" onClick={loadForecast} disabled={!info?.point}>
                  <CloudSun size={14} /><span>Load forecast for the district point</span>
                </button>
              )}
              {forecast?.error && <p className="analysis-text">{forecast.error}</p>}
              {forecast?.daily?.length > 0 && (
                <div className="viz-table-scroll">
                  <table className="analysis-table">
                    <thead><tr><th>Day</th><th>Max / min (°C)</th><th>Rain (mm)</th><th>Chance</th><th>Water loss (mm)</th></tr></thead>
                    <tbody>
                      {forecast.daily.slice(0, 7).map((d: any) => (
                        <tr key={d.date}>
                          <td>{fmtDate(d.date)}</td>
                          <td>{fmtNum(d.temp_max, 0)} / {fmtNum(d.temp_min, 0)}</td>
                          <td>{fmtNum(d.precipitation_sum, 1)}</td>
                          <td>{typeof d.precipitation_probability_max === "number" ? `${d.precipitation_probability_max}%` : DASH}</td>
                          <td>{fmtNum(d.et0_fao_sum, 1)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>
        </>
      )}

    </div>
  );
};

export default PunjabIntelligence;
