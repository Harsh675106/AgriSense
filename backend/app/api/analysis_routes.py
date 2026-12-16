import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.field import Field
from app.models.user import User
from app.services.analysis.crop_analysis_service import CropAnalysisService
from app.services.analysis.field_state import InsufficientDataError, UnsupportedRegionError
from app.services.analysis.moisture_analysis_service import MoistureAnalysisService
from app.services.season_service import SeasonService

router = APIRouter(prefix="/analysis", tags=["analysis"])


@router.get("/current-season")
async def get_current_season(date: str | None = None, current_user: User = Depends(get_current_user)):
    """Punjab calendar season for a date (default today)."""
    if date:
        try:
            datetime.date.fromisoformat(date)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="date must be YYYY-MM-DD") from exc
    return await SeasonService.get_current_season(for_date=date)


def _owned_field(payload: dict, db: Session, user: User) -> Field:
    field_id = (payload or {}).get("field_id")
    if not field_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="field_id is required.")
    field = db.query(Field).filter(Field.field_id == field_id).first()
    if not field:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Field with ID {field_id} not found.")
    if field.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You do not have permission to analyze this field.")
    return field


async def _run(coro):
    try:
        return await coro
    except UnsupportedRegionError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
    except InsufficientDataError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc


@router.post("/crop")
async def analyze_crop(payload: dict, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Current crop, crop cycle, previous crop and growth stage. Uses the field's saved boundary."""
    field = _owned_field(payload, db, current_user)
    return await _run(CropAnalysisService.analyze_field(field=field))


@router.post("/moisture")
async def analyze_moisture(payload: dict, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Crop water stress (with the field's own past years as baseline) and irrigation advice."""
    field = _owned_field(payload, db, current_user)
    return await _run(MoistureAnalysisService.analyze_field(field=field))


@router.post("/irrigation")
async def analyze_irrigation(payload: dict, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """FAO-56 irrigation advice only (quick to recompute after the farmer updates the last irrigation)."""
    field = _owned_field(payload, db, current_user)
    return await _run(MoistureAnalysisService.irrigation_only(field=field))
