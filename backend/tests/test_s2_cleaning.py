"""Sentinel-2 cleaning: same-day tile merge and isolated haze dips."""
from app.services.gee.s2_cleaning import flag_outliers, merge_same_day, usable


def _scene(day, ndvi, pixels=100, pct=100.0, **extra):
    return {"date": day, "NDVI": ndvi, "valid_pixels": pixels, "valid_pct": pct, **extra}


def test_same_day_tiles_become_one_pixel_weighted_observation():
    merged = merge_same_day([
        _scene("2026-11-02", 0.60, pixels=300, pct=90.0, NDMI=0.10),
        _scene("2026-11-02", 0.40, pixels=100, pct=60.0, NDMI=None),
        _scene("2026-11-07", 0.55),
    ])
    assert [o["date"] for o in merged] == ["2026-11-02", "2026-11-07"]
    first = merged[0]
    assert first["tiles"] == 2
    assert first["NDVI"] == 0.55          # (0.60*300 + 0.40*100) / 400
    assert first["NDMI"] == 0.10          # only the tile that has a value counts
    assert first["valid_pct"] == 90.0
    assert first["EVI"] is None           # missing stays missing, never 0


def test_isolated_dip_is_flagged_and_excluded():
    obs = merge_same_day([
        _scene("2026-12-01", 0.70), _scene("2026-12-06", 0.40), _scene("2026-12-11", 0.72), _scene("2026-12-16", 0.74),
    ])
    flag_outliers(obs)
    assert [o["outlier"] for o in obs] == [False, True, False, False]
    assert "haze" in obs[1]["outlier_reason"]
    assert [o["date"] for o in usable(obs)] == ["2026-12-01", "2026-12-11", "2026-12-16"]


def test_real_decline_is_not_flagged():
    # harvest: values keep falling, neighbours do not agree -> no outlier
    obs = merge_same_day([_scene("2026-10-01", 0.75), _scene("2026-10-06", 0.55), _scene("2026-10-11", 0.30)])
    flag_outliers(obs)
    assert not any(o["outlier"] for o in obs)


def test_dip_with_distant_neighbours_is_not_flagged():
    obs = merge_same_day([_scene("2026-09-01", 0.70), _scene("2026-09-25", 0.40), _scene("2026-10-20", 0.70)])
    flag_outliers(obs)
    assert not any(o["outlier"] for o in obs)


def test_drop_on_latest_image_is_only_unconfirmed():
    obs = merge_same_day([_scene("2026-12-01", 0.70), _scene("2026-12-06", 0.72), _scene("2026-12-11", 0.40)])
    flag_outliers(obs)
    assert not obs[-1]["outlier"]
    assert obs[-1].get("unconfirmed_drop") is True
