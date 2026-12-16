"""Weather response. Every measured value is Optional: a value the model did not provide is null
(shown as "—"), never a made-up default. Real zeros stay zero."""
from typing import List, Optional

from pydantic import BaseModel, Field


class WeatherConditionInfo(BaseModel):
    code: int
    label: str
    description: str
    icon_type: str  # e.g. "sunny", "partly_cloudy", "cloudy", "fog", "drizzle", "rain", "heavy_rain", "thunderstorm", "snow"
    is_day: bool = True


class CurrentWeather(BaseModel):
    time: Optional[str] = None
    temperature: Optional[float] = Field(None, description="2 m air temperature, °C")
    apparent_temperature: Optional[float] = Field(None, description="Feels-like temperature, °C")
    is_day: Optional[bool] = None
    relative_humidity: Optional[float] = Field(None, description="Relative humidity, %")
    dew_point: Optional[float] = Field(None, description="Dew point, °C")
    precipitation: Optional[float] = Field(None, description="Precipitation in the current hour, mm")
    rain: Optional[float] = None
    showers: Optional[float] = None
    snowfall: Optional[float] = Field(None, description="Snowfall, cm")
    cloud_cover: Optional[int] = Field(None, description="Total cloud cover, %")
    pressure_msl: Optional[float] = Field(None, description="Sea-level pressure, hPa")
    surface_pressure: Optional[float] = Field(None, description="Surface pressure, hPa")
    wind_speed: Optional[float] = Field(None, description="10 m wind speed, km/h")
    wind_direction: Optional[int] = Field(None, description="10 m wind direction, degrees")
    wind_direction_cardinal: Optional[str] = None
    wind_gusts: Optional[float] = Field(None, description="10 m wind gusts, km/h")
    weather_code: Optional[int] = None
    condition: Optional[WeatherConditionInfo] = None
    temp_max_today: Optional[float] = None
    temp_min_today: Optional[float] = None
    precipitation_probability: Optional[int] = None


class HourlyForecastItem(BaseModel):
    time: str
    hour_label: str
    is_day: Optional[bool] = None
    temperature: Optional[float] = None
    apparent_temperature: Optional[float] = None
    relative_humidity: Optional[int] = None
    dew_point: Optional[float] = None
    precipitation_probability: Optional[int] = None
    precipitation: Optional[float] = None
    rain: Optional[float] = None
    showers: Optional[float] = None
    snowfall: Optional[float] = None
    weather_code: Optional[int] = None
    condition: Optional[WeatherConditionInfo] = None
    pressure_msl: Optional[float] = None
    surface_pressure: Optional[float] = None
    cloud_cover: Optional[int] = None
    visibility_km: Optional[float] = None
    et0: Optional[float] = None
    vpd_kpa: Optional[float] = None
    wind_speed: Optional[float] = None
    wind_direction: Optional[int] = None
    wind_direction_cardinal: Optional[str] = None
    wind_gusts: Optional[float] = None
    uv_index: Optional[float] = None
    direct_radiation: Optional[float] = None
    shortwave_radiation: Optional[float] = None
    soil_moisture_surface: Optional[float] = None  # 0-7 cm layer (m³/m³), model estimate
    soil_temperature_surface: Optional[float] = None  # 0 cm (°C)


class DailyForecastItem(BaseModel):
    date: str
    day_name: str
    formatted_date: str
    weather_code: Optional[int] = None
    condition: Optional[WeatherConditionInfo] = None
    temp_max: Optional[float] = None
    temp_min: Optional[float] = None
    apparent_temp_max: Optional[float] = None
    apparent_temp_min: Optional[float] = None
    sunrise: Optional[str] = None
    sunset: Optional[str] = None
    daylight_duration_hours: Optional[float] = None
    sunshine_duration_hours: Optional[float] = None
    uv_index_max: Optional[float] = None
    precipitation_sum: Optional[float] = None
    rain_sum: Optional[float] = None
    showers_sum: Optional[float] = None
    snowfall_sum: Optional[float] = None
    precipitation_hours: Optional[float] = None
    precipitation_probability_max: Optional[int] = None
    wind_speed_max: Optional[float] = None
    wind_gusts_max: Optional[float] = None
    wind_direction_dominant: Optional[int] = None
    wind_direction_cardinal: Optional[str] = None
    et0_fao_sum: Optional[float] = None
    shortwave_radiation_sum: Optional[float] = None


class SoilMoistureDepth(BaseModel):
    depth_label: str  # the model's own layers, e.g. "0–7 cm"
    depth_code: str
    moisture_m3m3: Optional[float] = None  # volumetric water content, model estimate


class SoilTemperatureDepth(BaseModel):
    depth_label: str
    temperature_c: Optional[float] = None


class AgriculturalWeather(BaseModel):
    et0_today_mm: Optional[float] = None
    et0_weekly_total_mm: Optional[float] = None
    et0_interpretation: Optional[str] = None
    et0_note: str = (
        "Reference evapotranspiration (ET₀, FAO-56 Penman-Monteith) is the water use of a short, well-watered grass. "
        "A crop uses Kc × ET₀, where Kc depends on the crop and its growth stage."
    )
    et0_trend: List[dict]  # [{date, day, et0, rain}] (values may be null)
    soil_moisture_levels: List[SoilMoistureDepth]
    soil_moisture_note: str
    soil_temperatures: List[SoilTemperatureDepth]
    current_vpd_kpa: Optional[float] = None
    vpd_status: Optional[str] = None
    vpd_explanation: Optional[str] = None
    vpd_trend: List[dict]  # [{time, vpd, temp}]


class WaterOutlook(BaseModel):
    """Weather-only rain versus reference evapotranspiration. Not irrigation advice: that needs the
    crop, its stage, the soil and the last irrigation (see the Moisture & irrigation page)."""
    hours_covered_48h: int
    hours_covered_72h: int
    rain_48h_mm: Optional[float] = None
    rain_72h_mm: Optional[float] = None
    et0_48h_mm: Optional[float] = None
    et0_72h_mm: Optional[float] = None
    balance_48h_mm: Optional[float] = Field(None, description="Rain minus ET₀ over the next 48 hours; negative = more evaporative demand than rain")
    balance_72h_mm: Optional[float] = None
    rain_probability_max_48h: Optional[int] = None
    rain_7d_mm: Optional[float] = None
    et0_7d_mm: Optional[float] = None
    dry_days_7d: Optional[int] = Field(None, description="Days in the next 7 (today included) with under 1 mm of rain; not necessarily consecutive")
    headline: str
    note: str = (
        "ET₀ is the water use of a reference grass, not of your crop. For a field's irrigation date and amount, "
        "use the Water & Irrigation page, which applies the FAO-56 water balance with the crop, growth stage, soil and your last irrigation."
    )


class WeatherAlert(BaseModel):
    id: str
    severity: str  # "advisory", "caution", "warning"
    category: str  # "rainfall", "temperature", "wind", "vpd", "humidity", "drought", "storm"
    title: str
    message: str
    recommendation: str
    time_window: str


class SolarConditions(BaseModel):
    sunrise: Optional[str] = None
    sunset: Optional[str] = None
    daylight_duration_hours: Optional[float] = None
    sunshine_duration_hours: Optional[float] = None
    uv_index_current: Optional[float] = None
    uv_index_max: Optional[float] = None
    direct_radiation_wm2: Optional[float] = None
    shortwave_radiation_wm2: Optional[float] = None
    diffuse_radiation_wm2: Optional[float] = None
    sun_position_percent: Optional[float] = None  # 0-100 % of daylight elapsed
    is_day: Optional[bool] = None


class WindConditions(BaseModel):
    speed_kmh: Optional[float] = None
    direction_degrees: Optional[int] = None
    cardinal_direction: Optional[str] = None
    gusts_kmh: Optional[float] = None
    wind_scale_description: Optional[str] = None  # Beaufort description
    hourly_trend: List[dict]  # [{time, speed, gusts, direction}]


class AtmosphericConditions(BaseModel):
    relative_humidity_percent: Optional[float] = None
    dew_point_c: Optional[float] = None
    apparent_temperature_c: Optional[float] = None
    surface_pressure_hpa: Optional[float] = None
    sea_level_pressure_hpa: Optional[float] = None
    cloud_cover_percent: Optional[int] = None
    visibility_km: Optional[float] = None
    vpd_kpa: Optional[float] = None
    vpd_status: Optional[str] = None


class TimelinePeriod(BaseModel):
    period: str  # "Morning", "Afternoon", "Evening", "Night"
    time_range: str
    temperature: Optional[float] = None
    condition: Optional[WeatherConditionInfo] = None
    precipitation_probability: Optional[int] = None
    rain_mm: Optional[float] = None
    relative_humidity: Optional[int] = None
    wind_speed: Optional[float] = None


class ModelMetadata(BaseModel):
    provider: str = "Open-Meteo"
    model_code: str
    primary_model: str
    grid_resolution: str
    model_note: Optional[str] = None
    elevation_m: Optional[float] = None
    latitude: float
    longitude: float
    timezone: str = "Asia/Kolkata"
    timezone_abbreviation: str = "IST"
    generation_time_ms: Optional[float] = None
    cached: bool = False
    fetched_at_ist: str


class LocationContext(BaseModel):
    field_id: Optional[str] = None
    field_name: Optional[str] = None
    village: Optional[str] = None
    tehsil: Optional[str] = None
    district: Optional[str] = None
    state: Optional[str] = None
    country: Optional[str] = None
    area_hectares: Optional[float] = None
    area_acres: Optional[float] = None
    latitude: float
    longitude: float


class WeatherResponse(BaseModel):
    location: LocationContext
    metadata: ModelMetadata
    today_summary: str
    current: CurrentWeather
    timeline: List[TimelinePeriod]
    hourly: List[HourlyForecastItem]
    daily: List[DailyForecastItem]
    agricultural: AgriculturalWeather
    water_outlook: WaterOutlook
    alerts: List[WeatherAlert]
    solar: SolarConditions
    wind: WindConditions
    atmospheric: AtmosphericConditions
