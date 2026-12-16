"""New crops before NDVI 0.30, and sowing-time advice for fields with no crop visible (Punjab).

Fixture: nine random farmland plots across Punjab on 16 Dec 2026, recorded with the app's own Sentinel-2
pipeline. Before this change all nine were reported as "harvested / no crop now".
"""
import json
from datetime import date
from pathlib import Path

import pytest

from app.services.crop.crop_cycle import detect_cycles
from app.services.crop.crop_type import classify_cycle
from app.services.crop.punjab_calendar import (
    VISIBLE_AFTER_DAYS,
    awaiting_crop_context,
    current_sowing_period,
    next_sowing_period,
    season_label,
)
from app.services.gee.s2_cleaning import usable
from app.services.irrigation.irrigation_service import first_irrigation_schedule

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "s2_punjab_sample_2026-12-16.json").read_text())
TODAY = date.fromisoformat(FIXTURE["today"])
PLOTS = {p["id"]: p for p in FIXTURE["plots"]}


def _cycles(plot):
    return detect_cycles(usable(plot["observations"]))


@pytest.mark.parametrize("plot", [p for p in FIXTURE["plots"] if p["expected"] == "emerging"], ids=lambda p: p["id"])
def test_wheat_coming_up_below_ndvi_030_is_an_emerging_crop(plot):
    result = _cycles(plot)
    assert result["status"] == "emerging"
    current = result["current"]
    assert current["ongoing"] and current["emerging"]
    assert current["season"] == "Rabi"
    assert "2026-11-01" <= current["greenup_start_date"] <= "2026-12-14"
    assert result["previous"]["harvest_date"] < current["greenup_start_date"]


@pytest.mark.parametrize("plot", [p for p in FIXTURE["plots"] if p["expected"] == "young_run"], ids=lambda p: p["id"])
def test_young_crop_still_below_040_counts_as_growing(plot):
    result = _cycles(plot)
    assert result["status"] == "growing"
    assert result["current"]["peak_ndvi"] < 0.40
    assert result["current"]["emergence_date"] is not None


@pytest.mark.parametrize("plot", [p for p in FIXTURE["plots"] if p["expected"] == "bare"], ids=lambda p: p["id"])
def test_flat_or_falling_bare_soil_stays_harvested(plot):
    assert _cycles(plot)["status"] == "harvested"


def test_emerging_crop_in_rabi_uses_district_statistics():
    plot = PLOTS["sample-3"]  # Barnala
    clean = usable(plot["observations"])
    result = detect_cycles(clean)
    crop = classify_cycle(result["current"], clean, plot["district"])
    assert crop["label"] == "Wheat"
    assert crop["basis"] == "district_statistics"
    assert crop["needs_confirmation"] is True
    assert not crop["low_canopy"]


def test_saved_harvested_field_is_still_harvested():
    # FLD-2026-000001 fixture: harvested in October, flat bare soil since
    obs = usable(json.loads((Path(__file__).parent / "fixtures" / "s2_FLD-2026-000001.json").read_text())["observations"])
    assert detect_cycles(obs)["status"] == "harvested"


@pytest.mark.parametrize("day, season", [
    (date(2026, 10, 20), "Rabi"),
    (date(2026, 12, 16), "Rabi"),
    (date(2027, 1, 15), "Rabi"),     # a crop sown on 31 Dec is still invisible
    (date(2026, 5, 1), "Kharif"),
    (date(2026, 8, 10), "Kharif"),
])
def test_sowing_periods(day, season):
    assert current_sowing_period(day)["season"] == season


def test_outside_sowing_periods_reports_the_next_one():
    day = date(2026, 3, 1)
    assert current_sowing_period(day) is None
    nxt = next_sowing_period(day)
    assert nxt["season"] == "Kharif" and nxt["start_date"] == "2026-04-15" and nxt["in_days"] == 45


def test_season_labels():
    assert season_label("Rabi", date(2026, 12, 16)) == "Rabi 2026-27"
    assert season_label("Rabi", date(2027, 1, 10)) == "Rabi 2026-27"
    assert season_label("Kharif", date(2026, 7, 1)) == "Kharif 2026"


def test_bare_field_in_rabi_sowing_time_expects_wheat_and_bounds_the_sowing_date():
    plot = PLOTS["sample-29"]  # Jalandhar, flat bare soil, latest clear image 7 Dec
    cycles = _cycles(plot)
    latest = usable(plot["observations"])[-1]["date"]
    ctx = awaiting_crop_context(TODAY, plot["district"], latest, cycles)
    assert ctx["in_sowing_period"] and ctx["season"] == "Rabi"
    assert ctx["expected_crop"]["label"] == "Wheat"
    assert ctx["expected_crop"]["basis"] == "district_statistics"
    assert ctx["expected_crop"]["probability"] > 0.9
    # sown before (latest clear image - 3 weeks) it would already show; never before the previous harvest
    sown_after = date.fromisoformat(ctx["likely_sown_after"])
    assert (date.fromisoformat(latest) - sown_after).days <= VISIBLE_AFTER_DAYS
    assert sown_after >= date.fromisoformat(cycles["previous"]["harvest_date"])


def test_first_irrigation_schedule_by_sowing_week():
    rows = first_irrigation_schedule((18, 25), date(2026, 11, 16), date(2026, 12, 16))
    assert rows[0]["sown_from"] == "2026-11-16" and rows[0]["sown_to"] == "2026-11-22"
    assert rows[0]["first_irrigation_from"] == "2026-12-04" and rows[0]["first_irrigation_to"] == "2026-12-17"
    assert rows[0]["state"] == "due_now"
    assert rows[-1]["sown_to"] == "2026-12-16" and rows[-1]["state"] == "upcoming"
    # weeks are contiguous and cover every sowing day up to today
    for a, b in zip(rows, rows[1:]):
        assert (date.fromisoformat(b["sown_from"]) - date.fromisoformat(a["sown_to"])).days == 1
