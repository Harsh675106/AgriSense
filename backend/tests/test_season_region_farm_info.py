"""Punjab season calendar, the Punjab-only check, and farm-info validation."""
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException

from app.api.fields import update_farm_info
from app.schemas.field import FarmInfoUpdate
from app.services.analysis.field_state import UnsupportedRegionError, ensure_supported_region
from app.services.season_service import SeasonService


@pytest.mark.parametrize("day,season_type,name", [
    (date(2026, 6, 1), "Kharif", "Kharif 2026"),
    (date(2026, 10, 31), "Kharif", "Kharif 2026"),
    (date(2026, 11, 1), "Rabi", "Rabi 2026-27"),
    (date(2026, 12, 16), "Rabi", "Rabi 2026-27"),
    (date(2027, 3, 31), "Rabi", "Rabi 2026-27"),
    (date(2027, 4, 1), "Zaid", "Rabi harvest / Zaid 2027"),
    (date(2027, 5, 31), "Zaid", "Rabi harvest / Zaid 2027"),
])
def test_season_calendar_edges(day, season_type, name):
    season = SeasonService.season_for(day)
    assert season["season_type"] == season_type
    assert season["season_name"] == name


def _square(lon, lat, d=0.002):
    return {"type": "Polygon", "coordinates": [[[lon, lat], [lon + d, lat], [lon + d, lat + d], [lon, lat + d], [lon, lat]]]}


def test_punjab_field_is_supported():
    assert ensure_supported_region(_square(75.650, 30.245))["district"] == "Barnala"


@pytest.mark.parametrize("lon,lat", [(76.98, 29.39), (77.21, 28.61), (-93.6, 41.6)])  # Haryana, Delhi, Iowa
def test_fields_outside_punjab_are_refused(lon, lat):
    with pytest.raises(UnsupportedRegionError, match="Punjab"):
        ensure_supported_region(_square(lon, lat))


# ------------------------------------------------------------------ farm info
def _db_with(field):
    db = MagicMock()
    db.query.return_value.filter.return_value.first.return_value = field
    return db


def _field():
    return SimpleNamespace(user_id=1, confirmed_crop=None, sowing_date=None, irrigation_method=None,
                           last_irrigation_date=None, farm_info_updated_at=None)


def test_farm_info_rejects_unknown_crop():
    with pytest.raises(HTTPException) as err:
        update_farm_info("FLD-1", FarmInfoUpdate(confirmed_crop="Banana"), _db_with(_field()), SimpleNamespace(id=1))
    assert err.value.status_code == 422


def test_farm_info_rejects_future_and_old_dates():
    today = datetime.now(timezone.utc).date()
    for bad in (today + timedelta(days=1), today - timedelta(days=401)):
        with pytest.raises(HTTPException) as err:
            update_farm_info("FLD-1", FarmInfoUpdate(sowing_date=bad), _db_with(_field()), SimpleNamespace(id=1))
        assert err.value.status_code == 422


def test_farm_info_rejects_other_users_field():
    with pytest.raises(HTTPException) as err:
        update_farm_info("FLD-1", FarmInfoUpdate(confirmed_crop="Wheat"), _db_with(_field()), SimpleNamespace(id=2))
    assert err.value.status_code == 403


def test_farm_info_rejects_unknown_irrigation_method():
    with pytest.raises(ValueError):
        FarmInfoUpdate(irrigation_method="bucket")


def test_farm_info_saves_canonical_crop(monkeypatch):
    import app.api.fields as fields_api

    monkeypatch.setattr(fields_api, "format_field_db_to_response", lambda f: f)
    field = _field()
    saved = update_farm_info("FLD-1", FarmInfoUpdate(confirmed_crop="rice", irrigation_method="drip"),
                             _db_with(field), SimpleNamespace(id=1))
    assert saved.confirmed_crop == "Paddy"
    assert saved.irrigation_method == "drip"
    assert saved.sowing_date is None          # keys not sent are kept
    assert saved.farm_info_updated_at is not None
