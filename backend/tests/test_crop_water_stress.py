"""Crop water stress classes: US Drought Monitor percentiles, Kogan indices, root-zone Ks."""
import pytest

from app.services.moisture import crop_water_stress as cws


def _years(values_by_year, key="NDMI"):
    return {y: [{key: v} for v in vals] for y, vals in values_by_year.items()}


@pytest.mark.parametrize("pct,level", [(50, 0), (30, 0), (25, 1), (15, 2), (7, 3), (2, 4)])
def test_usdm_percentile_classes(pct, level):
    assert cws.usdm_level(pct) == level


@pytest.mark.parametrize("index,level", [(60, 0), (35, 1), (25, 2), (15, 3), (5, 4)])
def test_kogan_classes(index, level):
    assert cws.kogan_level(index) == level


def test_percentile_rank_counts_ties_half():
    assert cws.percentile_rank(0.2, [0.1, 0.2, 0.3, 0.4]) == 37.5


def test_ndmi_component_needs_enough_history():
    comp = cws.ndmi_component(0.2, _years({2024: [0.1, 0.2], 2025: [0.2, 0.3]}))
    assert comp["available"] is False
    assert "3 past years" in comp["reason"]


def test_ndmi_component_against_baseline():
    history = _years({2021: [0.20, 0.22, 0.24], 2022: [0.18, 0.21, 0.25], 2023: [0.19, 0.23, 0.26]})
    wet = cws.ndmi_component(0.30, history)
    assert wet["available"] and wet["percentile"] == 100.0 and wet["class"] == "No Stress"
    dry = cws.ndmi_component(0.10, history)
    assert dry["percentile"] == 0.0 and dry["class"] == "Severe Stress"


def test_outliers_are_not_in_the_baseline():
    history = {2021: [{"NDMI": 0.2}, {"NDMI": -0.5, "outlier": True}], 2022: [{"NDMI": 0.2}], 2023: [{"NDMI": 0.2}]}
    comp = cws.ndmi_component(0.1, history)
    assert comp["baseline_images"] == 3


def test_vci_uses_multi_year_range():
    history = _years({2021: [0.5], 2022: [0.7], 2023: [0.9]}, key="NDVI")
    comp = cws.vci_component(0.8, history)
    assert comp["value"] == 75.0 and comp["class"] == "No Stress"
    assert cws.vci_component(0.56, history)["class"] == "High Stress"     # 15% of range
    assert cws.vci_component(0.52, history)["class"] == "Severe Stress"   # 5% of range


def test_missing_inputs_are_reported_not_scored():
    assert cws.vci_component(None, {})["available"] is False
    assert cws.tci_component(None, {}, None)["available"] is False
    assert cws.root_zone_component(None, ["last irrigation date"])["reason"] == "Needs last irrigation date."
    assert cws.overall_level([]) == (None, "none")


def test_root_zone_decides_when_known():
    root = cws.root_zone_component({"ks": 0.6, "depletion_pct_of_taw": 70, "depletion_mm": 70, "raw_mm": 50, "taw_mm": 100})
    satellite = {"key": "ndmi_percentile", "available": True, "level": 0}
    assert cws.overall_level([satellite, root]) == (2, "root_zone")
    assert cws.overall_level([satellite]) == (0, "satellite")
