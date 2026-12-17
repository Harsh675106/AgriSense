# AgriSense upgrade report: Punjab agricultural intelligence (17 Dec 2026)

This upgrade adds sourced Punjab reference datasets, validation, an evaluation framework, a clearer crop / stage /
irrigation answer for every field, and a "Punjab Intelligence" page. The existing architecture (FastAPI + React,
Earth Engine, Neon) and all working features are kept. Nothing has been committed; the changes are in the working tree.

## 1. What the farmer sees now

### One plain answer on every page

Each result page gives one answer per question, in plain words: the crop, its growth stage, the water stress, and when
and how much to irrigate. The screens no longer say where an answer came from or how it was worked out. There are no
"satellite / district statistics / PAU / FAO-56 / CSV / fallback" labels, no "how we know" sections, no dataset table,
no weather-model names, and no probability bars built from district shares. Technical terms are replaced too: NDVI is
"Greenness", NDMI is "Leaf water", ET₀ is "Water loss".

So a farmer is not misled, each crop answer still carries one certainty chip. The chip shows how sure the answer is,
not how it was worked out:

| Crop status | When | Chip shown | Kept in the API (not on screen) |
|---|---|---|---|
| Confirmed | The farmer entered the crop, and it still matches the current crop | Confirmed by you | farmer_confirmed |
| Probable | The field's own crop cycle makes one crop ≥ 80% likely | High (≥ 90%) / Medium confidence | satellite_and_statistics |
| Estimated | A crop is growing but is too young to tell crops apart (or a Zaid crop) | Medium confidence / Please confirm | district_statistics or crop_calendar |
| Expected | Bare field in a sowing period | Please confirm | district_statistics |
| Harvested | The last crop ended; shows the last crop and the next expected crop | as above | as above |
| Unknown | Open water only | none | none |

"Please confirm" opens the farm-details form. Once the farmer confirms the crop, the stage and water advice follow it
exactly. The API responses (`cropIdentification`, `stageOutlook`, `irrigation.advisory`, `anomalies`) still carry the
basis, probability and evidence of every value, so the data stays honest and checkable. Only the screen hides them.

The growth stage comes from the PAU stage table at temperature-adjusted days when the crop and sowing date are known,
and otherwise from the crop's greenness curve. The crop page shows the stage now, the dates of this stage, the next
stage and the expected harvest, with an "on schedule / ahead / behind" chip.

An estimate is still not a detection. In December, wheat, mustard and gram look the same from space, so a young crop
gets "Please confirm" and a prompt to enter the crop.

### Page by page

- **Crop**: KPI tiles (crop, growth stage, season progress, green cover); "Your crop" with a one-line status and the
  confirm form; the growth stage timeline with dates; the green cover map; field alerts; this season vs past seasons;
  the crop growth chart; crop history; field indices; image quality.
- **Water**: one decision in the banner: Irrigate / Rain expected: check before irrigating / Check the field /
  Crop may be short of water / Keep watching / No irrigation needed now. Below it: the amount by irrigation method,
  the first-irrigation dates for young wheat, the sowing-time irrigation, the water stress level on a scale,
  "What we see on the field" (plain indicators), and the soil water gauge. An amount is given only from the soil
  water balance, never from leaf-water images.
- **Weather**: the field's irrigation headline (from its last water analysis), rain against water loss, soil
  moisture as an "area estimate", and the forecast without model names.
- **Field alerts** (crop page): delayed emergence, green cover falling early, leaf water falling, growth outside the
  usual sowing times, early or long previous crop, and crop behind its stage. Each alert says what is seen on the field,
  what is normal and what to do. Possible causes are listed as possibilities, never as a diagnosis.
- **This season vs past seasons** (button): the field's own crops in earlier years, compared by days since the crop started.
- **Green cover fix**: one classification, one share base and one image for the map, the tiles and the legend.
  Green = dense + thin cover. Hidden (cloud) pixels are never counted as bare soil, and the map says how much of the
  field was visible.
- **Punjab Intelligence page** (`/punjab`): district crop shares and 15-year area trends (Rabi and Kharif), sowing
  windows and stage timelines, soil, monthly climate and a 7-day forecast. Source labels and the dataset quality table
  were removed from the page. The model's "not validated" status stays in `model_evaluation_report.json` and this report.

## 2. Datasets (`backend/data/`)

All data is in one folder, `backend/data/` (the former `datasets/punjab/` was merged into it). Counts from the last
validation run; details in `backend/data/DATA_QUALITY_SUMMARY.md`.

| File | Records | What it holds | Kind | Status |
|---|---:|---|---|---|
| `punjab_districts.csv` | 23 | Districts with LGD codes (Malerkotla included) | official | reference |
| `punjab_district_crop_statistics.csv` | 5,130 | District × year × season × crop area, production, yield, 1997-98 to 2024-25 | official statistics (DES/UPAg) | pass |
| `punjab_crop_growth_calendar.csv` | 1,478 | Sowing windows, stage days and maturity by crop and variety | official recommendation (PAU) | pass |
| `crop_water_requirements.csv` | 24,544 | Crop water use by district, sowing date, stage and soil (FAO-56 with NASA POWER weather) | calculated | pass |
| `soil_properties.csv` | 11,472 | Soil texture, water holding and organic carbon at sample points in 22 districts | digital soil map (SoilGrids) | pass |
| `weather_observations.csv` | 41,607 | Daily weather per district, 2022-2026 | reanalysis (NASA POWER) | pass |
| `crop_satellite_thresholds.csv` | 9,287 | Greenness, leaf water and soil indices by crop cycle and growth phase on 330 sample plots | satellite derived (Sentinel-2) | pass |
| `crop_satellite_thresholds_summary.csv` | 20 | The same, summarised by crop, season and phase | satellite derived | reference |
| `crop_prediction_history.csv` | 15,212 | What the app would have reported on each clear image date of the 330 plots, Apr to Dec 2026 | app output | pass |
| `crop_ground_truth.csv` | 1 | Farmer-entered crop and sowing date from the app | farmer reported | pass |

Four files reach the 10,000-record target; the others hold every real record available (see below). In
`crop_satellite_thresholds.csv`, 12 crop cycles longer than 400 days were left out: no single Punjab crop lasts that
long, so they were several crops (or trees) that a 70 m sample plot never showed bare between.

**Why some files are below 10,000 records:** no synthetic or duplicated rows were added.
- District statistics: every published district × year × season × crop figure from DES/UPAg, 1997-98 to 2024-25.
- PAU calendar: state-wide recommendations; repeating them for 23 districts would invent differences PAU does not publish.
- Ground truth: one farmer-entered record exists in the app database; no open, field-verified Punjab dataset was found.

Sources (full registry in `backend/data/source_registry.json`): DES APY and UPAg (official statistics), PAU Packages of
Practices (Rabi 2025-26, Kharif 2026, Vegetables 2021), FAO-56, NASA POWER, SoilGrids 2.0 + Saxton & Rawls (2006),
ESA WorldCover 2021, Sentinel-2 L2A + Cloud Score+, geoBoundaries, LGD.

## 3. Validation and evaluation

- `backend/data_processing/`: schema, range, date, crop-name, district and duplicate checks for all CSVs; writes
  `data_quality_report.json`, `DATA_QUALITY_SUMMARY.md` and `source_registry.json`. Also generates `DATA_DICTIONARY.md`.
- `backend/evaluation/`: confusion matrix, accuracy, precision / recall / F1, sowing-date MAE / RMSE / bias,
  growth-stage accuracy, Brier score and reliability table; ground truth split into field-verified and farmer-reported.
- **Result: the model is not validated.** `model_evaluation_report.json` gives no accuracy figure because there are
  0 field-verified records (30 are needed as a minimum). It reports internal consistency of the prediction history
  instead (how complete and stable the predictions are), which is clearly marked as *not accuracy*:
  - every one of the 15,212 plot dates gets a crop, as in the app: 3,782 probable (24.9%), 4,143 estimated,
    193 harvested (last crop shown) and 7,094 expected (bare field in or before a sowing time);
  - 93.4% of the probable crops agree with the district's main crop. This is partly built in, because the district
    share is the starting point;
  - the reported crop changes within one crop cycle on 0.6% of dates.

## 4. API (`/api/agriculture/...`)

Public reference data: `datasets`, `districts`, `districts/{district}/overview`, `crops`, `crop-calendar`,
`crop-statistics`, `soil`, `weather` (history or climatology), `data-quality`.
Per field (login, owner only): `fields/{id}/crop-prediction`, `growth-stage`, `anomalies`, `historical-comparison`,
`irrigation-advisory`. The existing `/api/analysis/crop` and `/moisture` responses gained `cropIdentification`,
`stageOutlook`, `anomalies` and `irrigation.advisory`.

## 5. Tests and checks

- Backend: 174 tests pass (offline), including FAO-56 Example 18 for ET0, the canopy classes, the crop identification order,
  stage outlook, anomalies, irrigation categories, district overview, early Rabi green-up, the Zaid calendar estimate
  and the evaluation metrics.
- Frontend: TypeScript check passes. The new page and API were checked against a preview backend on port 8001, and the
  crop, water and Punjab pages were checked on screen at desktop and phone width.

## 6. Limits you should know

- No field-level accuracy can be stated yet (see section 3). Until farmers confirm crops or field visits are recorded,
  the crop is as good as the district statistics for young crops.
- Sample plots for the satellite datasets are 70 m squares on cropland, not farm fields.
- Soil comes from a 250 m map, not a soil test; its organic carbon looks high for Punjab.
- Weather history is reanalysis at one point per district; forecasts are kept separate and labelled.
- Crops not in the district statistics (potato, vegetables, fodder) get a calendar or wheat-based expectation until the
  farmer enters the crop.

## 7. How to run and rebuild

- App: as in `start.md` / `CLAUDE.md` (backend on 8000, frontend on 5173). New page: **Punjab Intelligence** in the sidebar.
- Tests: `cd backend; .venv\Scripts\python.exe -m pytest tests`.
- Data rebuild, validation and evaluation: commands in `backend/data/README.md`.
