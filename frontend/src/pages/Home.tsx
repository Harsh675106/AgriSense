import React, { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  ArrowRight,
  Check,
  CloudRain,
  CloudSun,
  Droplets,
  Layers,
  Map as MapIcon,
  MapPin,
  Plus,
  Sprout,
  Wheat,
  Wind,
} from "lucide-react";
import ApiService from "../services/api";
import { useFieldContext } from "../layouts/DashboardLayout";
import FieldShape from "../components/brand/FieldShape";
import { WeatherIcon } from "../components/Weather/WeatherIcon";
import { canAccessAnalysisStage } from "../components/StageNavigation/StageNavigation";
import { hasCachedCropResult, hasCachedMoistureResult } from "../utils/analysisCache";
import { getSeasonWindow } from "../utils/season";
import "./Home.css";

const DEFAULT_LAT = 30.901;
const DEFAULT_LON = 75.8573;

const greeting = () => {
  const h = new Date().getHours();
  if (h < 12) return "Good morning";
  if (h < 17) return "Good afternoon";
  return "Good evening";
};

const Home: React.FC = () => {
  const navigate = useNavigate();
  const {
    user,
    currentSeason,
    activeFieldId,
    selectedFieldData,
    setActiveFieldId,
    setSelectedFieldData,
    areaUnit,
  } = useFieldContext();

  const [fields, setFields] = useState<any[] | null>(null);
  const [weather, setWeather] = useState<any | null>(null);
  const [weatherError, setWeatherError] = useState(false);

  useEffect(() => {
    ApiService.listFields()
      .then(setFields)
      .catch(() => setFields([]));
  }, []);

  // Weather for the active field, else the first field, else Ludhiana
  const weatherTarget = selectedFieldData ?? fields?.[0] ?? null;
  const lat = weatherTarget?.latitude ?? DEFAULT_LAT;
  const lon = weatherTarget?.longitude ?? DEFAULT_LON;
  const weatherFieldId = weatherTarget?.field_id ?? null;

  // Wait until we know which field to use, then fetch once per location
  const weatherReady = fields !== null || Boolean(selectedFieldData);

  useEffect(() => {
    if (!weatherReady) return;
    let cancelled = false;
    setWeatherError(false);
    ApiService.getWeatherForecast(lat, lon, false, weatherFieldId)
      .then((data) => !cancelled && setWeather(data))
      .catch(() => !cancelled && setWeatherError(true));
    return () => {
      cancelled = true;
    };
  }, [lat, lon, weatherFieldId, weatherReady]);

  const season = useMemo(() => getSeasonWindow(currentSeason), [currentSeason]);

  const totalArea = useMemo(() => {
    if (!fields?.length) return null;
    const ha = fields.reduce((s, f) => s + (f.area_hectares || 0), 0);
    const ac = fields.reduce((s, f) => s + (f.area_acres || 0), 0);
    return areaUnit === "acres" ? `${ac.toFixed(1)} ac` : `${ha.toFixed(1)} ha`;
  }, [fields, areaUnit]);

  const formatArea = (f: any) =>
    areaUnit === "acres" ? `${(f.area_acres || 0).toFixed(2)} ac` : `${(f.area_hectares || 0).toFixed(2)} ha`;

  const formatDate = (d: string) => {
    try {
      return new Date(d).toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" });
    } catch {
      return d;
    }
  };

  const selectField = (field: any) => {
    setActiveFieldId(field.field_id);
    setSelectedFieldData(field);
  };

  const openField = (field: any, path = "/area-selection") => {
    selectField(field);
    sessionStorage.setItem("agrisense_stage_direction", "forward");
    navigate(path);
  };

  const startNewField = () => {
    setActiveFieldId(null);
    setSelectedFieldData(null);
    navigate("/area-selection");
  };

  const cropDone = Boolean(activeFieldId && hasCachedCropResult(activeFieldId));
  const moistureDone = Boolean(activeFieldId && hasCachedMoistureResult(activeFieldId));
  const moistureOpen = Boolean(activeFieldId && canAccessAnalysisStage("moisture", activeFieldId));

  const journey = [
    {
      n: 1,
      title: "Map your field",
      text: "Search a village, use GPS or draw the boundary. AI checks it's farmland.",
      icon: MapIcon,
      done: Boolean(activeFieldId),
      enabled: true,
      onClick: () => navigate("/area-selection"),
    },
    {
      n: 2,
      title: "Identify the crop",
      text: "Crop cycle and district statistics suggest the crop; confirm it for an exact growth stage.",
      icon: Wheat,
      done: cropDone,
      enabled: Boolean(activeFieldId),
      onClick: () => navigate("/crop-analysis"),
    },
    {
      n: 3,
      title: "Check moisture stress",
      text: "Water stress against your field's past years, and when to irrigate.",
      icon: Droplets,
      done: moistureDone,
      enabled: moistureOpen,
      onClick: () => navigate("/moisture-analysis"),
    },
  ];

  const current = weather?.current;
  const firstName = user?.name?.split(" ")[0];

  return (
    <div className="home">
      {/* ---------- Header ---------- */}
      <div className="page-head">
        <div>
          <h1 className="page-title">
            {greeting()}
            {firstName ? `, ${firstName}` : ""}
          </h1>
          <p className="page-subtitle">
            {fields?.length
              ? `You're monitoring ${fields.length} field${fields.length === 1 ? "" : "s"} this ${season.type} season.`
              : "Map your first field to get crop and moisture insights from satellite data."}
          </p>
        </div>
        <div className="home-head-actions">
          {activeFieldId && selectedFieldData ? (
            <button type="button" className="btn btn-secondary" onClick={() => openField(selectedFieldData)}>
              Continue with {activeFieldId}
              <ArrowRight size={15} />
            </button>
          ) : (
            <button type="button" className="btn btn-secondary" onClick={() => navigate("/history")}>
              View my fields
            </button>
          )}
          <button type="button" className="btn" onClick={startNewField}>
            <Plus size={16} />
            Map a new field
          </button>
        </div>
      </div>

      {/* ---------- Stats ---------- */}
      <div className="stat-grid home-stats">
        <div className="stat-tile">
          <span className="icon-chip"><MapIcon size={18} /></span>
          <div className="stat-tile-body">
            <div className="stat-tile-label">Fields</div>
            <div className="stat-tile-value">{fields === null ? "–" : fields.length}</div>
          </div>
        </div>
        <div className="stat-tile">
          <span className="icon-chip"><Layers size={18} /></span>
          <div className="stat-tile-body">
            <div className="stat-tile-label">Total area</div>
            <div className="stat-tile-value">{fields === null ? "–" : totalArea ?? "0 ha"}</div>
          </div>
        </div>
        <div className="stat-tile">
          <span className="icon-chip"><Sprout size={18} /></span>
          <div className="stat-tile-body">
            <div className="stat-tile-label">Season phase</div>
            <div className="stat-tile-value">{season.currentPhase.label}</div>
          </div>
        </div>
        <div className="stat-tile">
          <span className="icon-chip"><CloudSun size={18} /></span>
          <div className="stat-tile-body">
            <div className="stat-tile-label">Weather now</div>
            <div className="stat-tile-value">{current ? `${Math.round(current.temperature)}°C` : "–"}</div>
          </div>
        </div>
      </div>

      {/* ---------- Main grid ---------- */}
      <div className="home-grid">
        <div className="home-main">
          {/* Analysis steps */}
          <section>
            <div className="home-section-head">
              <div>
                <h2>Field analysis</h2>
                <p>{activeFieldId ? <>Active field <span className="mono">{activeFieldId}</span></> : "Start by mapping a field"}</p>
              </div>
            </div>
            <div className="journey">
              {journey.map((step) => {
                const Icon = step.icon;
                return (
                  <button
                    key={step.n}
                    type="button"
                    className={`journey-card card-link ${step.done ? "is-done" : ""}`}
                    onClick={step.onClick}
                    disabled={!step.enabled}
                  >
                    <div className="journey-top">
                      <span className="icon-chip"><Icon size={18} /></span>
                      <span className="journey-step">
                        {step.done ? <><Check size={12} strokeWidth={3} /> Done</> : `Step ${step.n}`}
                      </span>
                    </div>
                    <h3>{step.title}</h3>
                    <p>{step.text}</p>
                    <span className="journey-link">
                      {step.enabled ? "Open" : "Locked"}
                      <ArrowRight size={14} />
                    </span>
                  </button>
                );
              })}
            </div>
          </section>

          {/* Fields */}
          <section>
            <div className="home-section-head">
              <div>
                <h2>Your fields</h2>
                <p>Click a field to make it active.</p>
              </div>
              {fields && fields.length > 0 && (
                <button type="button" className="btn btn-secondary btn-sm" onClick={() => navigate("/history")}>
                  View all
                </button>
              )}
            </div>

            {fields === null ? (
              <div className="field-cards">
                {[1, 2, 3].map((n) => (
                  <div key={n} className="loading-skeleton" style={{ height: 200 }} />
                ))}
              </div>
            ) : fields.length === 0 ? (
              <div className="empty-state">
                <div className="empty-state-icon"><MapPin size={24} /></div>
                <div>
                  <h4 className="empty-state-title">No fields yet</h4>
                  <p className="empty-state-text">Map your first field to unlock crop and moisture insights.</p>
                </div>
                <button type="button" className="btn" onClick={startNewField}>
                  <Plus size={16} />
                  Map a field
                </button>
              </div>
            ) : (
              <div className="field-cards">
                {fields.slice(0, 6).map((field) => {
                  const isActive = field.field_id === activeFieldId;
                  return (
                    <article
                      key={field.id ?? field.field_id}
                      className={`field-card card-link ${isActive ? "is-active" : ""}`}
                      onClick={() => selectField(field)}
                    >
                      <div className="field-card-thumb">
                        <FieldShape geometry={field.geometry} />
                        {isActive && <span className="field-card-flag">Active</span>}
                      </div>
                      <div className="field-card-body">
                        <span className="field-card-id mono">{field.field_id}</span>
                        <span className="field-card-loc">
                          {[field.village, field.district].filter(Boolean).join(", ") || field.state || "Custom location"}
                        </span>
                        <div className="field-card-foot">
                          <span>{formatArea(field)} · {formatDate(field.created_at)}</span>
                          <button
                            type="button"
                            className="text-link"
                            onClick={(e) => {
                              e.stopPropagation();
                              openField(field);
                            }}
                          >
                            Open
                            <ArrowRight size={13} />
                          </button>
                        </div>
                      </div>
                    </article>
                  );
                })}
              </div>
            )}
          </section>
        </div>

        {/* ---------- Side column ---------- */}
        <aside className="home-side">
          <section className="side-card">
            <div className="side-card-head">
              <h3>Weather</h3>
              <button type="button" className="text-link" onClick={() => navigate("/weather")}>
                Full forecast <ArrowRight size={13} />
              </button>
            </div>
            {current ? (
              <>
                <div className="weather-now">
                  <WeatherIcon iconType={current.condition?.icon_type} isDay={current.is_day} size={36} />
                  <div>
                    <div className="weather-now-temp">{Math.round(current.temperature)}°C</div>
                    <div className="weather-now-cond">
                      {current.condition?.label}
                      {" · "}
                      {weather.location?.village || weather.location?.district || weatherFieldId || "Ludhiana"}
                    </div>
                  </div>
                </div>
                <dl className="weather-rows">
                  <div><dt><Droplets size={14} /> Humidity</dt><dd>{current.relative_humidity}%</dd></div>
                  <div><dt><CloudRain size={14} /> Rain chance</dt><dd>{current.precipitation_probability ?? 0}%</dd></div>
                  <div><dt><Wind size={14} /> Wind</dt><dd>{Math.round(current.wind_speed)} km/h</dd></div>
                </dl>
                {weather.today_summary && <p className="side-text">{weather.today_summary}</p>}
              </>
            ) : weatherError ? (
              <p className="side-text">Weather is unavailable right now.</p>
            ) : (
              <div className="loading-skeleton" style={{ height: 140 }} />
            )}
          </section>

          <section className="side-card">
            <div className="side-card-head">
              <h3>{currentSeason || `${season.type} season`}</h3>
              <span className="badge">{Math.round(season.progress * 100)}%</span>
            </div>
            <div className="season-track" aria-hidden="true">
              <span style={{ width: `${Math.round(season.progress * 100)}%` }} />
            </div>
            <ol className="season-phases">
              {season.phases.map((p) => (
                <li key={p.label} className={p.label === season.currentPhase.label ? "is-now" : ""}>
                  <strong>{p.label}</strong>
                  <span>{p.months}</span>
                </li>
              ))}
            </ol>
            <p className="side-text">Main crops: {season.crops.join(", ")}</p>
          </section>
        </aside>
      </div>
    </div>
  );
};

export default Home;
