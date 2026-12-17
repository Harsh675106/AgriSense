"""One canopy classification: shares share one denominator, green cover = dense + sparse, masked pixels never bare soil."""
from app.services.gee import canopy_classes as cc
from app.services.analysis.crop_analysis_service import _canopy_cover


def _px(ndvi, ndwi=-0.3, scl=4):
    return {"valid": True, "class": cc.classify_pixel(ndvi, ndwi, scl), "ndvi": ndvi}


def test_classify_pixel_thresholds():
    assert cc.classify_pixel(0.62, -0.5) == "dense_canopy"
    assert cc.classify_pixel(0.50, -0.5) == "dense_canopy"
    assert cc.classify_pixel(0.49, -0.5) == "sparse_canopy"
    assert cc.classify_pixel(0.20, -0.4) == "sparse_canopy"
    assert cc.classify_pixel(0.19, -0.2) == "bare_soil"
    assert cc.classify_pixel(0.05, 0.25) == "water"
    # a green pixel with positive NDWI is still canopy (flooded paddy with seedlings above the bare-soil level)
    assert cc.classify_pixel(0.35, 0.05) == "sparse_canopy"
    assert cc.classify_pixel(None, None) == "other"
    assert cc.classify_pixel(0.1, -0.2, scl=cc.SCL_DARK_AREA) == "other"


def test_shares_sum_to_100_and_green_is_dense_plus_sparse():
    pixels = [_px(0.7)] * 30 + [_px(0.35)] * 50 + [_px(0.1)] * 15 + [_px(0.05, 0.3)] * 4 + [_px(None, None)]
    pixels += [{"valid": False, "mask_reason": "cloud"}] * 20
    out = cc.summarize(pixels, image_date="2026-11-27")
    assert out["status"] == "ok"
    assert out["total_pixels"] == 120 and out["valid_pixels"] == 100 and out["masked_pixels"] == 20
    assert out["masked_by_reason"] == {"cloud": 20}
    assert out["field_coverage_pct"] == 83.3
    shares = {k: v["pct"] for k, v in out["classes"].items()}
    assert shares == {"dense_canopy": 30.0, "sparse_canopy": 50.0, "bare_soil": 15.0, "water": 4.0, "other": 1.0}
    assert abs(sum(shares.values()) - 100.0) < 0.2
    assert out["green_canopy_pct"] == shares["dense_canopy"] + shares["sparse_canopy"]


def test_masked_pixels_are_not_bare_soil_and_no_clear_pixel_is_not_zero_percent():
    out = cc.summarize([{"valid": False, "mask_reason": "cloud_shadow"}] * 10, image_date="2026-11-27")
    assert out["status"] == "insufficient_coverage"
    assert out["green_canopy_pct"] is None and out["classes"] is None
    assert "Insufficient image coverage" in out["message"]


def test_mask_reason_from_scl_and_cloud_score():
    assert cc.mask_reason(9, 0.9, 0.6) == "cloud"
    assert cc.mask_reason(3, 0.9, 0.6) == "cloud_shadow"
    assert cc.mask_reason(0, -1, 0.6) == "no_data"
    assert cc.mask_reason(4, 0.3, 0.6) == "cloud"   # Cloud Score+ below the clear threshold
    assert cc.mask_reason(-1, -1, 0.6) == "no_data"


def test_crop_result_canopy_cover_uses_the_map_classification():
    pixels = [_px(0.18)] * 120 + [_px(0.3)] * 15
    stats = cc.summarize(pixels, image_date="2026-11-27")
    cover = _canopy_cover({"stats": stats}, {"date": "2026-11-27", "NDVI": 0.151}, 0.0)
    assert cover["status"] == "ok"
    assert cover["green_canopy_pct"] == 11.1
    assert cover["dense_pct"] + cover["sparse_pct"] == cover["green_canopy_pct"]
    assert cover["value"] == 0.111
    # the sub-pixel fractional cover is a separate, labelled quantity
    assert cover["fractional_vegetation_cover"]["value"] == 0.0
    missing = _canopy_cover({"features": [], "message": "The map could not be generated."}, {"date": "2026-11-27", "NDVI": 0.15}, 0.0)
    assert missing["value"] is None and missing["status"] == "not_available"
