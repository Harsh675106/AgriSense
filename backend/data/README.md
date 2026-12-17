# AgriSense data (`backend/data/`)

All data used by AgriSense lives in this one folder (the old top-level `datasets/punjab/` folder was merged into it on
17 Dec 2026). Keeping it inside `backend/` means the deployed backend (Render, `rootDir: backend`) has it too.

- **Record counts, missing values and validation results:** `DATA_QUALITY_SUMMARY.md` and `data_quality_report.json`
  (generated, never edited by hand).
- **Every column:** `DATA_DICTIONARY.md` (generated from the CSV headers).
- **Every source** with URL, publisher, licence notes and the files that use it: `source_registry.json`.
- **Model accuracy:** `model_evaluation_report.json`. At present it says **not validated** (see below).
- The older crop-statistics notes (sources of the APY tables, the crop prior) are in `README_punjab_crop_data.md`.

## Rules every file follows

1. Every value comes from a named source, or is computed from sourced values by a documented method (the
   `data_type`, `source_name` and `method_note` / `derivation` / `stage_basis` columns say which).
2. A value the source does not give is left **empty**. Empty means *not available*, never zero; real zeros stay zeros.
3. No synthetic or duplicated rows were added to reach a record target. Where a file is below the 10,000-record
   target, the summary explains why (the official source has no more data).
4. Districts use the canonical names in `punjab_districts.csv` (23 districts, including Malerkotla, formed 2021).
   Figures for years before a district was formed stay with the parent district as published.

## Files

| File | What it holds | Source | Used by |
|---|---|---|---|
| `punjab_districts.csv` | 23 districts: AgriSense code, LGD and Census 2011 codes, headquarters, formation, weather reference point | LGD directory, district notifications, geoBoundaries | `/api/agriculture/districts`, all district joins |
| `punjab_districts.geojson` | 22 district polygons (Malerkotla inside Sangrur) | geoBoundaries 2021 | Punjab check for fields, district of a field |
| `punjab_district_crop_statistics.csv` | District × agricultural year × season × crop: area, production, yield, share of the reported area, 1997-98 to 2024-25 | DES APY, UPAg (official statistics) | District overview, crop statistics endpoint |
| `punjab_crop_area_2014_2025.csv`, `punjab_crop_priors.json` | Older long-format extract and the derived crop shares (Bayes prior) | DES APY, UPAg | Crop type (`crop_type.py`) |
| `punjab_crop_growth_calendar.csv` | PAU sowing windows, duration and stages per crop and variety; page number and quote for each | PAU Packages of Practices (Rabi 2025-26, Kharif 2026, Vegetables 2021) | Crop calendar, stage outlook, calendar crop estimate for Zaid |
| `crop_water_requirements.csv` | FAO-56 crop water use and net irrigation need per district, crop, sowing date (window start/middle/end) and stage | FAO-56 + NASA POWER weather + SoilGrids soil + PAU durations | Reference data; the live irrigation advice computes the field's own balance |
| `soil_properties.csv` | Soil map points on a 0.02° grid inside each district: texture, pH, organic carbon, bulk density, field capacity, wilting point, available water, Ksat | SoilGrids 2.0 (250 m) + Saxton & Rawls (2006) | District soil summary, soil near a point |
| `weather_observations.csv` | Daily weather 2022 to Dec 2026 at each district point, with FAO-56 ET0 | NASA POWER (reanalysis) | District climatology; labelled *Historical (reanalysis)* |
| `crop_satellite_thresholds.csv` (+ `_summary`) | Sentinel-2 NDVI / EVI / NDMI / NDWI / BSI ranges per crop-cycle phase on sample plots | Sentinel-2 L2A + Cloud Score+, AgriSense cleaning and cycle detection | Reference ranges; not used to decide a field's crop |
| `crop_prediction_history.csv` | What the AgriSense pipeline reported for each sample plot on each clear image date of the last 240 days, using only images up to that date | AgriSense pipeline | Evaluation (internal consistency) |
| `crop_ground_truth.csv` | Field ground truth with verification status | AgriSense app (farmer entries) | Evaluation |
| `sources/` | Raw downloads exactly as fetched (APY HTML/JSON, PAU extracts, research notes) | as named | Rebuilding |
| `.cache/` | Earth Engine and NASA POWER download cache (git-ignored) | | Rebuilding |

## Rebuilding (from `backend/`)

Network steps need internet; Earth Engine steps need the GEE sign-in described in `CLAUDE.md`.

```bash
python scripts/punjab_datasets/build_districts.py
python scripts/punjab_datasets/build_district_crop_statistics.py
python scripts/punjab_datasets/build_crop_growth_calendar.py
python scripts/punjab_datasets/fetch_nasa_power.py 2022-01-01 2026-12-14     # network, cached in .cache/
python scripts/punjab_datasets/build_weather_observations.py
python scripts/punjab_datasets/sample_soilgrids.py                           # Earth Engine
python scripts/punjab_datasets/build_soil_properties.py
python scripts/punjab_datasets/build_crop_water_requirements.py
python scripts/punjab_datasets/sample_s2_plots.py 2023-01-01 2026-12-17      # Earth Engine, about 45 min (S2_WORKERS=3)
python scripts/punjab_datasets/build_satellite_thresholds.py
python scripts/punjab_datasets/build_prediction_history.py
python scripts/punjab_datasets/build_ground_truth.py                         # reads the app database
python -m data_processing.validate_csv            # add --offline to skip the source URL checks
python -m data_processing.data_dictionary
python -m evaluation.run_evaluation
```

Set `PUNJAB_DATASETS_DIR` to build into another folder (used for dry runs).

## Model accuracy: not validated

There is no open, field-verified crop dataset for Punjab, and the app database holds one farmer-entered record
(unverified). `model_evaluation_report.json` therefore says *not validated* and gives no accuracy figure.
It needs at least 30 field-verified records paired with predictions before it reports accuracy, precision, recall,
F1, sowing-date error or calibration; the code for all of these is in `backend/evaluation/` and is tested.

What the app shows meanwhile is a **labelled best estimate**: every crop and stage carries its basis (farmer
confirmed, satellite + statistics, district statistics, PAU calendar) and a High / Medium / Low confidence.

## Known limitations

- **Sample plots are not fields.** The satellite files use 70 m × 70 m squares on ESA WorldCover 2021 cropland,
  15 per district. A plot may straddle field edges or hold a crop the statistics do not cover.
- **Crop labels in the thresholds file** are given only where one crop has ≥ 90% of the district's area in that
  season (wheat in Rabi, rice in Kharif in most districts); other cycles are "Unlabelled crop cycle".
- **District statistics** cover field crops only: potato, vegetables, fruits, fodder and the basmati split are missing.
- **PAU calendar** is state-wide; it is not repeated per district. Some stage days come from FAO-56 stage proportions
  applied to the PAU duration (marked in `stage_basis`). Harvest windows are sowing window + duration and can come
  out earlier than the PAU text's harvest wording for wheat.
- **Soil** comes from a 250 m global map, smoothed: not a soil test. Its organic carbon looks higher than typical
  Punjab soil tests (often 0.3-0.6%), and its texture may lean heavier than local surveys. Malerkotla has no own
  polygon, so its points are counted in Sangrur. N, P, K, EC and drainage class are empty (not in the source).
- **Weather** is a ~50 km reanalysis grid at one point per district, not a station record. Forecasts in the app come
  from Open-Meteo and are labelled *Forecast*, kept apart from this history.
- **Water requirements** are reference values for the district's median soil and mean weather; a field's own
  irrigation advice uses its own soil, weather and last irrigation date.
