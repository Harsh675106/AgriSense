"""FAO-56 crop coefficients, root depth, soil water and the irrigation water balance."""
import asyncio
from datetime import date, timedelta

import pytest

from app.services.crop import crop_calendar as cc
from app.services.crop.thermal_time import daily_gdd
from app.services.gee.soil_service import available_water_mm, saxton_rawls
from app.services.irrigation import irrigation_service as irr

WHEAT = cc.crop_params("wheat")
TODAY = date(2026, 12, 16)
# Uniform loam-like profile: 0.15 m3/m3 available water = 150 mm per metre
PROFILE = [{"depth_cm": d, "fc": 0.30, "wp": 0.15} for d in (0, 5, 15, 30, 60, 100, 200)]
SOIL = {"profile": PROFILE, "texture_topsoil": "Loam", "source": "test", "note": None}


# ------------------------------------------------------------------ crop calendar
def test_kc_curve_follows_fao56_table_12():
    l_ini, l_dev, l_mid, l_late = WHEAT["fao_stages"]
    assert cc.fao_stage_and_kc(WHEAT, 10) == ("Initial", 0.30)
    stage, kc = cc.fao_stage_and_kc(WHEAT, l_ini + l_dev / 2)
    assert stage == "Crop development" and kc == pytest.approx((0.30 + 1.15) / 2)
    assert cc.fao_stage_and_kc(WHEAT, l_ini + l_dev + 1) == ("Mid-season", 1.15)
    stage, kc = cc.fao_stage_and_kc(WHEAT, l_ini + l_dev + l_mid + l_late)
    assert stage == "Late season" and kc == pytest.approx(0.30)


def test_root_depth_grows_with_kc_to_spring_wheat_maximum():
    assert cc.root_depth_m(WHEAT, 0) == pytest.approx(0.15)
    assert cc.root_depth_m(WHEAT, 35) == pytest.approx(0.15 + 0.85 * 0.5)
    assert cc.root_depth_m(WHEAT, 50) == pytest.approx(1.0)
    assert cc.root_depth_m(WHEAT, 140) == pytest.approx(1.0)


def test_agronomic_stage_and_next_stage():
    name, upcoming = cc.agronomic_stage(WHEAT, 30)
    assert name == "Tillering"
    assert upcoming == ("Jointing / stem elongation", 25)


def test_crop_names_are_normalised():
    assert cc.canonical_crop("rice") == "Paddy"
    assert cc.canonical_crop(" Raya ") == "Mustard"
    assert cc.crop_params("unknown crop") is None


def test_growing_degree_days():
    assert daily_gdd(20, 6, base=0, cap=30) == 13
    assert daily_gdd(35, 20, base=10, cap=30) == 15       # Tmax capped at 30
    assert daily_gdd(8, 2, base=10, cap=30) == 0          # below base
    assert daily_gdd(None, 5, base=0, cap=30) is None     # missing stays missing


# ------------------------------------------------------------------ soil water
def test_saxton_rawls_loam():
    fc, wp = saxton_rawls(40, 20, 2.5)
    assert 0.25 < fc < 0.35 and 0.10 < wp < 0.18 and fc > wp


def test_available_water_integrates_profile():
    assert available_water_mm(PROFILE, 1.0) == pytest.approx(150.0)
    assert available_water_mm(PROFILE, 0.5) == pytest.approx(75.0)


def test_effective_rain_and_canopy_cover():
    assert irr.effective_rain(0.5, 3.0) == 0.0     # < 0.2 x ET0 evaporates
    assert irr.effective_rain(10.0, 3.0) == 10.0
    assert irr.effective_rain(None, 3.0) == 0.0
    assert irr.canopy_cover(0.15) == 0.0 and irr.canopy_cover(0.90) == 1.0
    assert irr.canopy_cover(None) is None


# ------------------------------------------------------------------ irrigation advice
def _weather_rows(past_days, rain=None, et0=4.0):
    rain = rain or {}
    start = TODAY - timedelta(days=past_days)
    rows = []
    for i in range(past_days + irr.FORECAST_DAYS + 1):
        day = (start + timedelta(days=i)).isoformat()
        rows.append({"date": day, "et0_fao_evapotranspiration": et0, "precipitation_sum": rain.get(day, 0.0),
                     "precipitation_probability_max": 80 if day in rain else 5})
    return rows


def _advice(monkeypatch, *, crop="Wheat", basis="farmer_confirmed", sow_days=60, last_irr_days=None,
            rain=None, method="flood", status="growing", harvest_days=None, sowing_context=None):
    async def fake_weather(lat, lon, past_days):
        return _weather_rows(past_days, rain), "test model"

    monkeypatch.setattr(irr, "_weather", fake_weather)
    sowing = TODAY - timedelta(days=sow_days)
    stage = {"sowing_date": sowing.isoformat(), "adjusted_days": sow_days, "thermal_time": {"ratio": 1.0},
             "stage": "Jointing / stem elongation", "critical_stage": False}
    return asyncio.run(irr.irrigation_advice(
        latitude=30.7, longitude=76.1, area_m2=10000, crop=crop, crop_basis=basis, stage=stage,
        cycle_result={"status": status, "status_text": "test",
                      "previous": {"harvest_date": (TODAY - timedelta(days=harvest_days)).isoformat()} if harvest_days is not None else None},
        latest_ndvi=0.7, soil=SOIL,
        last_irrigation_date=(TODAY - timedelta(days=last_irr_days)).isoformat() if last_irr_days is not None else None,
        irrigation_method=method, today=TODAY, sowing_context=sowing_context,
    ))


def test_no_last_irrigation_gives_water_use_only_and_no_soil_claim(monkeypatch):
    out = _advice(monkeypatch, last_irr_days=None)
    assert out["status"] == "water_use_only"
    assert "last irrigation date" in out["inputs_missing"]
    assert "water_balance" not in out
    assert out["headline"].startswith("Estimated crop water use")


def test_mid_season_wheat_balance_gives_irrigation_date_and_amount(monkeypatch):
    # day 60: Kc 1.15, ETc 4.6 mm/day, Zr 1.0 m -> TAW 150 mm, p = 0.55 + 0.04 (5 - 4.6) = 0.566 -> RAW ~85 mm
    out = _advice(monkeypatch, sow_days=60, last_irr_days=14)
    assert out["water_balance"]["taw_mm"] == 150
    assert out["water_balance"]["raw_mm"] == pytest.approx(85, abs=1)
    # 13 past days (days 47-59; today counts as forecast). Days 47-49 are still crop development:
    # Kc 1.065, 1.093, 1.122 -> 4.26 + 4.37 + 4.49 mm, then 10 x 4.6 mm = 59.1 mm
    assert out["water_balance"]["depletion_mm"] == pytest.approx(59.1, abs=0.2)
    assert out["status"] == "irrigate_soon"
    rec = out["recommendation"]
    assert rec["in_days"] == 5                     # 59.1 + 6 x 4.6 = 86.7 >= RAW on the 6th forecast day (today + 5)
    assert rec["net_mm"] == pytest.approx(87, abs=1)
    assert rec["gross_mm"] == pytest.approx(rec["net_mm"] / 0.60, abs=1)
    assert rec["litres"] == pytest.approx(rec["gross_mm"] * 10000, rel=0.01)


def test_heavy_rain_refills_the_root_zone(monkeypatch):
    rain = {(TODAY - timedelta(days=2)).isoformat(): 80.0}
    out = _advice(monkeypatch, sow_days=60, last_irr_days=14, rain=rain)
    # depletion after the rain restarts from zero: only 1 day of use since
    assert out["water_balance"]["depletion_mm"] < 10
    assert out["status"] == "not_needed"


def test_unconfirmed_crop_without_sowing_date_never_gets_a_soil_balance(monkeypatch):
    async def fake_weather(lat, lon, past_days):
        return _weather_rows(past_days), "test model"

    monkeypatch.setattr(irr, "_weather", fake_weather)
    out = asyncio.run(irr.irrigation_advice(
        latitude=30.7, longitude=76.1, area_m2=10000, crop="Wheat", crop_basis="district_statistics", stage=None,
        cycle_result={"status": "growing"}, latest_ndvi=0.6, soil=SOIL, last_irrigation_date=None,
        irrigation_method=None, today=TODAY,
    ))
    assert out["status"] == "water_use_only"
    assert "crop and sowing date" in out["inputs_missing"]
    assert out["water_use"]["kc_basis"].startswith("estimated from green canopy cover")


def test_wheat_crown_root_initiation_rule(monkeypatch):
    # sown 21 days ago, only the pre-sowing irrigation given: first irrigation is due whatever the soil water
    out = _advice(monkeypatch, sow_days=21, last_irr_days=25)
    assert out["status"] == "irrigate_now"
    assert "crown root initiation" in out["headline"]


def test_paddy_follows_ponding_rules(monkeypatch):
    out = _advice(monkeypatch, crop="Paddy", sow_days=40, last_irr_days=3)
    assert out["status"] == "paddy_ponding"
    assert "alternate wetting and drying" in out["headline"]


def test_harvested_field_needs_no_irrigation(monkeypatch):
    # the confirmed crop was sown 60 days ago and the satellite saw it harvested 10 days ago
    out = _advice(monkeypatch, status="harvested", harvest_days=10)
    assert out["status"] == "no_crop"


def test_crop_the_farmer_sowed_after_the_harvest_gets_advice(monkeypatch):
    # sown 10 days ago, after the harvest 30 days ago: not visible yet, but the farmer told us
    out = _advice(monkeypatch, status="harvested", harvest_days=30, sow_days=10)
    assert out["status"] == "water_use_only"
    assert out["first_irrigation"]["state"] == "upcoming"
    assert out["first_irrigation"]["from"] == (TODAY + timedelta(days=8)).isoformat()   # day 18 after sowing
    assert out["headline"].startswith("First irrigation due")


def test_young_wheat_without_last_irrigation_gets_first_irrigation_dates(monkeypatch):
    out = _advice(monkeypatch, sow_days=20, last_irr_days=None)
    assert out["first_irrigation"]["state"] == "due_now"
    assert out["headline"].startswith("If not yet done, give the first irrigation now")


def test_bare_field_in_sowing_time_gets_sowing_advice_not_a_dead_end(monkeypatch):
    ctx = {
        "in_sowing_period": True,
        "season": "Rabi",
        "sowing_period": {"start_date": "2026-10-15", "end_date": "2026-12-31", "text": "Rabi sowing time"},
        "likely_sown_after": (TODAY - timedelta(days=30)).isoformat(),
        "visibility_text": "test",
        "expected_crop": {"label": "Wheat", "probability": 0.977, "basis": "district_statistics",
                          "basis_text": "97.7% of Ludhiana's Rabi crop area is wheat", "alternatives": [], "season": "Rabi"},
        "headline": "Rabi sowing time: no crop is visible on the field yet.",
    }
    out = _advice(monkeypatch, crop=None, basis=None, status="harvested", harvest_days=40, sowing_context=ctx)
    assert out["status"] == "sowing_period"
    assert out["crop"] == "Wheat" and out["crop_basis"] == "district_statistics" and out["crop_probability"] == 0.977
    rows = out["first_irrigation_by_sowing_date"]
    assert rows and rows[0]["sown_from"] == ctx["likely_sown_after"]
    assert any(r["state"] == "due_now" for r in rows) and rows[-1]["state"] == "upcoming"
    assert out["pre_sowing"]["net_mm"] > 0 and out["pre_sowing"]["method"] == "Flood / furrow"
    assert out["pre_sowing"]["gross_mm"] == round(out["pre_sowing"]["net_mm"] / 0.60)
    assert out["water_use"]["kc_today"] == 0.30          # FAO-56 initial Kc for just-sown wheat
    assert "sowing date" in out["inputs_missing"]
    assert "If you have sown wheat" in out["headline"]


def test_bare_field_outside_sowing_time_says_when_the_next_season_starts(monkeypatch):
    ctx = {
        "in_sowing_period": False,
        "next_sowing_period": {"season": "Kharif", "start_date": "2027-04-15", "in_days": 45, "text": "Kharif sowing time"},
        "expected_crop": {"label": "Paddy", "probability": 0.98, "basis": "district_statistics",
                          "basis_text": "98% of the district's Kharif crop area is paddy", "alternatives": [], "season": "Kharif"},
        "headline": "No crop on the field now. The next sowing period (Kharif) starts in about 45 days.",
    }
    out = _advice(monkeypatch, crop=None, basis=None, status="harvested", harvest_days=40, sowing_context=ctx)
    assert out["status"] == "no_crop"
    assert out["headline"] == ctx["headline"]
    assert "Kharif sowing time" in out["reasons"]


def test_advice_on_an_unconfirmed_crop_states_its_assumption(monkeypatch):
    out = _advice(monkeypatch, basis="district_statistics", sow_days=60, last_irr_days=14)
    assert out["reasons"][0].startswith("This advice assumes the crop is wheat (from district statistics)")
    confirmed = _advice(monkeypatch, basis="farmer_confirmed", sow_days=60, last_irr_days=14)
    assert "assumption" not in confirmed
