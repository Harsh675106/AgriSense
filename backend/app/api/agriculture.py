"""Punjab agricultural intelligence API (/api/agriculture/...).

Reference data (districts, crops, calendar, statistics, soil, weather history, data quality) comes from the
datasets in backend/data and needs no login. Field endpoints (growth stage, crop prediction, irrigation
advisory, anomalies, historical comparison) need login and the field's owner, like /api/analysis.
"""
from __future__ import annotations

import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.analysis_routes import _run
from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.field import Field
from app.models.user import User
from app.services.agricultural_intelligence import field_insights, history, reference
from app.services.agricultural_intelligence.datasets import DatasetUnavailable
from app.services.agricultural_intelligence.datasets import status as dataset_status
from app.services.agricultural_intelligence.irrigation_advisory import advisory
from app.services.analysis.field_state import build_field_state
from app.services.analysis.moisture_analysis_service import MoistureAnalysisService, _with_farm_info

router = APIRouter(prefix="/agriculture", tags=["Punjab agricultural intelligence"])


def _data(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except DatasetUnavailable as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except reference.UnknownDistrict as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


def _date(value: Optional[str], name: str) -> Optional[str]:
    if value is None:
        return None
    try:
        return datetime.date.fromisoformat(value).isoformat()
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"{name} must be YYYY-MM-DD") from exc


# ------------------------------------------------------------------------------------------- reference data
@router.get("/datasets")
async def datasets():
    """Which Punjab dataset files this server has."""
    return dataset_status()


@router.get("/districts")
async def districts():
    """Punjab's 23 districts with codes, formation history and statistics coverage."""
    return {"districts": _data(reference.districts)}


@router.get("/districts/{district}/overview")
async def district_overview(district: str):
    """Main Kharif/Rabi crops, area trends, sowing windows, soil and weather climate of one district."""
    return _data(reference.district_overview, district)


@router.get("/crops")
async def crops():
    return _data(reference.crops)


@router.get("/crop-calendar")
async def crop_calendar(crop: Optional[str] = None, season: Optional[str] = None):
    """PAU sowing windows and stage days (state-wide recommendations)."""
    return _data(reference.crop_calendar, crop, season)


@router.get("/crop-statistics")
async def crop_statistics(district: Optional[str] = None, crop: Optional[str] = None, season: Optional[str] = None,
                          from_year: Optional[int] = Query(None, ge=1997, le=2100)):
    """Official district area / production / yield (DES APY, UPAg), as published per year."""
    if not (district or crop):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Give a district or a crop.")
    return _data(reference.crop_statistics, district, crop, season, from_year)


@router.get("/soil")
async def soil(district: Optional[str] = None, latitude: Optional[float] = Query(None, ge=-90, le=90),
               longitude: Optional[float] = Query(None, ge=-180, le=180)):
    """District soil summary, or the nearest soil-map point (within 3 km) to a location."""
    if latitude is not None and longitude is not None:
        point = _data(reference.soil_at, latitude, longitude)
        if point is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No soil-map point within 3 km (outside Punjab cropland coverage).")
        return point
    if not district:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Give a district or latitude and longitude.")
    return _data(reference.soil_summary, district)


@router.get("/weather")
async def weather(district: str, start: Optional[str] = None, end: Optional[str] = None, climatology: bool = False):
    """Historical daily weather of a district (NASA POWER reanalysis), or its monthly climate.
    The 7-day forecast is /api/weather/forecast (Open-Meteo), kept separate on purpose."""
    if climatology:
        return _data(reference.weather_climatology, district)
    return _data(reference.weather_history, district, _date(start, "start"), _date(end, "end"))


@router.get("/data-quality")
async def data_quality():
    """Validation report of the datasets and the model evaluation report."""
    return _data(reference.data_quality)


# ------------------------------------------------------------------------------------------- field endpoints
def _owned(field_id: str, db: Session, user: User) -> Field:
    field = db.query(Field).filter(Field.field_id == field_id).first()
    if not field:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Field with ID {field_id} not found.")
    if field.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You do not have permission to analyze this field.")
    return field


@router.get("/fields/{field_id}/crop-prediction")
async def crop_prediction(field_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Satellite-detected crop, district-expected crop and farmer-confirmed crop, kept apart."""
    state = await _run(build_field_state(_owned(field_id, db, user)))
    return {"field_id": field_id, "analysisDate": state["today"].isoformat(), **field_insights.crop_identification(state)}


@router.get("/fields/{field_id}/growth-stage")
async def growth_stage(field_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Current stage, its expected dates, next stage and the satellite check."""
    state = await _run(build_field_state(_owned(field_id, db, user)))
    return {"field_id": field_id, "analysisDate": state["today"].isoformat(), **field_insights.stage_outlook(state)}


@router.get("/fields/{field_id}/anomalies")
async def anomalies(field_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    state = await _run(build_field_state(_owned(field_id, db, user)))
    return {"field_id": field_id, "analysisDate": state["today"].isoformat(), **field_insights.detect_anomalies(state)}


@router.get("/fields/{field_id}/historical-comparison")
async def historical_comparison(field_id: str, years: int = Query(3, ge=1, le=5), db: Session = Depends(get_db),
                                user: User = Depends(get_current_user)):
    """The current crop cycle against the same season in earlier years (Sentinel-2), aligned by crop age."""
    state = await _run(build_field_state(_owned(field_id, db, user)))
    return {"field_id": field_id, **(await _run(history.historical_comparison(field_id, state, years)))}


@router.get("/fields/{field_id}/irrigation-advisory")
async def irrigation_advisory(field_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Decision category from water stress and the FAO-56 balance (runs the full water analysis)."""
    field = _owned(field_id, db, user)
    state = _with_farm_info(field, await _run(build_field_state(field)))
    result = await _run(MoistureAnalysisService.build_response(field, state))
    return {"field_id": field_id, "analysisDate": state["today"].isoformat(),
            **(result.get("irrigation") or {}).get("advisory", advisory(result.get("irrigation") or {}, result, state["today"].isoformat()))}
