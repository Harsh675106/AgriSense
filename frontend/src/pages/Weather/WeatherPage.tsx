import React, { useState, useEffect, useCallback, useRef } from "react";
import {
  AlertOctagon,
  CalendarDays,
  Clock,
  Cpu,
  RefreshCw,
  Sprout,
  Wind,
} from "lucide-react";
import ApiService from "../../services/api";
import { getCachedAt, getCachedMoistureResult } from "../../utils/analysisCache";
import { useFieldContext } from "../../layouts/DashboardLayout";
import WeatherHeader from "../../components/Weather/WeatherHeader";
import CurrentWeatherHero from "../../components/Weather/CurrentWeatherHero";
import WeatherTimelinePanel from "../../components/Weather/WeatherTimelinePanel";
import HourlyForecastPanel from "../../components/Weather/HourlyForecastPanel";
import DailyForecastPanel from "../../components/Weather/DailyForecastPanel";
import AgriculturalWeatherPanel from "../../components/Weather/AgriculturalWeatherPanel";
import IrrigationOutlookPanel from "../../components/Weather/IrrigationOutlookPanel";
import WindPanel from "../../components/Weather/WindPanel";
import SolarPanel from "../../components/Weather/SolarPanel";
import AtmosphericPanel from "../../components/Weather/AtmosphericPanel";
import TodayAdvice from "../../components/Weather/TodayAdvice";
import WeatherSkeleton from "../../components/Weather/WeatherSkeleton";
import "./WeatherPage.css";

type DetailTab = "today" | "week" | "farm" | "sky";

const DETAIL_TABS: { key: DetailTab; label: string; icon: React.FC<{ size?: number }> }[] = [
  { key: "today", label: "Next 24 hours", icon: Clock },
  { key: "week", label: "Next 10 days", icon: CalendarDays },
  { key: "farm", label: "Rain, evaporation and soil", icon: Sprout },
  { key: "sky", label: "Wind, sun and air", icon: Wind },
];

// Default coordinates (Ludhiana / Punjab agricultural center) if no field selected yet
const DEFAULT_LAT = 30.9010;
const DEFAULT_LON = 75.8573;

export const WeatherPage: React.FC = () => {
  const { activeFieldId, setActiveFieldId, selectedFieldData, setSelectedFieldData } = useFieldContext();

  const [forecast, setForecast] = useState<any | null>(null);
  const [availableFields, setAvailableFields] = useState<any[]>([]);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [isRefreshing, setIsRefreshing] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<DetailTab>("today");

  // Load user saved fields for quick switching
  useEffect(() => {
    ApiService.listFields()
      .then((fields) => {
        setAvailableFields(fields || []);
      })
      .catch((err) => {
        console.warn("Could not fetch fields list for weather selector:", err);
      });
  }, []);

  // Determine current coordinates
  const currentLat = selectedFieldData?.latitude || DEFAULT_LAT;
  const currentLon = selectedFieldData?.longitude || DEFAULT_LON;
  const currentFieldId = selectedFieldData?.field_id || activeFieldId || null;

  // Irrigation advice is shown only from this field's own FAO-56 analysis, if one was run
  const cachedMoisture = currentFieldId ? getCachedMoistureResult(currentFieldId) : null;
  const fieldIrrigation = cachedMoisture?.irrigation?.headline
    ? {
        headline: cachedMoisture.irrigation.headline,
        status: cachedMoisture.irrigation.status,
        analysedAt: currentFieldId ? getCachedAt("moisture", currentFieldId) : null,
      }
    : null;

  // Each request gets an id; only the latest one may update the page, so a slow response
  // for a previously selected field can't overwrite the current field's forecast.
  const requestIdRef = useRef(0);

  const fetchForecast = useCallback(
    async (forceRefresh: boolean = false) => {
      const requestId = ++requestIdRef.current;
      if (forceRefresh) {
        setIsRefreshing(true);
      } else {
        setIsLoading(true);
      }
      setError(null);

      try {
        const data = await ApiService.getWeatherForecast(
          currentLat,
          currentLon,
          forceRefresh,
          currentFieldId
        );
        if (requestId !== requestIdRef.current) return;
        setForecast(data);
      } catch (err: any) {
        if (requestId !== requestIdRef.current) return;
        setError(err.message || "Failed to load weather forecast. Please check your connection.");
      } finally {
        if (requestId === requestIdRef.current) {
          setIsLoading(false);
          setIsRefreshing(false);
        }
      }
    },
    [currentLat, currentLon, currentFieldId]
  );

  useEffect(() => {
    fetchForecast(false);
  }, [fetchForecast]);

  const handleSelectField = (fieldId: string) => {
    const found = availableFields.find((f) => f.field_id === fieldId);
    if (found) {
      setActiveFieldId(found.field_id);
      setSelectedFieldData(found);
    }
  };

  if (isLoading && !forecast) {
    return (
      <div className="weather-page-container">
        <WeatherSkeleton />
      </div>
    );
  }

  if (error && !forecast) {
    return (
      <div className="weather-page-container">
        <div className="weather-card weather-error-card">
          <div className="weather-error-icon">
            <AlertOctagon size={24} />
          </div>
          <h2>Weather service temporarily unavailable</h2>
          <p>{error}</p>
          <button
            onClick={() => fetchForecast(true)}
            className="btn btn-secondary btn-sm"
          >
            <RefreshCw size={15} />
            <span>Retry</span>
          </button>
        </div>
      </div>
    );
  }

  if (!forecast) return null;

  return (
    <div className="weather-page-container">
      {/* Top Header & Field Selector */}
      <WeatherHeader
        location={forecast.location}
        metadata={forecast.metadata}
        availableFields={availableFields}
        onSelectField={handleSelectField}
        onRefresh={() => fetchForecast(true)}
        isRefreshing={isRefreshing}
        isDefaultLocation={!selectedFieldData}
      />

      {/* 1. Today: current conditions + what it means for the field */}
      <div className="weather-today-grid">
        <CurrentWeatherHero current={forecast.current} />
        <TodayAdvice
          summary={forecast.today_summary}
          outlook={forecast.water_outlook}
          alerts={forecast.alerts}
          hasField={Boolean(currentFieldId)}
          fieldIrrigation={fieldIrrigation}
        />
      </div>

      {/* 2. Forecast details, one topic at a time */}
      <section className="weather-tabs-section">
        <div className="weather-tabs" role="tablist" aria-label="Forecast details">
          {DETAIL_TABS.map((t) => (
            <button
              key={t.key}
              type="button"
              role="tab"
              aria-selected={tab === t.key}
              className={`weather-tab ${tab === t.key ? "is-active" : ""}`}
              onClick={() => setTab(t.key)}
            >
              <t.icon size={15} />
              {t.label}
            </button>
          ))}
        </div>

        <div className="weather-tab-panel" role="tabpanel">
          {tab === "today" && (
            <>
              <WeatherTimelinePanel timeline={forecast.timeline} />
              <HourlyForecastPanel hourly={forecast.hourly} />
            </>
          )}
          {tab === "week" && <DailyForecastPanel daily={forecast.daily} />}
          {tab === "farm" && (
            <>
              <IrrigationOutlookPanel outlook={forecast.water_outlook} />
              <AgriculturalWeatherPanel agricultural={forecast.agricultural} />
            </>
          )}
          {tab === "sky" && (
            <>
              <div className="wind-solar-grid">
                <WindPanel wind={forecast.wind} />
                <SolarPanel solar={forecast.solar} />
              </div>
              <AtmosphericPanel atmospheric={forecast.atmospheric} />
            </>
          )}
        </div>
      </section>

      {/* Data source footer */}
      <footer className="weather-footer">
        <div className="weather-footer-item">
          <Cpu size={14} />
          <span>
            Forecast: <strong>Open-Meteo</strong> · Model: <strong>{forecast.metadata.primary_model}</strong>
          </span>
        </div>
        <div className="weather-footer-meta">
          <span>
            Model grid point:{" "}
            {typeof forecast.metadata?.latitude === "number" && typeof forecast.metadata?.longitude === "number"
              ? `${forecast.metadata.latitude.toFixed(2)}°N, ${forecast.metadata.longitude.toFixed(2)}°E`
              : "—"}
          </span>
          <span>Timezone: {forecast.metadata.timezone_abbreviation} (UTC+05:30)</span>
        </div>
      </footer>
    </div>
  );
};

export default WeatherPage;
