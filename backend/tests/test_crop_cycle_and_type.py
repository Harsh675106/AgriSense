"""Crop cycles and crop type on recorded Sentinel-2 series of the two saved fields.

FLD-2026-000002 (Ratanheri, Khanna, Ludhiana): paddy harvested in October, new Rabi crop since mid-November.
This is the field that used to be reported as "Paddy 99%, Flowering".
FLD-2026-000001 (between Sangrur and Barnala): harvested in October, no crop since.
"""
import json
from pathlib import Path

import pytest

from app.services.crop.crop_cycle import detect_cycles, median3, season_for, smooth_ndvi
from app.services.crop.crop_type import classify_cycle
from app.services.gee.s2_cleaning import usable

FIXTURES = Path(__file__).parent / "fixtures"


def _load(field_id):
    return usable(json.loads((FIXTURES / f"s2_{field_id}.json").read_text())["observations"])


@pytest.fixture(scope="module")
def ratanheri():
    obs = _load("FLD-2026-000002")
    return obs, detect_cycles(obs)


def test_current_cycle_is_the_new_rabi_crop(ratanheri):
    _, result = ratanheri
    assert result["status"] == "growing"
    current = result["current"]
    assert current["ongoing"] is True
    assert "2026-11-08" <= current["greenup_start_date"] <= "2026-11-18"
    assert current["season"] == "Rabi"
    assert current["age_days"] < 45


def test_previous_cycle_is_the_kharif_crop(ratanheri):
    _, result = ratanheri
    previous = result["previous"]
    assert previous["season"] == "Kharif"
    assert "2026-08-01" <= previous["peak_date"] <= "2026-09-30"
    assert "2026-10-01" <= previous["harvest_date"] <= "2026-11-15"


def test_young_rabi_crop_in_ludhiana_is_wheat_from_statistics_and_needs_confirmation(ratanheri):
    obs, result = ratanheri
    crop = classify_cycle(result["current"], obs, "Ludhiana")
    assert crop["label"] == "Wheat"
    assert crop["basis"] == "district_statistics"
    assert crop["probability"] == pytest.approx(0.977, abs=0.01)
    assert crop["needs_confirmation"] is True
    assert crop["evidence"] == []


def test_previous_kharif_crop_uses_satellite_evidence(ratanheri):
    obs, result = ratanheri
    crop = classify_cycle(result["previous"], obs, "Ludhiana")
    assert crop["label"] == "Paddy"
    assert crop["basis"] == "satellite_and_statistics"
    assert crop["probability"] > 0.95


def test_harvested_field_has_no_current_crop():
    result = detect_cycles(_load("FLD-2026-000001"))
    assert result["status"] == "harvested"
    assert result["current"] is None
    assert "2026-10-01" <= result["previous"]["harvest_date"] <= "2026-10-31"


def test_zaid_season_has_no_statistics_so_crop_is_not_guessed():
    cycle = {"season": "Zaid", "season_basis": "crop emerged in March"}
    crop = classify_cycle(cycle, [], "Ludhiana")
    assert crop["label"] is None
    assert crop["status"] == "not_determinable"
    assert crop["needs_confirmation"] is True


def test_too_few_images_is_insufficient_data():
    result = detect_cycles([{"date": "2026-12-01", "NDVI": 0.5}, {"date": "2026-12-06", "NDVI": 0.6}])
    assert result["status"] == "insufficient_data"
    assert result["current"] is None


def test_bare_field_is_no_crop():
    obs = [{"date": f"2026-{m:02d}-{d:02d}", "NDVI": 0.15, "NDWI": -0.3} for m in (9, 10, 11) for d in (1, 11, 21)]
    assert detect_cycles(obs)["status"] == "no_crop"


@pytest.mark.parametrize("emergence,season", [
    ("2026-06-25", "Kharif"), ("2026-09-30", "Kharif"), ("2026-10-15", "Rabi"),
    ("2027-01-10", "Rabi"), ("2027-03-20", "Zaid"),
])
def test_season_from_emergence_month(emergence, season):
    assert season_for(emergence, None)[0] == season


def test_smoothing_removes_a_single_spike():
    assert median3([0.5, 0.9, 0.52, 0.54]) == [0.5, 0.52, 0.54, 0.54]
    dates = ["2026-11-01", "2026-11-06", "2026-11-11", "2026-11-16", "2026-11-21"]
    smoothed = smooth_ndvi(dates, [0.30, 0.35, 0.90, 0.45, 0.50])
    assert max(smoothed) < 0.6


def _synthetic(points):
    from datetime import date, timedelta
    start = date(2026, 9, 1)
    return [
        {"date": (start + timedelta(days=d)).isoformat(), "NDVI": v, "NDMI": 0.0, "NDWI": -0.3, "EVI": v * 0.7,
         "valid_pct": 100.0, "tiles": 1, "outlier": False, "outlier_reason": None}
        for d, v in points
    ]


def test_young_crop_that_levels_off_is_not_called_peak():
    # bare soil, fast green-up from day 80, then NDVI flat at 0.42 for three weeks: about a month after green-up
    points = [(d, 0.16) for d in range(0, 80, 5)]
    points += [(82, 0.26), (84, 0.34), (86, 0.40)] + [(d, 0.42) for d in range(88, 108, 2)]
    result = detect_cycles(_synthetic(points))
    assert result["current"]["age_days"] < 35
    assert result["status"] == "growing"
    assert "levelled off" in result["status_text"]


def test_early_rabi_greenup_argues_against_wheat():
    # green-up in mid-September: before PAU's earliest wheat window (10 Oct), like potato, toria or fodder
    early = {"season": "Rabi", "greenup_start_date": "2025-09-12", "emergence_date": "2025-09-28", "peak_date": "2025-11-20",
             "peak_ndvi": 0.8, "ongoing": True, "recent_slope_per_day": 0.001}
    timely = dict(early, greenup_start_date="2025-11-10", emergence_date="2025-11-25", peak_date="2025-12-15")
    p_early = classify_cycle(early, [], "Ludhiana")
    p_timely = classify_cycle(timely, [], "Ludhiana")
    wheat = lambda r: r["probability"] if r["label"] == "Wheat" else next((a["probability"] for a in r["alternatives"] if a["label"] == "Wheat"), 0)
    assert wheat(p_early) < wheat(p_timely)
    assert any("earliest wheat sowing" in e["text"] for e in p_early["evidence"])


def test_zaid_cycle_gets_a_calendar_estimate():
    zaid = {"season": "Zaid", "greenup_start_date": "2026-03-28", "emergence_date": "2026-04-08", "peak_date": "2026-05-15",
            "peak_ndvi": 0.7, "ongoing": True}
    r = classify_cycle(zaid, [], "Ludhiana")
    if r["status"] == "not_determinable":
        pytest.skip("crop calendar dataset not present")
    assert r["basis"] == "crop_calendar" and r["label"] and r["probability"] is None and r["needs_confirmation"]
