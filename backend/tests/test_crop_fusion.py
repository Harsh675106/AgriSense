import unittest

from app.services.analysis.crop_analysis_service import _fuse_crop_signals, _vote_shares
from app.services.analysis.district_crop_prior_service import DistrictCropPriorService, infer_season
from app.services.crop.crop_name_utils import normalize_crop_name

# Known-good test field between Sangrur and Barnala (see CLAUDE.md); falls inside Barnala.
TEST_FIELD = {
    "type": "Polygon",
    "coordinates": [[[75.650, 30.2450], [75.652, 30.2450], [75.652, 30.2468], [75.650, 30.2468], [75.650, 30.2450]]],
}


class CropFusionTests(unittest.TestCase):
    def test_normalize_paddy_rice_alias(self):
        self.assertEqual(normalize_crop_name("Paddy/Rice"), "Paddy")

    def test_fuse_prefers_agreement_between_sources(self):
        phenology = {"label": "Paddy", "confidence": 0.8, "source": "satellite_phenology"}
        prior = {"label": "Paddy", "confidence": 0.9, "source": "district_crop_prior",
                 "distribution": {"Paddy": 0.9, "Cotton": 0.1}}
        gee_signal = {"label": "Wheat", "confidence": 0.6, "source": "gee_rf"}
        label, confidence, sources = _fuse_crop_signals(phenology, prior, gee_signal)
        self.assertEqual(label, "Paddy")
        self.assertGreater(confidence, 0.5)
        self.assertEqual(len(sources), 3)

    def test_phenology_label_outweighs_district_prior(self):
        # A cotton signature in a 98%-paddy district must still come out as Cotton.
        phenology = {"label": "Cotton", "confidence": 0.80, "source": "satellite_phenology"}
        prior = {"label": "Paddy", "confidence": 0.98, "source": "district_crop_prior",
                 "distribution": {"Paddy": 0.98, "Cotton": 0.02}}
        label, _, _ = _fuse_crop_signals(phenology, prior)
        self.assertEqual(label, "Cotton")

    def test_prior_spreads_weight_by_share(self):
        prior = {"label": "Paddy", "confidence": 0.6, "source": "district_crop_prior",
                 "distribution": {"Paddy": 0.6, "Cotton": 0.4}}
        shares = _vote_shares(prior)
        self.assertAlmostEqual(shares["Paddy"], 0.6, places=3)
        self.assertAlmostEqual(shares["Cotton"], 0.4, places=3)

    def test_prior_only_confidence_is_capped(self):
        # No phenology or GEE label: the district share must not become the confidence.
        prior = {"label": "Paddy", "confidence": 0.98, "source": "district_crop_prior",
                 "distribution": {"Paddy": 0.98, "Cotton": 0.02}}
        label, confidence, sources = _fuse_crop_signals(None, None, prior)
        self.assertEqual(label, "Paddy")
        self.assertEqual(sources, ["district_crop_prior"])
        self.assertAlmostEqual(confidence, 0.98 * 0.30 / 0.80, places=3)
        self.assertLessEqual(confidence, 0.375)

    def test_prior_cap_not_applied_when_phenology_votes(self):
        phenology = {"label": "Paddy", "confidence": 0.85, "source": "satellite_phenology"}
        prior = {"label": "Paddy", "confidence": 0.98, "source": "district_crop_prior",
                 "distribution": {"Paddy": 0.98, "Cotton": 0.02}}
        _, confidence, _ = _fuse_crop_signals(phenology, prior)
        self.assertGreater(confidence, 0.9)

    def test_retired_synthetic_sources_carry_no_weight(self):
        csv_signal = {"label": "Paddy", "confidence": 0.9, "source": "ground_truth_csv_overlap"}
        ml_signal = {"label": "Paddy", "confidence": 0.9, "source": "csv_trained_ml"}
        phenology = {"label": "Wheat", "confidence": 0.6, "source": "satellite_phenology"}
        label, confidence, sources = _fuse_crop_signals(csv_signal, ml_signal, phenology)
        self.assertEqual(label, "Wheat")
        self.assertEqual(confidence, 1.0)
        self.assertEqual(sources, ["satellite_phenology"])


class DistrictCropPriorTests(unittest.TestCase):
    def test_season_from_ndvi_peak(self):
        self.assertEqual(infer_season("2026-09-10", "2026-07-18", "2026-11-15")[0], "Kharif")
        self.assertEqual(infer_season("2026-02-20", "2025-11-01", "2026-03-01")[0], "Rabi")

    def test_season_from_window_when_peak_ambiguous(self):
        self.assertEqual(infer_season("2026-11-02", "2026-07-18", "2026-11-15")[0], "Kharif")
        self.assertEqual(infer_season(None, "2025-11-20", "2026-03-20")[0], "Rabi")

    def test_test_field_maps_to_barnala_paddy_in_kharif(self):
        signal = DistrictCropPriorService.predict(TEST_FIELD, peak_date="2026-09-05",
                                                  start_date="2026-07-18", end_date="2026-11-15")
        self.assertEqual(signal["district"], "Barnala")
        self.assertEqual(signal["prior_level"], "district")
        self.assertEqual(signal["season"], "Kharif")
        self.assertEqual(signal["label"], "Paddy")
        self.assertGreater(signal["distribution"]["Paddy"], 0.9)
        self.assertAlmostEqual(sum(signal["distribution"].values()), 1.0, places=2)

    def test_test_field_rabi_prior_is_wheat(self):
        signal = DistrictCropPriorService.predict(TEST_FIELD, peak_date="2026-02-15",
                                                  start_date="2025-11-15", end_date="2026-03-15")
        self.assertEqual(signal["season"], "Rabi")
        self.assertEqual(signal["label"], "Wheat")

    def test_field_outside_punjab_uses_state_prior(self):
        delhi = {"type": "Polygon", "coordinates": [[[77.20, 28.60], [77.21, 28.60], [77.21, 28.61], [77.20, 28.61], [77.20, 28.60]]]}
        signal = DistrictCropPriorService.predict(delhi, peak_date="2026-09-05")
        self.assertEqual(signal["prior_level"], "state")
        self.assertEqual(signal["district"], "Punjab")

    def test_cotton_belt_district_has_mixed_kharif_prior(self):
        # Fazilka: roughly 57% paddy / 40% cotton of reported kharif area in 2022-23..2024-25.
        fazilka = {"type": "Point", "coordinates": [74.11, 30.377]}
        signal = DistrictCropPriorService.predict(fazilka, peak_date="2026-08-20")
        self.assertEqual(signal["district"], "Fazilka")
        self.assertGreater(signal["distribution"]["Cotton"], 0.3)


if __name__ == "__main__":
    unittest.main()
