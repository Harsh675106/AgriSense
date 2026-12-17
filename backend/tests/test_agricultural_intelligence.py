"""Punjab datasets tooling and the agricultural intelligence layer (offline).

Reference-data tests need the CSVs in backend/data and are skipped when they are absent.
"""
import json
from datetime import date, timedelta
from pathlib import Path

import pytest

from app.services.agricultural_intelligence import field_insights
from app.services.agricultural_intelligence.irrigation_advisory import advisory
from app.services.crop.crop_calendar import crop_params
from app.services.crop.crop_cycle import detect_cycles
from app.services.crop.crop_type import classify_cycle
from app.services.crop.growth_stage_service import crop_schedule, ndvi_cycle_stage
from app.services.gee.s2_cleaning import usable
from data_processing import datasets_dir
from data_processing.agricultural_data_validator import SCHEMAS, validate_row
from data_processing.district_mapping import boundary_version, canonical_district, district_at, is_district
from data_processing.duplicate_detection import duplicate_keys, identical_rows
from data_processing.fao56 import et0_penman_monteith
from data_processing.missing_value_analysis import missing_by_column

FIXTURES = Path(__file__).parent / "fixtures"
HAVE_DATASETS = (datasets_dir() / "punjab_district_crop_statistics.csv").exists()
needs_data = pytest.mark.skipif(not HAVE_DATASETS, reason="backend/data not present")


# ------------------------------------------------------------------------------------------ dataset tooling
def test_fao56_example_18_brussels():
    # FAO-56 Example 18: 6 July, 50 deg 48' N, 100 m, Tmax 21.5, Tmin 12.3, ea 1.409 kPa, u2 2.078 m/s, Rs 22.07 MJ -> 3.9 mm/day
    et0 = et0_penman_monteith(t_max=21.5, t_min=12.3, ea_kpa=1.409, u2_ms=2.078, rs_mj=22.07, lat_deg=50.8, doy=187, elevation_m=100)
    assert et0 == pytest.approx(3.9, abs=0.1)


def test_district_names_and_boundaries():
    assert canonical_district("Firozpur") == "Ferozepur"
    assert canonical_district("Mohali") == "Sahibzada Ajit Singh Nagar"
    assert canonical_district("nawanshahr") == "Shahid Bhagat Singh Nagar"
    assert is_district("Malerkotla") and not is_district("Karnal")
    # Tarn Taran's own figures start in 2006-07; Amritsar's earlier figures include it
    version = boundary_version("Amritsar", {"Tarn Taran": 2006}, 2000)
    assert "Tarn Taran" in version
    assert district_at(75.651, 30.246) in ("Sangrur", "Barnala")   # the test field between Sangrur and Barnala


def test_validator_flags_bad_values_and_duplicates():
    schema = SCHEMAS["weather_observations.csv"]
    good = {c: "" for c in schema.columns}
    good.update({"record_id": "WX-1", "state": "Punjab", "district": "Ludhiana", "district_code": "PB-LDH",
                 "observation_date": "2025-05-01", "latitude": "30.9", "longitude": "75.8", "temperature_min_c": "24",
                 "temperature_max_c": "41", "temperature_mean_c": "32.5", "relative_humidity_percentage": "30",
                 "rainfall_mm": "0", "data_provider": "NASA POWER", "source_url": "https://power.larc.nasa.gov/",
                 "data_type": "reanalysis", "last_updated": "2026-12-17"})
    assert not [m for level, m in validate_row(schema, good) if level == "error"]
    bad = dict(good, temperature_min_c="45", rainfall_mm="-3", district="Karnal")
    errors = [m for level, m in validate_row(schema, bad) if level == "error"]
    assert len(errors) >= 2
    rows = [good, dict(good), dict(good, record_id="WX-2")]
    assert duplicate_keys(rows, "record_id") == ["WX-1"]
    assert identical_rows(rows, ignore=("record_id",)) == 2
    assert missing_by_column(rows, ["rainfall_mm", "elevation_m"])["elevation_m"] == 100.0


# ------------------------------------------------------------------------------------------ field insights
def _state(field_id="FLD-2026-000002", confirmation=None, sowing=None, sowing_basis=None, crop=None, crop_basis=None, stage=None):
    obs = usable(json.loads((FIXTURES / f"s2_{field_id}.json").read_text())["observations"])
    cycles = detect_cycles(obs)
    district = "Ludhiana"
    detected = classify_cycle(cycles["current"], obs, district) if cycles.get("current") else None
    previous_crop = classify_cycle(cycles["previous"], obs, district) if cycles.get("previous") else None
    return {"today": date.fromisoformat(obs[-1]["date"]) + timedelta(days=1), "district": district, "clean": obs,
            "cycles": cycles, "detected": detected, "previous_crop": previous_crop,
            "confirmation": confirmation or {"status": "none"}, "crop": crop, "crop_basis": crop_basis,
            "sowing_date": sowing, "sowing_basis": sowing_basis,
            "stage": stage or {**ndvi_cycle_stage(cycles), "sowing_date": sowing, "days_since_sowing": None, "crop": crop},
            "awaiting": None}


def test_young_crop_gets_a_labelled_estimate_not_a_satellite_detection():
    ident = field_insights.crop_identification(_state())
    # the images alone cannot tell young Rabi crops apart ...
    assert ident["satellite"]["status"] == "insufficient_evidence"
    assert ident["satellite"]["label"] is None
    assert ident["district"]["expected_crop"] == "Wheat"
    # ... but the user always gets the best estimate, labelled with its basis and confidence
    overall = ident["overall"]
    assert overall["status"] == "estimated" and overall["label"] == "Wheat"
    assert overall["basis"] == "district_statistics" and overall["confidence"] == "Medium"
    assert "district statistics" in overall["text"]


def test_bare_field_reports_last_or_expected_crop():
    state = _state("FLD-2026-000001")
    if state["cycles"].get("current"):
        pytest.skip("fixture now shows a current crop")
    state["awaiting"] = {"in_sowing_period": True, "season": "Rabi", "headline": "Rabi sowing time",
                         "expected_crop": {"label": "Wheat", "probability": 0.95, "season": "Rabi", "basis_text": "95% of the area"}}
    overall = field_insights.crop_identification(state)["overall"]
    assert overall["status"] == "expected" and overall["label"] == "Wheat" and overall["confidence"] == "Low"
    state["awaiting"] = {"in_sowing_period": False, "expected_crop": {"label": "Paddy", "season": "Kharif"},
                         "next_sowing_period": {"text": "Kharif from 15 Apr"}}
    overall = field_insights.crop_identification(state)["overall"]
    assert overall["label"] is not None and overall["status"] in ("harvested", "expected")


def test_farmer_confirmation_wins_and_is_kept_separate():
    ident = field_insights.crop_identification(_state(confirmation={"status": "valid", "crop": "Wheat", "sowing_date": "2026-11-14"}))
    assert ident["overall"] == {**ident["overall"], "status": "confirmed", "label": "Wheat", "basis": "farmer_confirmed"}
    assert ident["farmer"]["status"] == "confirmed"
    assert ident["satellite"]["status"] == "insufficient_evidence"   # still reported on its own


def test_stage_outlook_gives_dates_and_next_stage():
    params = crop_params("Wheat")
    state = _state(crop="Wheat", crop_basis="farmer_confirmed", sowing="2026-11-14", sowing_basis="farmer")
    days = (state["today"] - date(2026, 11, 14)).days
    state["stage"] = {"stage": "Crown root initiation (CRI)", "crop": "Wheat", "crop_basis": "farmer_confirmed",
                      "sowing_date": "2026-11-14", "sowing_date_basis": "farmer", "days_since_sowing": days,
                      "adjusted_days": days * 0.9, "thermal_time": {"ratio": 0.9}, "schedule": crop_schedule(params)}
    out = field_insights.stage_outlook(state)
    assert out["status"] == "supported"
    assert out["current_stage"]["expected_start"] <= state["today"].isoformat() <= out["current_stage"]["expected_end"]
    assert out["next_stage"]["expected_start"] > out["current_stage"]["expected_start"]
    assert out["confidence"] == "High"


def test_stage_outlook_explains_estimates_in_plain_words():
    params = crop_params("Wheat")
    state = _state(crop="Wheat", crop_basis="district_statistics", sowing="2026-11-20", sowing_basis="satellite_estimate")
    days = (state["today"] - date(2026, 11, 20)).days
    state["stage"] = {"stage": "Crown root initiation (CRI)", "crop": "Wheat", "crop_basis": "district_statistics",
                      "sowing_date": "2026-11-20", "sowing_date_basis": "satellite_estimate", "days_since_sowing": days,
                      "adjusted_days": days, "thermal_time": {"ratio": 1.0}, "schedule": crop_schedule(params)}
    out = field_insights.stage_outlook(state)
    assert "district statistics" in out["reason"] and "satellite green-up" in out["reason"]
    assert "district_statistics" not in out["reason"] and "satellite_estimate" not in out["reason"]
    assert out["confidence"] != "High"


def test_stage_outlook_without_crop_is_not_confirmed():
    out = field_insights.stage_outlook(_state())
    assert out["status"] == "not_confirmed"
    assert out["current_stage"] is None and "crop" in out["reason"]


def test_delayed_emergence_flagged_when_sown_long_ago_but_bare():
    # FLD-2026-000001's recorded series ends bare after an October harvest
    state = _state("FLD-2026-000001")
    if state["cycles"].get("current"):
        pytest.skip("fixture now shows a current crop")
    sow = (date.fromisoformat(state["clean"][-1]["date"]) - timedelta(days=50)).isoformat()
    state.update(sowing_date=sow, sowing_basis="farmer")
    out = field_insights.detect_anomalies(state)
    kinds = [a["type"] for a in out["anomalies"]]
    assert "delayed_emergence" in kinds
    a = out["anomalies"][kinds.index("delayed_emergence")]
    assert a["observed"] and a["expected"] and a["next_action"] and a["causes_note"].startswith("Possible causes")
    assert {c["type"] for c in out["checks"]} >= {"delayed_emergence", "ndvi_decline", "moisture_stress", "unexpected_growth",
                                                   "early_harvest", "stage_delay", "unusual_duration"}


def test_no_anomalies_without_evidence():
    out = field_insights.detect_anomalies(_state())
    assert all(a["type"] != "delayed_emergence" for a in out["anomalies"])


# ------------------------------------------------------------------------------------------ irrigation advisory
def _irrigation(status, rain=(0, 0, 0), prob=80, in_days=None, net=None, balance=True):
    today = date(2026, 12, 17)
    daily = [{"date": (today + timedelta(days=i)).isoformat(), "forecast": True, "rain_mm": r, "rain_probability_pct": prob}
             for i, r in enumerate(rain)]
    out = {"status": status, "headline": f"{status} headline", "daily": daily}
    if balance:
        out["water_balance"] = {"depletion_mm": 40, "raw_mm": 45, "taw_mm": 90, "ks": 1.0, "as_of": "2026-12-16"}
    if in_days is not None:
        out["recommendation"] = {"in_days": in_days, "net_mm": net, "gross_mm": round(net / 0.6) if net else None}
    return out


def _stress(ndmi_level=None, vhi_level=None):
    comps = []
    if ndmi_level is not None:
        comps.append({"key": "ndmi_percentile", "available": True, "level": ndmi_level})
    if vhi_level is not None:
        comps.append({"key": "vhi", "available": True, "level": vhi_level})
    return {"applicable": True, "components": comps, "decidedBy": "satellite", "confidence": {"level": "Medium"}}


def test_advisory_categories():
    assert advisory(_irrigation("irrigate_now", in_days=0, net=42), _stress(0))["category"] == "irrigation_may_be_required"
    assert advisory(_irrigation("irrigate_soon", rain=(0, 15, 5), in_days=1, net=40), _stress(0), "2026-12-17")["category"] == "rainfall_expected_reassess"
    assert advisory(_irrigation("irrigate_soon", in_days=5, net=40), _stress(0))["category"] == "monitor"
    assert advisory(_irrigation("not_needed"), _stress(0, 1))["category"] == "no_immediate_irrigation"
    assert advisory(_irrigation("not_needed"), _stress(3, 4))["category"] == "field_inspection"
    assert advisory(_irrigation("water_use_only", balance=False), _stress(2, 2))["category"] == "possible_water_stress"
    assert advisory(_irrigation("water_use_only", balance=False), _stress(4, 3))["category"] == "field_inspection"
    assert advisory(_irrigation("paddy_ponding", balance=False), None)["category"] == "monitor"
    assert advisory(_irrigation("no_crop", balance=False), {"applicable": False})["category"] == "no_immediate_irrigation"


def test_advisory_amount_only_from_soil_water_balance():
    now = advisory(_irrigation("irrigate_now", in_days=0, net=42), _stress(0))
    assert now["amount"]["net_mm"] == 42 and "FAO-56" in now["amount"]["basis"]
    # severe satellite stress without a water balance: inspect, never an amount
    sat_only = advisory(_irrigation("water_use_only", balance=False), _stress(4, 4))
    assert sat_only["amount"] is None and sat_only["root_zone"]["available"] is False
    assert sat_only["vegetation_stress"]["level_index"] == 4


# ------------------------------------------------------------------------------------------ reference data
@needs_data
def test_district_overview_ludhiana():
    from app.services.agricultural_intelligence import reference
    ov = reference.district_overview("ludhiana")
    rabi, kharif = ov["seasons"]["Rabi"], ov["seasons"]["Kharif"]
    assert rabi["crops"][0]["crop"] == "Wheat" and rabi["crops"][0]["share_pct"] > 80
    assert kharif["crops"][0]["crop"] == "Rice"
    assert any(w["crop"] == "Wheat" for w in ov["sowing_windows"])
    assert ov["soil"]["points"] > 100
    assert len(ov["weather_climatology"]["months"]) == 12


@needs_data
def test_reference_lookups():
    from app.services.agricultural_intelligence import reference
    cal = reference.crop_calendar("Wheat")
    assert cal["count"] > 10 and all(w["crop"] == "Wheat" for w in cal["windows"])
    stats = reference.crop_statistics(district="Bathinda", crop="Cotton (lint)", season="Kharif")
    assert stats["count"] >= 20 and all(r["area_ha"] is None or r["area_ha"] >= 0 for r in stats["records"])
    near = reference.soil_at(30.90, 75.85)
    assert near is None or near["distance_km"] <= 3
    with pytest.raises(reference.UnknownDistrict):
        reference.soil_summary("Karnal")
